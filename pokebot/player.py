"""The controller the AI holds. run.py starts this as a tool server for Claude Code.

The AI can only look at the screen, press buttons, walk, and write notes. Each action is
checked by the referee and saved, so the run survives a crash or a restart.
"""

import json
import os
import re
import time
from collections import deque
from pathlib import Path

from PIL import Image

from . import reports
from .gba import GBA, KEYS, BridgeError
from .game import Game, View
from .referee import Foul, Referee, Run

STEPS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
STINT = 150  # actions before the AI writes its notes and starts fresh
NOTES_MAX = 16000  # characters, so that all the notes fit in every start
TRIES = 5  # rewinds for a foul the game may be forcing, before it is written down and play goes on
WORDS_WAIT = 4  # actions a report waits for the AI's own words


class Player:
    def __init__(self, home: Path, inbox: Path, gba: GBA, game: Game, sample: bool = False):
        self.home, self.inbox, self.gba, self.game, self.sample = home, inbox, gba, game, sample
        self.shots = home / "shots"
        self.shots.mkdir(parents=True, exist_ok=True)
        saved = home / "run.json"
        self.referee = Referee(game, Run(**json.loads(saved.read_text("utf-8"))) if saved.exists() else Run())
        if saved.exists():
            gba.load(home / "resume.ss")
        self.strikes = 0  # fouls in a row
        self.marks: dict[str, dict] = {}  # where a rewind goes back to: the run as it was, next to a save state
        self.done = 0
        self._mark("free")

    @property
    def run(self) -> Run:
        return self.referee.run

    # --- saving and rewinding ---

    def _mark(self, name: str) -> None:
        self.gba.save(self.home / f"{name}.ss")
        self.marks[name] = json.loads(json.dumps(self.referee.snapshot()))

    def _rewind(self, name: str) -> None:
        self.gba.load(self.home / f"{name}.ss")
        actions = self.run.actions
        self.referee.run = Run(**json.loads(json.dumps(self.marks[name])))
        self.run.actions = actions

    def _save(self) -> None:
        self.gba.save(self.home / "resume.tmp")
        tmp = self.home / "run.tmp"
        tmp.write_text(json.dumps(self.referee.snapshot(), indent=1, ensure_ascii=False), "utf-8")
        (self.home / "resume.tmp").replace(self.home / "resume.ss")
        tmp.replace(self.home / "run.json")

    def _log(self, name: str, **what) -> None:
        with (self.home / "journal.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "action": self.run.actions, "do": name, **what}, ensure_ascii=False) + "\n")

    # --- looking ---

    def _view(self) -> View:
        for _ in range(10):
            v = self.game.view()
            if v.ready:
                return v
            self.gba.wait(1)
        return v

    def _check(self, why: str) -> tuple[View, str]:
        """Look at the game after a button. The second value says why to stop, if there's a reason to."""
        v = self._view()
        fought, seen = self.run.battle is not None, len(self.run.events)
        foul = self.referee.judge(v, why)
        if foul:
            return self._foul(foul)
        new = self.run.events[seen:]
        for e in new:
            e["shot"] = f"{time.time_ns()}.png"
            self.gba.shot(self.shots / e["shot"])
        if new:
            return v, " ".join(e["headline"] + "." for e in new)
        if fought != (self.run.battle is not None):
            return v, "The battle is over." if fought else "A battle begins!"
        return v, ""

    def _foul(self, foul: Foul) -> tuple[View, str]:
        self.strikes += 1
        self._log("foul", rule=foul.rule, tries=self.strikes)
        if foul.forced and self.strikes > TRIES:
            self.referee.let_go(foul)
            return self._view(), f"RULE BROKEN, and written down: {foul.rule}"
        self._rewind("free" if foul.far else "action")
        return self._view(), f"NOT ALLOWED, so time was turned back to {'before the battle' if foul.far else 'before that button'}. {foul.rule}"

    # --- doing ---

    def closed(self) -> str:
        if self.run.over:
            end = "You beat the champion. You won!" if self.run.over == "champion" else "Your whole team fainted, so the run is over."
            return end + (" Use tell to say how it went, then stop." if self.run.pending else " Stop here.")
        if self.done >= STINT:
            return "Time for a break. Bring your notes up to date with note, then stop. You'll carry on from this exact spot."
        return ""

    def _start(self, name: str, why: str, **what) -> None:
        self.done += 1
        self.run.actions += 1
        self._mark("action")
        self._log(name, why=why, **what)
        self._fouls_before = self.strikes

    def _finish(self, said: str, why: str) -> str:
        self.gba.wait(20)
        if not self.run.over:
            _, more = self._check(why)
            said = " ".join(x for x in (said, more) if x)
        if self.strikes == self._fouls_before:
            self.strikes = 0
        run = self.run
        if run.pending:
            run.pending["wait"] -= 1
            if run.pending["wait"] <= 0:
                self._publish()
        if milestone := self.referee.milestone():
            if run.pending:
                self._publish()
            run.pending = {**reports.prepare(self.referee, milestone), "wait": WORDS_WAIT}
            if not run.battle:
                self._mark("free")  # never rewind past something that has been reported
            said += " This is a milestone! Use tell now to say in your own words how it happened."
        self._save()
        return said.strip()

    def _publish(self, summary: str = "", lesson: str = "") -> None:
        pending, self.run.pending = self.run.pending, None
        for mark in self.marks.values():
            mark["pending"] = None
        path = reports.write(self.inbox, pending, self.shots, summary, lesson, self.sample)
        self._log("report", path=str(path))

    def press(self, buttons: list[str], why: str) -> str:
        self._start("press", why, buttons=buttons)
        said = ""
        for i, b in enumerate(buttons, 1):
            self.gba.wait(60) if b == "wait" else self.gba.press(b)
            _, said = self._check(why)
            if said:
                said += f" (Stopped after {i} of {len(buttons)} buttons.)" if i < len(buttons) else ""
                break
        return self._finish(said, why)

    def _step(self, way: str, why: str) -> tuple[bool, str]:
        """One tile. The first press may only turn the player around, so try twice."""
        before = self._view()
        for _ in range(2):
            self.gba.press(way, 12, 8)
            v, said = self._check(why)
            moved = (v.map, v.x, v.y) != (before.map, before.x, before.y)
            if said or moved or v.busy:
                if not said and v.map != before.map:
                    self.gba.wait(60)
                    said = "You are somewhere new."
                return moved, said or ("Something came up." if v.busy else "")
        return False, "Something is in the way."

    def walk(self, path: list[str], why: str, **what) -> str:
        self._start("walk", why, **what)
        said, taken = "", 0
        if self._view().busy or self.run.battle:
            said = "You can't walk right now. A message, a menu or a battle has the controls."
        else:
            for way in path:
                moved, said = self._step(way, why)
                taken += moved
                if said:
                    break
        out = self._finish(f"Walked {taken} of {len(path)} steps. {said}", why)
        v = self._view()
        if taken and v.ready and not v.busy and not v.in_battle and not self.run.battle:
            self._mark("free")
        return out

    def route(self, x: int, y: int) -> list[str] | None:
        """The shortest way over the tiles on screen, or None."""
        v = self._view()
        ground, start = self.game.ground(v), (v.x, v.y)
        came: dict[tuple[int, int], tuple] = {start: ()}
        queue = deque([start])
        while queue:
            at = queue.popleft()
            if at == (x, y):
                path = []
                while came[at]:
                    at, way = came[at]
                    path.append(way)
                return path[::-1]
            for way, (dx, dy) in STEPS.items():
                to = (at[0] + dx, at[1] + dy)
                if to not in came and (ground.get(to) == "." or (to == (x, y) and ground.get(to) == "#")):
                    came[to] = (at, way)
                    queue.append(to)
        return None

    # --- telling the AI ---

    def status(self) -> str:
        v, run, game = self._view(), self.run, self.game
        if not v.ready or not (v.party or v.x or v.y):
            return "The adventure hasn't started yet. Use press."
        lines = [f"Place: {game.place(v.place)}, at ({v.x}, {v.y}). Money: {v.money}. Badges: {v.badges.bit_count()}. Balls: {v.balls}."]
        leader, cap = self.referee.cap()
        lines.append(f"Level cap: {cap} for {leader}.")
        area = run.areas.get(game.place(v.place))
        if area:
            lines.append(f"This area's one Pokémon was {area['name']} ({area['result']}). No more catching here.")
        elif run.had_balls:
            lines.append("No wild Pokémon met here yet, so the first one may be caught.")
        for i, m in enumerate(v.party, 1):
            gone = run.roster.get(m.key, {}).get("status") == "dead"
            moves = ", ".join(f"{game.move(n)} {left}" for n, left in m.moves)
            lines.append(f"{i}. {m.nickname} ({game.species(m.species)}), level {m.level}, HP {m.hp}/{m.max_hp}: {moves}{'  LOST FOR GOOD, never use' if gone else ''}")
        if run.lost():
            lines.append("Lost so far: " + ", ".join(f"{m['nickname']} ({m['name']})" for m in run.lost()))
        if run.battle:
            b = run.battle
            lines.append(f"IN BATTLE against {b['who'] or 'a wild Pokémon'}." + (" You may catch this one." if b["can_catch"] else ""))
            if v.foe_out:
                lines.append(f"Facing {game.species(v.foe_out[0])}, level {v.foe_out[1]}, about {v.foe_out[2]}% health.")
        elif v.busy:
            lines.append("A message, a menu or a scene has the controls.")
        elif ground := game.ground(v):
            xs, ys = sorted({x for x, _ in ground}), sorted({y for _, y in ground})
            lines.append(f"Ground on screen, x {xs[0]} to {xs[-1]} (@ you, . open, # blocked or a door, N person or thing):")
            lines += [f"y {y:>3} " + "".join(ground[x, y] for x in xs) for y in ys]
        return "\n".join(lines)

    def picture(self) -> bytes:
        path = self.home / "screen.png"
        self.gba.shot(path)
        with Image.open(path) as im:
            im.convert("RGB").resize((im.width * 3, im.height * 3), Image.Resampling.NEAREST).save(self.home / "screen-big.png")
        return (self.home / "screen-big.png").read_bytes()

    # --- what the AI writes ---

    def note(self, topic: str, text: str) -> str:
        notes = read_notes(self.home)
        topic = " ".join(topic.replace("#", "").split())[:60]
        notes.pop(topic, None)
        if text.strip():
            notes[topic] = re.sub(r"^#", " #", text.strip(), flags=re.M)
        whole = "".join(f"# {t}\n{x}\n\n" for t, x in notes.items())
        if len(whole) > NOTES_MAX:
            return f"Not saved. Your notes would be {len(whole)} characters, and {NOTES_MAX} is the most. Shorten or empty a topic first."
        tmp = self.home / "notes.tmp"
        tmp.write_text(whole, "utf-8")
        tmp.replace(self.home / "notes.md")
        self._log("note", topic=topic, text=text)
        return "Saved." if text.strip() else "Removed."

    def tell(self, summary: str, lesson: str) -> str:
        if not self.run.pending:
            return "There's no milestone to tell about right now."
        self._log("tell", summary=summary, lesson=lesson)
        self._publish(summary.strip(), lesson.strip())
        self._save()
        return "Thank you. " + (self.closed() or "Carry on.")


def read_notes(home: Path) -> dict[str, str]:
    path = home / "notes.md"
    parts = re.split(r"^# (.+)$", path.read_text("utf-8"), flags=re.M)[1:] if path.exists() else []
    return {parts[i].strip(): parts[i + 1].strip() for i in range(0, len(parts), 2)}


def serve() -> None:
    from mcp.server import MCPServer
    from mcp.server.mcpserver import Image as Picture

    gba = GBA()
    player = Player(Path(os.environ["POKEBOT_HOME"]), Path(os.environ["POKEBOT_INBOX"]), gba, Game(gba), os.environ.get("POKEBOT_SAMPLE") == "1")
    server = MCPServer("leafgreen", log_level="ERROR")

    def show(said: str) -> list:
        return [f"{said}\n\n{player.status()}".strip(), Picture(data=player.picture(), format="png")]

    @server.tool(structured_output=False)
    def look() -> list:
        """See the screen and where things stand, without doing anything."""
        return show(player.closed())

    @server.tool(structured_output=False)
    def press(buttons: list[str], why: str) -> list:
        """Press up to 12 buttons in order: a, b, start, select, up, down, left, right, l, r, or wait (one second).
        Stops early if a battle starts or ends or something big happens. why: your real reason, in a sentence or two."""
        if closed := player.closed():
            return [closed]
        buttons = [b.lower().strip() for b in buttons]
        bad = [b for b in buttons if b not in KEYS and b != "wait"]
        if bad or not 1 <= len(buttons) <= 12:
            return [f"Nothing pressed. {'Unknown: ' + ', '.join(bad) if bad else 'Give 1 to 12 buttons.'}"]
        return show(player.press(buttons, why))

    @server.tool(structured_output=False)
    def walk(direction: str, steps: int, why: str) -> list:
        """Walk up, down, left or right, up to 20 tiles. Stops if something is in the way or comes up."""
        if closed := player.closed():
            return [closed]
        if direction not in STEPS or not 1 <= steps <= 20:
            return ["Direction is up, down, left or right, and steps is 1 to 20."]
        return show(player.walk([direction] * steps, why, direction=direction, steps=steps))

    @server.tool(structured_output=False)
    def walk_to(x: int, y: int, why: str) -> list:
        """Walk to a tile that is on screen, by the shortest way. The target may be a door."""
        if closed := player.closed():
            return [closed]
        path = player.route(x, y)
        if not path:
            return show("You are already there." if path == [] else "No way there over the tiles on screen.")
        return show(player.walk(path, why, to=[x, y]))

    @server.tool(structured_output=False)
    def note(topic: str, text: str) -> str:
        """Save what you learned under a topic, replacing what that topic said. Empty text removes the topic.
        Notes are all you'll remember after a break."""
        return player.note(topic, text)

    @server.tool(structured_output=False)
    def tell(summary: str, lesson: str) -> str:
        """After a milestone: how it happened and what you decided (one or two spoken sentences), and what you learned from it (one sentence)."""
        return player.tell(summary, lesson)

    server.run()


if __name__ == "__main__":
    try:
        serve()
    except BridgeError as e:
        raise SystemExit(str(e)) from None
