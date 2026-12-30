// Digging, the way the game itself does it. Mineflayer works out how long a dig takes once, at the start, and then calls
// the block gone without asking the server. A bot that starts to float halfway digs five times slower, so it ended up
// swimming into stone that only it thought was gone, and drowned.
export function digLikeAPlayer(bot, { tick = 50, patience = 1500 } = {}) {
  const say = (status, block) => bot._client.write("block_dig", { status, location: block.position, face: 1, sequence: status === 1 ? 0 : bot._nextSequence() });
  bot.dig = async (block, forceLook = true) => {
    if (!block) throw new Error("nothing to dig");
    const now = bot.blockAt?.(block.position, false);
    if (now && now.type !== block.type) return; // gone already
    if (bot.digTime(block) === Infinity) throw new Error("it won't budge");
    await bot.lookAt(block.position.offset(0.5, 0.5, 0.5), forceLook === "ignore" ? false : forceLook);
    if (bot.targetDigBlock) bot.stopDigging();
    const event = `blockUpdate:${block.position}`;
    await new Promise((ok, no) => {
      let done = 0, last = performance.now(), swung = 0, sent = 0;
      const end = (e, name) => {
        clearInterval(timer);
        bot.off(event, changed);
        if (bot.targetDigBlock === block) bot.targetDigBlock = bot.targetDigFace = null;
        bot.stopDigging = () => {};
        bot.lastDigTime = performance.now();
        bot.emit(name, block);
        e ? no(e) : ok();
      };
      const changed = (_, now) => {
        if (now && now.type !== block.type) end(null, "diggingCompleted");
      };
      const timer = setInterval(() => {
        const t = performance.now(), needs = bot.digTime(block); // changes when it floats, lands or puts its head under
        if (!sent) done += (t - last) / Math.max(1, needs);
        last = t;
        if (t - swung > 350) bot.swingArm(), (swung = t);
        if (!sent && done >= 1) say(2, block), (sent = t);
        // Only the server says it's gone.
        else if (sent && t - sent > patience) end(new Error("the block is still there"), "diggingAborted");
      }, tick);
      bot.targetDigBlock = block;
      bot.targetDigFace = 1;
      bot.on(event, changed);
      bot.stopDigging = () => {
        if (bot.targetDigBlock !== block) return;
        say(1, block);
        end(new Error("Digging aborted"), "diggingAborted");
      };
      say(0, block);
    });
  };
}
