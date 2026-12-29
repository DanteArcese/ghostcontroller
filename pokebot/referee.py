"""Keeps the hardcore Nuzlocke rules, and the record of the run.

judge() looks at the game after every button press. When a rule was just broken it returns a
Foul, and the player rewinds to before it happened. Everything else goes into the record.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .game import BADGES, CAUGHT, CHAMPION, ELITE, GHOST, LEADERS, LESSONS, TRAINER, WON, Game, View

# The highest level each leader uses, in the usual order.
CAPS = {"Brock": 14, "Misty": 21, "Lt. Surge": 24, "Erika": 29, "Koga": 43, "Sabrina": 43, "Blaine": 47, "Giovanni": 50}
FINAL_CAP = 63  # the champion's best, checked before the first of the Elite Four
# Event -> the milestone it makes, biggest first
MILESTONES = {"champion": "champion", "wiped_out": "wiped_out", "elite_four": "elite_four", "gym_win": "gym", "loss": "loss", "start": "other"}


@dataclass
class Foul:
    rule: str
    far: bool = False  # rewind to before the battle, not just the last button. Only for how a battle begins
    forced: bool = False  # the game can cause this by itself, so rewinding may never help


@dataclass
class Run:
    """Saved as run.json after every action."""

    roster: dict[str, dict] = field(default_factory=dict)  # every Pokémon we ever had, by key
    areas: dict[str, dict] = field(default_factory=dict)  # place -> the first Pokémon met there and what became of it
    badges: int = 0
    had_balls: bool = False  # areas only count once the player can catch something
    battle: dict | None = None
    beaten: list[str] = field(default_factory=list)  # Elite Four members
    battles: int = 0
    actions: int = 0
    fouls: list[str] = field(default_factory=list)  # rules that were broken for good, because rewinding didn't help
    over: str = ""  # "", "wiped_out" or "champion"
    events: list[dict] = field(default_factory=list)  # since the last report
    pending: dict | None = None  # a report waiting for the player's own words

    def alive(self) -> list[dict]:
        return [m for m in self.roster.values() if m["status"] == "alive"]

    def lost(self) -> list[dict]:
        return [m for m in self.roster.values() if m["status"] == "dead"]


class Referee:
    def __init__(self, game: Game, run: Run):
        self.game, self.run = game, run

    # --- small helpers ---

    def cap(self) -> tuple[str, int]:
        for i, leader in enumerate(BADGES):
            if not self.run.badges >> i & 1:
                return leader, CAPS[leader]
        return "the Elite Four", FINAL_CAP

    def describe(self, species: int, level: int, **more) -> dict:
        return {"name": self.game.species(species), "level": level, "type": self.game.type(species), **more}

    def pokemon(self, key: str) -> dict:
        m = self.run.roster[key]
        return {"name": m["name"], "nickname": m["nickname"], "level": m["level"], "type": m["type"]}

    def event(self, type: str, headline: str, why: str, importance: int, **data) -> None:
        self.run.events.append({"type": type, "headline": headline, "why": why, "importance": importance, "data": data})

    def called(self, key: str) -> str:
        m = self.run.roster[key]
        return m["nickname"] if m["nickname"].upper() == m["name"].upper() else f"{m['nickname']} the {m['name']}"

    def _foe(self) -> dict | None:
        b = self.run.battle
        if not b or not b["foe"]:
            return None
        return {**b["foe"], **({"trainer": b["who"]} if b["who"] else {})}

    def _who(self, v: View) -> str:
        if not v.battle_flags & TRAINER:
            return ""
        if v.trainer in CHAMPION:
            return "the champion"
        name = (LEADERS | ELITE).get(v.trainer) or self.game.trainer(v.trainer)
        return "the rival" if name == "Terry" else name  # the cartridge's stand-in for the name you give the rival

    # --- the rules ---

    def judge(self, v: View, why: str = "") -> Foul | None:
        run = self.run
        if not v.ready or run.over:
            return None
        fouls: list[Foul] = []
        run.had_balls |= v.balls > 0
        if v.in_battle and v.foes and v.party:
            if not run.battle:
                fouls += self._battle_starts(v)
            fouls += self._during_battle(v)
        elif run.battle and not v.in_battle:
            fouls += self._battle_ends(v, why)
        if fouls:
            return fouls[0]
        if not run.battle:
            self._new_faces(v, why)
        self._update(v, why)
        for i, leader in enumerate(BADGES):
            if (v.badges & ~run.badges) >> i & 1:
                run.badges |= 1 << i
                self.event("gym_win", f"Beat {leader} for badge number {run.badges.bit_count()}", why, 9, leader=leader, badge=run.badges.bit_count(), level_cap=CAPS[leader])
        return None

    def _battle_starts(self, v: View) -> list[Foul]:
        run, fouls = self.run, []
        foe = v.foes[0]
        run.battle = {
            "who": self._who(v), "trainer": v.trainer, "place": self.game.place(v.place), "foe": self.describe(foe.species, foe.level), "foe_key": foe.key,
            "can_catch": False, "items": {str(k): n for k, n in v.items.items()}, "balls": v.balls, "size": len([m for m in v.party if m.hp]), "sent_out": False,
            "demo": bool(v.battle_flags & LESSONS), "told": [],
        }  # fmt: skip
        run.battles += 1
        if not v.battle_flags & (TRAINER | GHOST | LESSONS) and run.had_balls:
            area = run.battle["place"]
            if area not in run.areas:
                run.areas[area] = {**self.describe(foe.species, foe.level), "result": "met"}
                run.battle["can_catch"] = True
        # Between Elite Four fights there is no leaving, so their cap is checked on the way in.
        cap = CAPS.get(LEADERS.get(v.trainer, "")) or (FINAL_CAP if ELITE.get(v.trainer) == "Lorelei" else None)
        over = [f"{m.nickname} (level {m.level})" for m in v.party if cap and m.level > cap]
        if over:
            fouls.append(Foul(f"The level cap for {run.battle['who']} is {cap}, and {', '.join(over)} is above it. Leave them in the PC for this fight.", far=True))
        return fouls

    def _during_battle(self, v: View) -> list[Foul]:
        b, fouls = self.run.battle, []
        if b["demo"]:
            return []
        if v.foe_out:
            b["foe"] = self.describe(v.foe_out[0], v.foe_out[1])
        m = self.run.roster.get(v.mine_out)
        if m and m["status"] == "dead":
            fouls.append(Foul(f"{m['nickname']} fainted earlier, so it can never battle again. Put it in the PC, or at least not in front.", far=not b["sent_out"], forced=b["sent_out"]))
        b["sent_out"] |= bool(v.mine_out)
        if any(v.items.get(int(k), 0) < n for k, n in b["items"].items()):
            fouls.append(Foul("No items in battle. Only a Poké Ball, and only for the first Pokémon met in an area."))
        if v.balls < b["balls"] and not b["can_catch"]:
            fouls.append(Foul(self._no_catch(b)))
        b["balls"] = min(b["balls"], v.balls) if b["can_catch"] else b["balls"]
        return [f for f in fouls if f.rule not in b["told"]]

    @staticmethod
    def _no_catch(b: dict) -> str:
        return f"Only the first Pokémon met in each area may be caught, and {b['place']} has already had its one."

    def _battle_ends(self, v: View, why: str) -> list[Foul]:
        run, b = self.run, self.run.battle
        if b["demo"]:
            run.battle = None
            return []
        if v.outcome == CAUGHT:
            if not b["can_catch"]:
                return [Foul(self._no_catch(b))]
            run.areas[b["place"]].update(result="caught", key=b["foe_key"])
        elif b["can_catch"]:
            run.areas[b["place"]]["result"] = "got away"
        self._update(v, why)  # anyone who fainted on the last turn, while the foe is still known
        if v.outcome == WON and b["trainer"]:
            standing = len([m for m in v.party if m.hp])
            if b["trainer"] in ELITE and b["who"] not in run.beaten:
                run.beaten.append(b["who"])
                self.event("elite_four", f"Beat {b['who']} of the Elite Four", why, 9, leader=b["who"], score=[["Ghost", standing], [b["who"], 0]])
            elif b["trainer"] in CHAMPION:
                run.over = "champion"
                self.event("champion", "Beat the champion", why, 10, leader="the champion", score=[["Ghost", standing], ["Champion", 0]])
            elif standing == 1 and b["size"] >= 3:
                self.event("close_call", f"Beat {b['who']} with one Pokémon left", why, 7, foe=self._foe(), score=[["Ghost", 1], [b["who"], 0]])
        run.battle = None
        return []

    def _new_faces(self, v: View, why: str) -> None:
        run = self.run
        for m in v.party:
            if m.key in run.roster:
                continue
            area = self.game.place(v.place)
            caught = next((a for a, x in run.areas.items() if x.get("key") == m.key), None)
            first = not run.roster
            run.roster[m.key] = {
                **self.describe(m.species, m.level), "nickname": m.nickname, "species": m.species, "area": caught or area, "met_level": m.level,
                "status": "alive", "how": "caught" if caught else "starter" if first else "given",
            }  # fmt: skip
            name = self.game.species(m.species)
            if first:
                self.event("start", f"Choose {name} as the first partner", why, 9, pokemon=self.pokemon(m.key), area=area)
            else:
                self.event("catch", f"Catch {self.called(m.key)}" if caught else f"Get {self.called(m.key)}", why, 6, pokemon=self.pokemon(m.key), area=caught or area)

    def _update(self, v: View, why: str) -> None:
        run = self.run
        for m in v.party:
            known = run.roster.get(m.key)
            if not known or m.egg:
                continue
            if m.species != known["species"]:
                before = known["name"]
                known.update(species=m.species, **{k: x for k, x in self.describe(m.species, m.level).items() if k != "level"})
                self.event("evolve", f"{m.nickname if m.nickname.upper() != before.upper() else before} evolves into {known['name']}", "", 5, pokemon=self.pokemon(m.key), was=before)
            known["level"], known["nickname"] = m.level, m.nickname
            if m.hp == 0 and known["status"] == "alive":
                known["status"] = "dead"
                foe = self._foe()
                area = run.battle["place"] if run.battle else self.game.place(v.place)
                known["lost_in"], known["lost_to"] = area, foe
                by = f"{foe['trainer']}’s {foe['name']}" if foe and "trainer" in foe else f"a wild {foe['name']}" if foe else "poison"
                self.event("loss", f"Lose {self.called(m.key)} to {by}", why, 9, pokemon=self.pokemon(m.key), area=area, **({"foe": foe} if foe else {}))
        fighters = [m for m in v.party if not m.egg]
        if fighters and all(m.hp == 0 for m in fighters) and not run.over:
            run.over = "wiped_out"
            foe = self._foe()
            self.event("wiped_out", "The whole team has fainted", why, 10, **({"foe": foe} if foe else {}))

    def let_go(self, foul: Foul) -> None:
        """Rewinding didn't help, so write the foul down and stop mentioning it in this battle."""
        self.run.fouls.append(foul.rule)
        if self.run.battle:
            self.run.battle["told"].append(foul.rule)

    # --- milestones ---

    def milestone(self) -> str | None:
        """What to report now, if anything. Waits for a battle to finish, so one fight makes one report."""
        run = self.run
        if run.battle and not run.over:
            return None
        kinds = {e["type"] for e in run.events}
        if len(run.beaten) < 4:
            kinds.discard("elite_four")  # one report for all four
        return next((report for kind, report in MILESTONES.items() if kind in kinds), None)

    def snapshot(self) -> dict:
        return asdict(self.run)

