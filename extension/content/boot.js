(async function () {
  try {
    await ApplyBridge.logEvent("content boot", {
      host: location.hostname,
      path: location.pathname,
      version: "0.5.3",
    });
  } catch (_) {
    /* ignore */
  }
})();
