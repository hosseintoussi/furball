// Only windows of apps: an ordinary browser window stays as the user has it. Answers whether the page has its full size.
chrome.runtime.onMessage.addListener((m, from, answer) => {
  (async () => {
    if (from.frameId !== 0 || (await chrome.windows.get(from.tab.windowId)).type === "normal") return answer(true);
    const now = await chrome.tabs.getZoom(from.tab.id);
    const to = m.need ? Math.min(1, Math.max(0.5, Math.floor((m.room * now / m.need) * 100) / 100)) : 1;
    if (Math.abs(to - now) > 0.008) {
      await chrome.tabs.setZoomSettings(from.tab.id, { scope: "per-tab" });
      await chrome.tabs.setZoom(from.tab.id, to);
    }
    answer(to === 1);
  })().catch(() => answer(false));
  return true;
});
