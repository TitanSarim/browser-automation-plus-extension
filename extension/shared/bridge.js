/** Talk to local Apply Control API via background worker (HTTPS pages cannot fetch http://127.0.0.1). */
(function (global) {
  const API = "http://127.0.0.1:8030";
  let dead = false;
  let deadLogged = false;

  function runtimeAlive() {
    try {
      const rt = typeof chrome !== "undefined" ? chrome.runtime : null;
      return !!(rt && rt.id && typeof rt.sendMessage === "function");
    } catch (_) {
      return false;
    }
  }

  function markDead(reason) {
    dead = true;
    if (deadLogged) return;
    deadLogged = true;
    console.warn(
      "[Apply Control] extension context dead — reload the extension, then close & reopen this tab.",
      reason || ""
    );
  }

  function isFatalRuntimeError(msg) {
    const s = String(msg || "");
    if (/failed to fetch|networkerror|load failed|net::/i.test(s)) return false;
    return /extension context invalidated|receiving end does not exist|could not establish connection/i.test(s);
  }

  function sendRuntime(message) {
    return new Promise((resolve, reject) => {
      if (dead || !runtimeAlive()) {
        markDead("no chrome.runtime");
        reject(new Error("Extension context invalidated"));
        return;
      }
      try {
        chrome.runtime.sendMessage(message, (response) => {
          const err = chrome.runtime && chrome.runtime.lastError;
          if (err) {
            const msg = String(err.message || err);
            if (isFatalRuntimeError(msg)) markDead(msg);
            reject(new Error(msg));
            return;
          }
          resolve(response);
        });
      } catch (err) {
        const msg = String(err && err.message ? err.message : err);
        if (isFatalRuntimeError(msg)) markDead(msg);
        reject(err);
      }
    });
  }

  async function api(path, body, method) {
    if (dead) {
      return { ok: false, error: "Extension context invalidated" };
    }
    if (!runtimeAlive()) {
      markDead("runtime gone");
      return { ok: false, error: "Extension context invalidated" };
    }
    const resolved = method || "POST";
    try {
      const out = await sendRuntime({
        type: "api",
        path,
        method: resolved,
        body: body === undefined ? null : body,
      });
      // Background returns { ok, status, data } from apiFetch.
      if (out && typeof out === "object" && "data" in out) {
        return out;
      }
      return { ok: true, status: 200, data: out };
    } catch (err) {
      const msg = String(err && err.message ? err.message : err);
      if (isFatalRuntimeError(msg)) markDead(msg);
      return { ok: false, error: msg };
    }
  }

  async function heartbeat() {
    const response = await api("/api/agent/heartbeat", {
      tab_url: location.href,
      host: location.hostname,
      title: document.title,
    });
    if (!response.ok || (global.__ACTIVE_COMMAND__ &&
        response.data?.active_command_id !== global.__ACTIVE_COMMAND__)) {
      response.data = { ...(response.data || {}), kill_switch: true, allow_submit: false };
    }
    return response;
  }

  async function sendPageState() {
    const state = global.ApplyDom ? global.ApplyDom.pageState() : { url: location.href };
    return api("/api/agent/page-state", state);
  }

  async function logEvent(message, data, level) {
    return api("/api/agent/event", { level: level || "info", message, data: data || {} });
  }

  async function confirmSubmission() {
    for (let attempt = 0; attempt < 15; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      if (/application (?:(?:has been|was) )?(?:successfully )?(?:submitted|sent|received)|thank you for applying/i.test(document.body.innerText)) return true;
    }
    return false;
  }

  global.ApplyBridge = {
    confirmSubmission,
    API,
    api,
    heartbeat,
    sendPageState,
    logEvent,
    sendRuntime,
    isDead: () => dead || !runtimeAlive(),
    markDead,
    isFatalRuntimeError,
  };
})(self);
