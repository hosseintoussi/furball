// Is the page wider than its window? Then zoom.js makes it smaller. `need` is the least width this page can live with.
let need = 0, tries = 0, timer = 0;

function measure() {
  const wide = document.documentElement.scrollWidth, room = document.documentElement.clientWidth;
  if (!room || tries > 4 || (wide <= room + 2 && !need)) return;
  if (wide > room + 2) { need = Math.max(need, wide); tries++; }  // a page that grows with every step can't be made to fit
  chrome.runtime.sendMessage({ need: tries > 4 ? 0 : need, room }, (full) => {
    if (chrome.runtime.lastError) return;
    if (full) need = 0;
  });
}

function soon(ms) { clearTimeout(timer); timer = setTimeout(measure, ms); }

let width = 0;
addEventListener("resize", () => {
  const now = Math.round(window.outerWidth);
  if (now !== width) { width = now; tries = 0; }  // the window itself, not our zoom
  soon(250);
});
for (const ms of [300, 1500, 4000, 10000, 20000]) setTimeout(measure, ms);  // apps build themselves up slowly
