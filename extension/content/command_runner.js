/** Execute agent commands (driven by background poller). */
(function (global) {
  const VERSION = "0.6.1";

  // Content scripts share an isolated world (not the page). Wipe leftover
  // intervals/timeouts from older extension builds that had no stopTick().
  try {
    if (global.__APPLY_TICK_ID__ != null) {
      clearInterval(global.__APPLY_TICK_ID__);
      global.__APPLY_TICK_ID__ = null;
    }
    if (global.ApplyCommands && typeof global.ApplyCommands.stopTick === "function") {
      ApplyCommands.stopTick();
    }
    for (let i = 1; i < 100000; i++) {
      clearInterval(i);
      clearTimeout(i);
    }
  } catch (_) {
    /* ignore */
  }

  let busy = false;
  let tickTimer = null;
  let stopped = false;


  async function runCommand(cmd) {
    if (!cmd || !cmd.id) return { error: "no command" };
    if (global.ApplyBridge && ApplyBridge.isDead()) {
      return { error: "Extension context invalidated — reload extension and refresh tab" };
    }
    const action = cmd.action;
    const payload = cmd.payload || {};
    try {
      if (action === "observe") {
        const state = ApplyDom.pageState();
        await ApplyBridge.sendPageState();
        return { result: { state } };
      }
      if (action === "click") {
        const r = ApplyDom.clickText(payload.text || payload.label || "");
        return { result: r, error: r.ok ? null : r.error };
      }
      if (action === "fill") {
        const r = ApplyDom.fill(payload.label || payload.selector, payload.value || "");
        return { result: r, error: r.ok ? null : r.error };
      }
      if (action === "navigate") {
        return { result: { deferred_to_background: true, url: payload.url } };
      }
      if (action === "easy_apply_run" || action === "easy_apply_step") {
        const result = await ApplyEasy.runEasyApply(payload);
        return { result };
      }
      if (action === "indeed_apply_run") {
        const result = await ApplyExternal.runIndeedApply(payload);
        return { result };
      }
      if (action === "external_apply_run") {
        const result = await ApplyExternal.runExternalApply(payload);
        return { result };
      }
      if (action === "board_apply_run") {
        const result = await ApplyBoard.runBoardApply(payload);
        return { result };
      }
      if (action === "board_discover") {
        const result = await ApplyBoard.runBoardDiscover(payload);
        return { result };
      }
      if (action === "li_posts_discover") {
        if (!global.ApplyLinkedIn || typeof ApplyLinkedIn.runLiPostsDiscover !== "function") {
          return { error: "ApplyLinkedIn missing — reload extension on a LinkedIn tab" };
        }
        const result = await ApplyLinkedIn.runLiPostsDiscover(payload);
        return { result };
      }
      if (action === "li_jobs_discover") {
        if (!global.ApplyLinkedIn || typeof ApplyLinkedIn.runLiJobsDiscover !== "function") {
          return { error: "ApplyLinkedIn missing — reload extension on a LinkedIn jobs tab" };
        }
        const result = await ApplyLinkedIn.runLiJobsDiscover(payload);
        return { result };
      }
      if (action === "google_serp_discover") {
        if (!global.ApplyGoogleSerp || typeof ApplyGoogleSerp.runGoogleSerpDiscover !== "function") {
          return { error: "ApplyGoogleSerp missing — reload extension on the Google tab" };
        }
        const result = await ApplyGoogleSerp.runGoogleSerpDiscover(payload);
        return { result };
      }
      if (action === "profile_review") {
        const result = await ApplyBoard.runProfileReview(payload);
        return { result };
      }
      return { error: `unsupported action: ${action}` };
    } catch (err) {
      return { error: String(err) };
    }
  }

  function stopTick() {
    stopped = true;
    if (tickTimer != null) {
      clearInterval(tickTimer);
      tickTimer = null;
    }
    if (global.__APPLY_TICK_ID__ != null) {
      clearInterval(global.__APPLY_TICK_ID__);
      global.__APPLY_TICK_ID__ = null;
    }
  }

  function safeSendResponse(sendResponse, payload) {
    try {
      sendResponse(payload);
    } catch (_) {
      /* channel already closed */
    }
  }

  try {
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
      chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
        if (!global.ApplyBridge || ApplyBridge.isDead()) {
          safeSendResponse(sendResponse, { error: "Extension context invalidated" });
          return false;
        }
        if (msg?.type === "ping") {
          safeSendResponse(sendResponse, { ok: true, href: location.href, version: VERSION });
          return false;
        }
        if (msg?.type === "run_command") {
          if (busy) {
            safeSendResponse(sendResponse, { error: "busy" });
            return false;
          }
          busy = true;
          global.__ACTIVE_COMMAND__ = msg.command.id;
          runCommand(msg.command)
            .then((out) => safeSendResponse(sendResponse, out))
            .catch((err) => safeSendResponse(sendResponse, { error: String(err) }))
            .finally(() => {
              busy = false;
            });
          return true;
        }
        return false;
      });
    }
  } catch (_) {
    /* context already dead */
  }

  async function tick() {
    if (stopped) return;
    if (!global.ApplyBridge || ApplyBridge.isDead()) {
      stopTick();
      return;
    }
    try {
      const hb = await ApplyBridge.heartbeat();
      if (stopped || ApplyBridge.isDead()) return;
      await ApplyBridge.sendPageState();
      // Nudge background poll so MV3 SW does not stay asleep with queued commands.
      try {
        chrome.runtime.sendMessage({ type: "poll_now" }, () => void chrome.runtime.lastError);
      } catch (_) {
        /* ignore */
      }
      // Only backend-owned commands may advance application forms.
    } catch (err) {
      const msg = String(err && err.message ? err.message : err);
      // Network/API blips are soft. Only stop on real extension invalidation.
      if (ApplyBridge.isFatalRuntimeError(msg)) {
        ApplyBridge.markDead(msg);
        stopTick();
        return;
      }
      if (ApplyBridge.isDead()) stopTick();
    }
  }

  if (global.ApplyBridge && !ApplyBridge.isDead()) {
    tick();
    tickTimer = setInterval(tick, 8000);
    global.__APPLY_TICK_ID__ = tickTimer;
  }

  global.ApplyCommands = { runCommand, stopTick, version: VERSION };
})(self);
