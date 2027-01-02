import assert from "node:assert/strict";
import test from "node:test";
import { pollVisible } from "../src/api/poll.ts";

function setup(t) {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"] });
  globalThis.window = Object.assign(new EventTarget(), { setTimeout, clearTimeout });
  globalThis.document = Object.assign(new EventTarget(), { visibilityState: "visible" });
  t.after(() => {
    delete globalThis.window;
    delete globalThis.document;
  });
  return (state) => {
    document.visibilityState = state;
    document.dispatchEvent(new Event("visibilitychange"));
  };
}

test("no initial duplicate, no hidden polling, one refresh after missed ticks", async (t) => {
  const visibility = setup(t);
  let count = 0;
  const stop = pollVisible(async () => { count++; }, 30000, false, true);
  t.mock.timers.tick(29999);
  assert.equal(count, 0);
  t.mock.timers.tick(1);
  await Promise.resolve();
  assert.equal(count, 1);
  visibility("hidden");
  t.mock.timers.tick(600000);
  assert.equal(count, 1);
  visibility("visible");
  t.mock.timers.tick(0);
  await Promise.resolve();
  assert.equal(count, 2);
  stop();
  t.mock.timers.tick(30000);
  assert.equal(count, 2);
});

test("a slow request cannot overlap the next one or restart after unmount", async (t) => {
  const visibility = setup(t);
  let count = 0;
  let finish;
  const stop = pollVisible(() => new Promise(resolve => { count++; finish = resolve; }), 300000);
  t.mock.timers.tick(0);
  visibility("hidden");
  t.mock.timers.tick(600000);
  visibility("visible");
  t.mock.timers.tick(0);
  assert.equal(count, 1);
  stop();
  finish();
  await Promise.resolve();
  t.mock.timers.tick(600000);
  assert.equal(count, 1);
});
