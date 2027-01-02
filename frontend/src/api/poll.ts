// One timer per visible subscription. Skip missed ticks instead of replaying them.
export function pollVisible(
  run: () => Promise<void>,
  interval: number,
  immediate = true,
  refreshOnReturn = false,
) {
  let timer: number | undefined;
  let running = false;
  let stopped = false;
  let due = Date.now() + (immediate ? 0 : interval);

  function schedule() {
    window.clearTimeout(timer);
    if (stopped || running || document.visibilityState !== "visible") return;
    timer = window.setTimeout(tick, Math.max(0, due - Date.now()));
  }

  async function tick() {
    if (stopped || running || document.visibilityState !== "visible") return;
    running = true;
    due = Date.now() + interval;
    try {
      await run();
    } finally {
      running = false;
      if (due <= Date.now()) due = Date.now() + interval;
      schedule();
    }
  }

  function resume() {
    if (refreshOnReturn && !running) due = Date.now();
    schedule();
  }

  schedule();
  document.addEventListener("visibilitychange", resume);
  window.addEventListener("online", resume);
  return () => {
    stopped = true;
    window.clearTimeout(timer);
    document.removeEventListener("visibilitychange", resume);
    window.removeEventListener("online", resume);
  };
}
