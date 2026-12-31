// Crafting, one click at a time. Mineflayer clicks without waiting, and writes down the result before the server has made
// it. When the server's answer to an earlier click arrives halfway, the two disagree about what the bot is holding, and
// items stay behind in the grid. Here every click asks the server for the whole inventory, and only that counts.
import { createRequire } from "node:module";

const items = createRequire(import.meta.url)("prismarine-item");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** A table opens at once or not at all, and waiting on for it has drowned the bot. */
async function open(bot, table) {
  let moved = 0; // how often the server put it back in the meantime, for finding out why it didn't open
  const count = () => moved++;
  bot._client.on("position", count);
  try {
    return await Promise.race([bot.openBlock(table), sleep(3000).then(() => Promise.reject(new Error(`the table didn't open (put back ${moved} times)`)))]);
  } finally {
    bot._client.off("position", count);
  }
}

export async function craftLikeAPlayer(bot, recipe, table) {
  const Item = items(bot.registry), size = table ? 3 : 2, grid = Array.from({ length: size * size }, (_, i) => i + 1);
  const window = table ? await open(bot, table) : bot.inventory;
  const click = async (slot, button = 0, mode = 0) => {
    const event = `setWindowItems:${window.id}`;
    let heard, timer;
    const answer = new Promise((ok, no) => {
      heard = ok;
      timer = setTimeout(() => no(new Error("the server didn't answer")), 5000);
    });
    bot.once(event, heard);
    try {
      // A state the server never had makes it send everything back.
      bot._client.write("window_click", { windowId: window.id, stateId: -1, slot, mouseButton: button, mode, changedSlots: [], cursorItem: Item.toNotch(window.selectedItem) });
      await answer;
    } finally {
      clearTimeout(timer);
      bot.off(event, heard);
    }
    await sleep(50); // what belongs to the same answer
  };
  const mine = () => Array.from({ length: window.inventoryEnd - window.inventoryStart }, (_, i) => window.inventoryStart + i);
  /** Puts down what it's holding, on more of the same or in an empty slot. */
  const letGo = async () => {
    for (let i = 0; i < 4 && window.selectedItem; i++) {
      const held = window.selectedItem, slot = mine().find((s) => window.slots[s]?.type === held.type && window.slots[s].count + held.count <= held.stackSize) ?? mine().find((s) => !window.slots[s]);
      if (slot === undefined) throw new Error("no room");
      await click(slot);
    }
  };
  const tidy = async () => {
    await letGo();
    for (const s of grid) if (window.slots[s]) await click(s, 0, 1);
  };
  try {
    await click(-999, 2, 5); // changes nothing, but shows what is really there
    await tidy();
    const cells = recipe.inShape
      ? recipe.inShape.flatMap((row, y) => row.map((need, x) => [1 + x + size * y, need.id]))
      : recipe.ingredients.map((need, i) => [1 + i, need.id]);
    for (const [slot, id] of cells.filter(([, id]) => id !== -1).sort((a, b) => a[1] - b[1])) {
      if (window.selectedItem?.type !== id) {
        await letGo();
        const from = mine().find((s) => window.slots[s]?.type === id);
        if (from === undefined) throw new Error("missing something");
        await click(from);
      }
      await click(slot, 1); // one of them
    }
    await letGo();
    if (window.slots[0]?.type !== recipe.result.id) throw new Error("it didn't come together");
    await click(0, 0, 1);
  } finally {
    if (bot.isAlive !== false) await tidy().catch(() => {});
    if (table) bot.closeWindow(window);
  }
}
