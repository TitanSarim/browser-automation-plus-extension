(async function () {
  if (!location.hostname.includes("indeed.com")) return;
  try {
    await ApplyBridge.logEvent("indeed content script ready", {
      path: location.pathname,
      version: "0.6.1",
    });
  } catch (err) {
    console.warn("[Apply Control] ready log", err);
  }
})();
