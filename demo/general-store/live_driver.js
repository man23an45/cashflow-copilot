// Types a day into the live Chat through the app's own screen, the way the owner would. Used by /test.
// 1. Open Chat in the shop "demo shop 1" and check the shop's name.
// 2. Run this file in the page, with QUEUE replaced by the output of: simulate_day.py --live <date>
// 3. Every 30 seconds or so, read: ({ state: __state, left: __q.length, stopped: __log.at(-1) })
// It presses Confirm only on a slip that is expected and names the right item and person. On anything else it stops
// and leaves the slip open to look at. To go on after a stop, fix the cause, then run __play() again: __q still holds
// the message it stopped at, so first check in the Entries log that it wasn't saved.
window.__q = QUEUE;
window.__log = [];
window.__play = async () => {
  window.__state = "running";
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, ms) => { const t = Date.now(); while (Date.now() - t < ms) { const v = f(); if (v) return v; await wait(120); } return null; };
  const type = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
  const all = () => [...document.querySelectorAll(".thread-list > li")];
  const stop = (rec, why) => { rec.stopped = why; window.__log.push(rec); window.__state = "stopped"; };
  while (window.__q.length) {
    const [say, save, names] = window.__q[0];
    const box = await until(() => document.querySelector("#question"), 25000);
    const rec = { say, save };
    if (!box) return stop(rec, "Chat is not open");
    const before = all().length;
    type.call(box, say);
    box.dispatchEvent(new Event("input", { bubbles: true }));
    await until(() => !document.querySelector(".composer .send").disabled, 8000);
    document.querySelector(".composer .send").click();
    const done = await until(() => all().length >= before + 2 && !document.querySelector(".msg-working") && all().at(-1).matches(".msg-assistant,.msg-error"), 45000);
    const li = all().at(-1), slip = li.querySelector(".slip.is-open");
    rec.reply = (slip ?? li).innerText.replace(/\s+/g, " ").slice(0, 260);
    if (!done || li.matches(".msg-error")) return stop(rec, "no answer");      // may be the limit on messages a minute: wait, then __play()
    if (!save && slip) return stop(rec, "a slip where none should be: do not confirm it");
    if (save) {
      if (!slip) return stop(rec, "no slip");
      if (!names.every((n) => slip.innerText.includes(n))) return stop(rec, "the slip names something else: do not confirm it");
      slip.querySelector(".confirm-bar .btn-primary").click();
      const end = await until(() => { const c = [...document.querySelectorAll(".slip")].at(-1).className; return /is-(saved|failed|duplicate)/.test(c) && c; }, 30000);
      if (!/is-saved/.test(end ?? "")) return stop(rec, "not saved: " + end);
    }
    window.__log.push(rec);
    window.__q.shift();
    await wait(500);
  }
  window.__state = "done";
};
window.__play();
"started";
