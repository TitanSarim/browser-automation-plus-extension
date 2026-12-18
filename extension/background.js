const API_BASE = "http://127.0.0.1:8030";
const CONTENT_FILES = [
  "shared/dom.js",
  "shared/bridge.js",
  "content/easy_apply.js",
  "content/external_apply.js",
  "content/board_sites.js",
  "content/google_serp.js",
  "content/linkedin.js",
  "content/command_runner.js",
];

let pollBusy = false;

async function pingTab(tabId) {
  let timer;
  try {
    return await Promise.race([
      chrome.tabs.sendMessage(tabId, { type: "ping" }).catch(() => null),
      new Promise(resolve => { timer = setTimeout(() => resolve(null), 1500); }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

async function apiFetch(path, method = "GET", body = null) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: method === "GET" || body == null ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

async function agentTabs() {
  const tabs = await chrome.tabs.query({ url: ["https://*.linkedin.com/*", "https://*.indeed.com/*", "https://*.bayt.com/*", "https://*.naukrigulf.com/*"] });
  return tabs.filter(tab => tab.id != null);
}

async function listSmartApplyTabs() {
  const tabs = await chrome.tabs.query({
    url: ["*://smartapply.indeed.com/*", "*://*.indeed.com/*"],
  });
  return tabs.filter((t) => /smartapply\.indeed\.com|indeedapply/i.test(t.url || ""));
}

/**
 * Wait for a SmartApply tab that is NEW since `ignoreTabIds` (or any if empty set
 * after we closed stale ones). Never return a pre-existing leftover form tab.
 */
async function waitForSmartApplyTab(timeoutMs = 18000, ignoreTabIds = null, openerId = null) {
  const ignore = ignoreTabIds || new Set();
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const tabs = await listSmartApplyTabs();
    const hit = tabs.find((t) => t?.id != null && !ignore.has(t.id) && t.openerTabId === openerId);
    if (hit) return hit;
    await new Promise((r) => setTimeout(r, 700));
  }
  return null;
}

function nukeContentTimers() {
  try {
    if (self.__APPLY_TICK_ID__ != null) {
      clearInterval(self.__APPLY_TICK_ID__);
      self.__APPLY_TICK_ID__ = null;
    }
    if (self.ApplyCommands && typeof self.ApplyCommands.stopTick === "function") {
      self.ApplyCommands.stopTick();
    }
    // Isolated world only — does not clear LinkedIn page timers.
    for (let i = 1; i < 100000; i++) {
      clearInterval(i);
      clearTimeout(i);
    }
  } catch (_) {
    /* ignore */
  }
}

function filesForUrl(url) {
  const u = String(url || "").toLowerCase();
  if (u.includes("google.") || u.includes("bing.com")) {
    return ["shared/dom.js", "shared/bridge.js", "content/google_serp.js", "content/command_runner.js", "content/boot.js"];
  }
  if (u.includes("linkedin.com")) {
    return CONTENT_FILES.concat(["content/boot.js"]);
  }
  // Indeed / Bayt / Naukrigulf
  return [
    "shared/dom.js",
    "shared/bridge.js",
    "content/easy_apply.js",
    "content/external_apply.js",
    "content/board_sites.js",
    "content/command_runner.js",
    "content/boot.js",
  ];
}

async function ensureContent(tabId) {
  let tabUrl = "";
  try {
    const tab = await chrome.tabs.get(tabId);
    tabUrl = tab.url || "";
  } catch {
    /* ignore */
  }
  const low = tabUrl.toLowerCase();
  if (
    !tabUrl ||
    low.startsWith("chrome://") ||
    low.startsWith("chrome-extension://") ||
    low.startsWith("about:") ||
    low.includes("google.com/search/warmup")
  ) {
    return false;
  }
  try {
    const pong = await pingTab(tabId);
    // Prefer a live 0.5.7+ script; older builds still say ok but keep zombie ticks.
    if (pong?.ok && String(pong.version || "").localeCompare("0.6.0", undefined, { numeric: true }) >= 0) {
      return true;
    }
  } catch {
    /* inject below */
  }
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      func: nukeContentTimers,
    });
    await chrome.scripting.executeScript({
      target: { tabId },
      files: filesForUrl(tabUrl),
    });
    return true;
  } catch (err) {
    console.warn("[Apply Control] inject failed", tabId, err);
    // Retry once after a short delay (Google/Bing often still loading).
    try {
      await new Promise((r) => setTimeout(r, 1500));
      await chrome.scripting.executeScript({
        target: { tabId },
        files: filesForUrl(tabUrl),
      });
      return true;
    } catch (err2) {
      console.warn("[Apply Control] inject retry failed", tabId, err2);
      return false;
    }
  }
}

async function dispatchCommand(cmd) {
  if (!cmd) return;
  const stored = await chrome.storage.session.get(["workerTabId", "workerJobId"]);
  let tab = null;
  if (stored.workerTabId != null) {
    try { tab = await chrome.tabs.get(stored.workerTabId); } catch (_) {}
  }
  if (cmd.action === "navigate" && cmd.payload?.url) {
    const dest = String(cmd.payload.url);
    if (!/^https?:/.test(dest)) throw new Error("unsupported_navigation_url");
    // Discover: reuse an Indeed SERP tab that already passed Cloudflare instead of
    // reloading sa.indeed.com and hitting "Verify you are human" again.
    if (!cmd.payload.job_id && /indeed\.com\/jobs/i.test(dest)) {
      const readyIndeed = (await agentTabs()).find((candidate) => {
        const u = candidate.url || "";
        const title = candidate.title || "";
        return (
          /indeed\.com\/jobs/i.test(u) &&
          !/just a moment|security check|additional verification|verify you are human/i.test(title)
        );
      });
      if (readyIndeed?.id) {
        tab = readyIndeed;
        await chrome.tabs.update(tab.id, { active: true });
        await chrome.storage.session.set({ workerTabId: tab.id, workerJobId: null });
        await apiFetch("/api/agent/commands/ack", "POST", {
          id: cmd.id,
          result: { url: tab.url, tabId: tab.id, reused: true },
          error: null,
        });
        return;
      }
    }
    if (cmd.payload.job_id && indeedJob(dest) && !sameIndeedJob(tab?.url, dest)) {
      tab = (await agentTabs()).find(candidate => sameIndeedJob(candidate.url, dest)) || tab;
    } else if (!tab && cmd.payload.job_id) {
      tab = (await agentTabs()).find(candidate => sameLinkedInJob(candidate.url, dest));
    }
    if (!tab) tab = await chrome.tabs.create({ url: dest, active: true });
    else if (cmd.payload.job_id && sameIndeedJob(tab.url, dest) && !tab.pendingUrl) {
      await chrome.tabs.update(tab.id, { active: true });
    } else if (!(cmd.payload.job_id && sameLinkedInJob(tab.url, dest))) {
      tab = await chrome.tabs.update(tab.id, { url: dest, active: true });
    }
    await chrome.storage.session.set({ workerTabId: tab.id, workerJobId: cmd.payload.job_id || null });
    const start = Date.now();
    while (Date.now() - start < 45000) {
      const current = await chrome.tabs.get(tab.id);
      // While Chrome is navigating, url and title can still describe the previous board.
      if (current.status === "complete" && !current.pendingUrl && current.url !== "about:blank") {
        if (cmd.payload.job_id && /^(?:just a moment|access denied|security verification)/i.test(current.title || "")) {
          throw new Error("platform_verification_required");
        }
        break;
      }
      if (cmd.payload.job_id && sameLinkedInJob(current.url, dest)) {
        const ready = await pingTab(tab.id);
        if (ready?.ok && sameLinkedInJob(ready.href, dest)) break;
      }
      await new Promise(r => setTimeout(r, 500));
    }
    const loaded = await chrome.tabs.get(tab.id);
    if (loaded.status !== "complete") {
      const ready = await pingTab(tab.id);
      if (!(cmd.payload.job_id && ready?.ok && sameLinkedInJob(ready.href, dest))) {
        throw new Error("navigation_timeout");
      }
    }
    await apiFetch("/api/agent/commands/ack", "POST", {
      id: cmd.id, result: { url: loaded.url, tabId: tab.id }, error: null,
    });
    return;
  }
  if (!tab || (cmd.payload?.job_id && stored.workerJobId !== cmd.payload.job_id)) {
    await apiFetch("/api/agent/commands/ack", "POST", {
      id: cmd.id, result: {}, error: "assigned_job_tab_missing",
    });
    return;
  }

  // Indeed apply: stay on the job page, click Apply, then follow ONLY a newly
  // opened SmartApply tab. Never reuse a leftover SmartApply from another job.
  const indeedOrigin = cmd.action === "indeed_apply_run" ? tab.id : null;
  const indeedExisting = indeedOrigin == null ? null : new Set((await listSmartApplyTabs()).map(t => t.id));
  if (cmd.action === "indeed_apply_run") {
    // Preserve existing tabs; follow only the new assigned application tab.
    const beforeIds = new Set((await listSmartApplyTabs()).map((t) => t.id));
    let smart = null;
    let openResult = null;
    try {
      await chrome.tabs.update(tab.id, { active: true });
      await ensureContent(tab.id);
      const clicked = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        func: () => {
          const visible = (el) => {
            if (!el) return false;
            const s = window.getComputedStyle(el);
            if (s.display === "none" || s.visibility === "hidden") return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          };
          const textOf = (el) =>
            (el.innerText || el.textContent || "").trim().replace(/\s+/g, " ");
          const companySite = (t) =>
            /company\s*site|company\s*website|employer\s*site|external\s*site/i.test(
              t || "",
            );
          const body = (document.body?.innerText || "").slice(0, 2500);
          if (/just a moment|access denied|verify you are human|security verification/i.test(document.title + " " + body)) {
            return { ok: false, error: "platform_verification_required" };
          }
          const buttons = [...document.querySelectorAll("button, [role='button'], a")]
            .filter(visible)
            .map(textOf);
          if (
            buttons.some((t) => /^applied$/i.test(t)) ||
            /\byou applied\b|\bapplication submitted\b/i.test(body)
          ) {
            return { ok: false, error: "already_applied", buttons: buttons.slice(0, 12) };
          }
          const selectors = [
            "#indeedApplyButton",
            "button[id*='indeed-apply' i]",
            "button[id*='indeedApply' i]",
            "[data-indeed-apply-button]",
            "button.jobsearch-IndeedApplyButton-newDesign",
            "[data-tn-element='job-apply-button']",
          ];
          for (const sel of selectors) {
            try {
              const el = document.querySelector(sel);
              if (el && visible(el) && !el.disabled && !companySite(textOf(el))) {
                el.click();
                return { ok: true, text: textOf(el) || sel };
              }
            } catch (_) {}
          }
          const nodes = [...document.querySelectorAll("button, [role='button'], a")].filter(
            visible,
          );
          const ranked = [];
          for (const el of nodes) {
            if (el.disabled) continue;
            const t = `${textOf(el)} ${el.getAttribute("aria-label") || ""}`;
            if (!/apply/i.test(t)) continue;
            if (companySite(t)) continue;
            let score = 0;
            if (/apply with indeed|indeed apply|easily apply/i.test(t)) score += 100;
            else if (/^apply now$/i.test(textOf(el))) score += 70;
            else if (/^apply$/i.test(textOf(el))) score += 55;
            else if (/indeed/i.test(t)) score += 40;
            if (score) ranked.push({ el, t: textOf(el), score });
          }
          ranked.sort((a, b) => b.score - a.score);
          if (ranked[0] && ranked[0].score >= 55) {
            ranked[0].el.click();
            return { ok: true, text: ranked[0].t, score: ranked[0].score };
          }
          const companyOnly = nodes.some((el) => companySite(textOf(el)));
          return {
            ok: false,
            error: companyOnly ? "company_site_apply_only" : "apply_button_not_found",
            buttons: ranked.slice(0, 6).map((x) => x.t),
          };
        },
      });
      openResult = clicked?.[0]?.result || null;
      if (openResult?.error === "platform_verification_required") {
        await apiFetch("/api/agent/commands/ack", "POST", {
          id: cmd.id, result: { status: "needs_review", reason: openResult.error }, error: null,
        });
        return;
      }
      if (openResult?.error === "already_applied") {
        await apiFetch("/api/agent/commands/ack", "POST", {
          id: cmd.id,
          result: { status: "applied", reason: "already_applied", open: openResult },
          error: null,
        });
        return;
      }
      if (openResult?.error === "company_site_apply_only") {
        await apiFetch("/api/agent/commands/ack", "POST", {
          id: cmd.id,
          result: {
            status: "needs_review",
            reason: "apply_on_company_site_only",
            open: openResult,
          },
          error: null,
        });
        return;
      }
      if (openResult?.ok) {
        smart = await waitForSmartApplyTab(16000, beforeIds, indeedOrigin);
      }
    } catch (_) {
      /* ignore — content script path below still tries */
    }
    if (smart) { tab = smart; await chrome.storage.session.set({ workerTabId: tab.id }); }
  }

  try {
    await chrome.tabs.update(tab.id, { active: true });
  } catch (_) {
    /* ignore */
  }

  const ready = await ensureContent(tab.id);
  if (!ready) {
    await apiFetch("/api/agent/commands/ack", "POST", {
      id: cmd.id,
      result: {},
      error: "content script inject failed — refresh the Indeed/LinkedIn tab",
    });
    return;
  }

  const APPLY_TIMEOUT_MS = {
    indeed_apply_run: 600000,
    external_apply_run: 600000,
    easy_apply_run: 600000,
    board_apply_run: 600000,
    board_discover: 120000,
    li_jobs_discover: 90000,
    li_posts_discover: 90000,
    google_serp_discover: 90000,
  };
  const timeoutMs = APPLY_TIMEOUT_MS[cmd.action] || 60000;

  try {
    let response = await Promise.race([
      chrome.tabs.sendMessage(tab.id, {
        type: "run_command",
        command: cmd,
      }),
      new Promise((_, reject) =>
        setTimeout(
          () => reject(new Error(`command_timeout_${timeoutMs}ms`)),
          timeoutMs,
        ),
      ),
    ]);

    // Old content scripts reject li_jobs_discover — scrape via injected script.
    const unsupported = /unsupported action/i.test(String(response?.error || ""));
    const indeedSerpJunk =
      cmd.action === "google_serp_discover" &&
      (cmd.payload?.mode === "indeed" || cmd.payload?.board === "indeed") &&
      (response?.result?.sample || []).some((t) =>
        /^(images|videos|forums|short videos|ai mode|google account|any time|past )/i.test(
          String(t || ""),
        ),
      );
    const emptyDiscover =
      (cmd.action === "li_jobs_discover" ||
        cmd.action === "li_posts_discover" ||
        cmd.action === "google_serp_discover") &&
      (unsupported ||
        indeedSerpJunk ||
        response?.result?.status === "empty" ||
        Number(response?.result?.scraped || 0) === 0);
    if (emptyDiscover) {
      const fallback = await linkedInDiscoverFallback(tab.id, cmd);
      if (fallback) response = { result: fallback };
    }
    const emptyBoard =
      cmd.action === "board_discover" &&
      (unsupported ||
        response?.result?.status === "empty" ||
        response?.result?.reason === "platform_verification_required" ||
        Number(response?.result?.scraped || 0) === 0);
    if (emptyBoard) {
      const fallback = await boardDiscoverFallback(tab.id, cmd);
      if (fallback && Number(fallback.scraped || 0) > 0) response = { result: fallback };
    }

    // Indeed Apply opens SmartApply in another tab — follow it and finish there.
    const reason = response?.result?.reason || "";
    if (
      cmd.action === "indeed_apply_run" &&
      (reason === "smartapply_opened_in_other_tab" ||
        reason === "smartapply_tab_not_opened" ||
        response?.result?.status === "pending_smartapply_tab")
    ) {
      // Content script already clicked Apply — wait for a NEW SmartApply tab only.
      const smart = await waitForSmartApplyTab(20000, indeedExisting, indeedOrigin);
      if (smart?.id) {
        tab = smart;
        await chrome.storage.session.set({ workerTabId: tab.id });
        await chrome.tabs.update(tab.id, { active: true });
        await ensureContent(tab.id);
        response = await Promise.race([
          chrome.tabs.sendMessage(tab.id, {
            type: "run_command",
            command: cmd,
          }),
          new Promise((_, reject) =>
            setTimeout(
              () => reject(new Error(`command_timeout_${timeoutMs}ms`)),
              timeoutMs,
            ),
          ),
        ]);
      } else {
        response = {
          result: {
            status: "needs_review",
            reason: "smartapply_tab_not_opened",
            hint: "Apply click did not open SmartApply — company-site only or blocked CTA.",
          },
        };
      }
    }

    await apiFetch("/api/agent/commands/ack", "POST", {
      id: cmd.id,
      result: response?.result || {},
      error: response?.error || null,
    });
  } catch (err) {
    const msg = String(err || "");
    // Channel closed / timeout: clear inflight so the drain can continue.
    await apiFetch("/api/agent/commands/ack", "POST", {
      id: cmd.id,
      result: {
        status: "needs_review",
        reason: /timeout/i.test(msg) ? "command_timeout" : "message_channel_closed",
      },
      error: msg.slice(0, 400),
    });
  }
}

async function boardDiscoverFallback(tabId, cmd) {
  const payload = cmd.payload || {};
  const board = String(payload.board || payload.mode || "").toLowerCase();
  const maxCards = Math.max(5, Math.min(25, Number(payload.max_cards) || 20));
  if (!["indeed", "bayt", "naukrigulf"].includes(board)) return null;
  try {
    await new Promise((r) => setTimeout(r, 1500));
    const injected = await chrome.scripting.executeScript({
      target: { tabId },
      func: (boardName, limit, country) => {
        const cards = [];
        const seen = new Set();
        const titleOk = (t) => t && t.length >= 6 && t.length <= 180;
        if (boardName === "indeed") {
          const nodes = Array.from(
            document.querySelectorAll("[data-jk], a[href*='jk='], a[href*='viewjob']"),
          );
          for (const node of nodes) {
            const jk =
              node.getAttribute?.("data-jk") ||
              node.querySelector?.("[data-jk]")?.getAttribute("data-jk") ||
              ((node.href || "").match(/[?&](?:jk|vjk)=([a-f0-9]+)/i) || [])[1] ||
              "";
            if (!jk || seen.has(jk)) continue;
            const titleEl =
              node.querySelector?.("a.jcs-JobTitle, h2 a, a[data-jk], h2, .jobTitle") || node;
            const title = String(titleEl.innerText || titleEl.getAttribute?.("aria-label") || "")
              .replace(/\s+/g, " ")
              .trim();
            if (!titleOk(title)) continue;
            seen.add(jk);
            const locEl = node.closest?.("[data-jk], .job_seen_beacon, li, article")?.querySelector?.(
              '[data-testid="text-location"], .companyLocation, [class*="location" i]',
            );
            cards.push({
              job_id: jk,
              url: `${location.origin}/viewjob?jk=${jk}`,
              title: title.slice(0, 160),
              company: "Indeed",
              location: ((locEl && locEl.innerText) || country || "").replace(/\s+/g, " ").trim().slice(0, 120),
              description: "",
              has_easy_apply: true,
              source: "indeed",
              apply_channel: "indeed",
              country: country || "",
            });
            if (cards.length >= limit) break;
          }
        }
        return cards;
      },
      args: [board, maxCards, payload.country || payload.location || ""],
    });
    const cards = injected?.[0]?.result || [];
    if (!cards.length) {
      return { status: "empty", scraped: 0, board, via: "background_fallback" };
    }
    const ingest = await apiFetch("/api/jobs/ingest-cards", "POST", {
      cards,
      country: payload.country || payload.location || "",
    });
    const body = ingest?.data || {};
    return {
      status: ingest?.ok || body.ok ? "ok" : "ingest_failed",
      scraped: cards.length,
      ingest: body,
      board,
      via: "background_fallback",
      sample: cards.slice(0, 6).map((c) => c.title),
      url: payload.url || "",
    };
  } catch (err) {
    console.warn("[Apply Control] board fallback", err);
    return null;
  }
}

async function linkedInDiscoverFallback(tabId, cmd) {
  const action = cmd.action;
  const payload = cmd.payload || {};
  const maxCards = Math.max(5, Math.min(25, Number(payload.max_cards) || 20));
  try {
    if (action === "li_jobs_discover") {
      await chrome.scripting.executeScript({
        target: { tabId },
        func: () => {
          try {
            window.scrollBy(0, Math.floor(window.innerHeight * 0.9));
          } catch (_) {}
        },
      });
      await new Promise((r) => setTimeout(r, 900));
      const injected = await chrome.scripting.executeScript({
        target: { tabId },
        func: (limit, country, locationText, titleHint) => {
          const cards = [];
          const seen = new Set();
          const nodes = Array.from(
            document.querySelectorAll(
              "li.jobs-search-results__list-item, div.job-card-container, li.scaffold-layout__list-item, div[data-job-id], a[href*='/jobs/view/']",
            ),
          );
          for (const node of nodes) {
            const link = node.matches?.("a[href*='/jobs/view/']")
              ? node
              : node.querySelector?.("a[href*='/jobs/view/']");
            if (!link?.href) continue;
            let url = "";
            let jobId = "";
            try {
              const u = new URL(link.href, location.href);
              url = u.href.split("?")[0];
              const m =
                url.match(/\/jobs\/view\/(?:[\w-]+-)?(\d{6,})/i) ||
                url.match(/[?&]currentJobId=(\d{6,})/i);
              jobId = (m && m[1]) || "";
            } catch (_) {
              url = link.href;
            }
            if (!url || seen.has(url)) continue;
            seen.add(url);
            const titleEl =
              node.querySelector?.(
                ".job-card-list__title, .artdeco-entity-lockup__title, a.job-card-container__link",
              ) || link;
            const companyEl = node.querySelector?.(
              ".job-card-container__primary-description, .artdeco-entity-lockup__subtitle, .job-card-container__company-name",
            );
            const title = ((titleEl && titleEl.innerText) || link.innerText || "")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 160);
            if (!title || title.length < 4) continue;
            const company = ((companyEl && companyEl.innerText) || "LinkedIn")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 120);
            const body = (node.innerText || "").slice(0, 800);
            cards.push({
              job_id: jobId,
              url,
              title,
              company,
              location: locationText || country || "",
              description: body,
              has_easy_apply: /easy apply/i.test(body),
              source: "linkedin",
              apply_channel: "linkedin_easy",
              country: country || "",
            });
            if (cards.length >= limit) break;
          }
          if (!cards.length && titleHint) {
            /* keep empty */
          }
          return cards;
        },
        args: [
          maxCards,
          payload.country || "",
          payload.location || "",
          payload.title || "",
        ],
      });
      const cards = injected?.[0]?.result || [];
      const ingest = await apiFetch("/api/jobs/ingest-cards", "POST", {
        cards,
        country: payload.country || payload.location || "",
      });
      const body = ingest?.data || {};
      return {
        status: cards.length ? (ingest?.ok || body.ok ? "ok" : "ingest_failed") : "empty",
        scraped: cards.length,
        ingest: body,
        via: "background_fallback",
        sample: cards.slice(0, 6).map((c) => c.title),
        url: payload.url || "",
      };
    }

    if (action === "google_serp_discover") {
      const injected = await chrome.scripting.executeScript({
        target: { tabId },
        func: (mode, country, locationText, titleHint, limit) => {
          const cleanTitle = (raw) =>
            String(raw || "")
              .replace(/\s*[|–-]\s*LinkedIn.*$/i, "")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 160);
          const anchors = Array.from(
            document.querySelectorAll(
              "#search a[href], #rso a[href], a[href*='linkedin.com'], a[href*='indeed.'], li.b_algo h2 a[href]",
            ),
          );
          const links = [];
          const seen = new Set();
          for (const a of anchors) {
            let href = a.href || "";
            try {
              href = new URL(href, location.href).href;
            } catch (_) {
              continue;
            }
            if (href.includes("google.com/url")) {
              try {
                const u = new URL(href);
                href = u.searchParams.get("q") || u.searchParams.get("url") || href;
              } catch (_) {}
            }
                    let host = "";
            try { host = new URL(href).hostname.toLowerCase(); } catch (_) { continue; }
            const wantIndeed = mode === "indeed" || mode === "indeed_google";
            if (wantIndeed) {
              if (!(host === "indeed.com" || host.endsWith(".indeed.com"))) continue;
            } else if (!(host === "linkedin.com" || host.endsWith(".linkedin.com"))) {
              continue;
            }
            let key = href.split("#")[0];
            try {
              const u = new URL(href);
              const jk = u.searchParams.get("jk") || u.searchParams.get("vjk");
              if (wantIndeed && jk) key = `${u.origin}/viewjob?jk=${jk}`;
              else if (!wantIndeed) key = href.split("?")[0];
            } catch (_) {}
            if (seen.has(key)) continue;
            seen.add(key);
            links.push({
              href: key,
              title: cleanTitle(a.innerText || a.getAttribute("aria-label") || ""),
              snippet: ((a.closest("div.g, div.MjjYud, li.b_algo") || a.parentElement)?.innerText || "")
                .replace(/\s+/g, " ")
                .trim()
                .slice(0, 500),
            });
            if (links.length >= 40) break;
          }
          const cards = [];
          const seenCard = new Set();
          for (const item of links) {
            const href = item.href || "";
            if (seenCard.has(href)) continue;
            if (mode === "indeed" || mode === "indeed_google") {
              const jk = ((href.match(/(?:[?&]|%3F|%26)(?:jk|vjk)(?:=|%3D)([a-f0-9]{8,})/i) || [])[1]) || "";
              if (!jk) continue;
              seenCard.add(href);
              cards.push({
                job_id: jk,
                url: href,
                title: (item.title || titleHint || "Indeed job").slice(0, 160),
                company: "Indeed",
                location: locationText || country || "",
                description: item.snippet || "",
                has_easy_apply: true,
                source: "indeed",
                apply_channel: "indeed",
                country: country || "",
              });
              if (cards.length >= limit) break;
              continue;
            }
            if (mode === "li_google" || !mode) {
              const m =
                href.match(/linkedin\.com\/jobs\/view\/(?:[^/?#]*-)?(\d{6,})/i) ||
                href.match(/[?&]currentJobId=(\d{6,})/i);
              if (!m) {
                if (!/linkedin\.com\/jobs\//i.test(href) || (item.title || "").length < 6) continue;
                seenCard.add(href);
                cards.push({
                  job_id: "",
                  url: href,
                  title: (item.title || titleHint || "LinkedIn job").slice(0, 160),
                  company: "LinkedIn",
                  location: locationText || country || "",
                  description: item.snippet || "",
                  has_easy_apply: true,
                  source: "li_google",
                  apply_channel: "linkedin_easy",
                  country: country || "",
                });
                continue;
              }
              seenCard.add(href);
              cards.push({
                job_id: m[1],
                url: `https://www.linkedin.com/jobs/view/${m[1]}`,
                title: (item.title || titleHint || "LinkedIn job").slice(0, 160),
                company: "LinkedIn",
                location: locationText || country || "",
                description: item.snippet || "",
                has_easy_apply: true,
                source: "li_google",
                apply_channel: "linkedin_easy",
                country: country || "",
              });
            }
            if (cards.length >= limit) break;
          }
          return { links: links.length, cards };
        },
        args: [
          payload.mode || payload.board || "li_google",
          payload.country || "",
          payload.location || "",
          payload.title || "",
          maxCards,
        ],
      });
      const pack = injected?.[0]?.result || { links: 0, cards: [] };
      const cards = pack.cards || [];
      const ingest = await apiFetch("/api/jobs/ingest-cards", "POST", {
        cards,
        country: payload.country || payload.location || "",
      });
      const body = ingest?.data || {};
      return {
        status: cards.length ? (ingest?.ok || body.ok ? "ok" : "ingest_failed") : "empty",
        scraped: cards.length,
        links: pack.links || 0,
        ingest: body,
        via: "background_fallback",
        sample: cards.slice(0, 6).map((c) => c.title),
        url: payload.url || "",
      };
    }

    if (action === "li_posts_discover") {
      await chrome.scripting.executeScript({
        target: { tabId },
        func: () => {
          try {
            window.scrollBy(0, Math.floor(window.innerHeight * 0.85));
          } catch (_) {}
        },
      });
      await new Promise((r) => setTimeout(r, 1000));
      const injected = await chrome.scripting.executeScript({
        target: { tabId },
        func: (limit, country, locationText, titleHint) => {
          const HIRING =
            /\b(hiring|looking for|open role|job opening|vacancy|send (?:your )?(?:cv|resume)|apply now|engineer|developer|software)\b/i;
          const cards = [];
          const seen = new Set();
          const roots = Array.from(
            document.querySelectorAll(
              "div.feed-shared-update-v2, div.reusable-search__result-container, li.artdeco-list__item, article, div[data-urn*='activity']",
            ),
          );
          for (const root of roots) {
            const text = (root.innerText || "").replace(/\s+/g, " ").trim();
            if (!text || text.length < 40 || !HIRING.test(text)) continue;
            let url = "";
            const link =
              root.querySelector("a[href*='/posts/'], a[href*='/feed/update/'], a[href*='activity']") ||
              root.querySelector("a.app-aware-link[href*='linkedin.com']");
            if (link?.href) {
              try {
                url = new URL(link.href, location.href).href.split("?")[0];
              } catch (_) {
                url = link.href;
              }
            }
            if (!url || seen.has(url)) continue;
            seen.add(url);
            const actor = root.querySelector(
              ".update-components-actor__name, .feed-shared-actor__name, span.entity-result__title-text",
            );
            const company = ((actor && actor.innerText) || "Recruiter post")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 120);
            let title = text.slice(0, 140);
            const m = text.match(
              /(?:hiring|looking for|open role for)\s+([A-Za-z0-9+#./\-\s]{4,80}?)(?:\.|,|!|\sat\s|\sin\s|$)/i,
            );
            if (m) title = m[1].trim();
            if (title.length < 6) title = titleHint ? `${titleHint} (recruiter post)` : "Hiring post";
            cards.push({
              job_id: "",
              url,
              title: title.slice(0, 160),
              company,
              location: locationText || country || "",
              description: text.slice(0, 1200),
              has_easy_apply: false,
              source: "li_posts",
              apply_channel: "linkedin_post",
              external_apply_url: url,
              country: country || "",
            });
            if (cards.length >= limit) break;
          }
          return cards;
        },
        args: [
          maxCards,
          payload.country || "",
          payload.location || "",
          payload.title || "",
        ],
      });
      const cards = injected?.[0]?.result || [];
      const ingest = await apiFetch("/api/jobs/ingest-cards", "POST", {
        cards,
        country: payload.country || payload.location || "",
      });
      const body = ingest?.data || {};
      return {
        status: cards.length ? (ingest?.ok || body.ok ? "ok" : "ingest_failed") : "empty",
        scraped: cards.length,
        ingest: body,
        via: "background_fallback",
        sample: cards.slice(0, 6).map((c) => c.title),
        url: payload.url || "",
      };
    }
  } catch (err) {
    return {
      status: "error",
      reason: "fallback_failed",
      error: String(err).slice(0, 200),
    };
  }
  return null;
}

function indeedJob(raw) {
  try {
    const url = new URL(raw);
    const key = url.searchParams.get("jk");
    if (url.protocol === "https:" && /(^|\.)indeed\.com$/i.test(url.hostname) && url.pathname === "/viewjob" && key) {
      return `${url.origin}:${key}`;
    }
  } catch (_) { /* Ignore empty or unrelated tab URLs. */ }
  return null;
}

function sameIndeedJob(actual, expected) {
  const job = indeedJob(expected);
  return job !== null && job === indeedJob(actual);
}

function sameLinkedInJob(actual, expected) {
  function jobNumber(raw) {
    try {
      const url = new URL(raw);
      if (!/(^|\.)linkedin\.com$/i.test(url.hostname)) return null;
      return url.pathname.match(/^\/jobs\/view\/(?:[^/]*-)?(\d+)\/?$/)?.[1] || null;
    } catch (_) {
      return null;
    }
  }
  const expectedId = jobNumber(expected);
  return Boolean(expectedId && jobNumber(actual) === expectedId);
}

async function pollCommands() {
  if (pollBusy) return;
  pollBusy = true;
  try {
    const res = await apiFetch("/api/agent/commands/next?version=0.6.2", "GET");
    if (!res.ok) return;
    if (res.data?.kill_switch) return;
    const cmd = res.data?.command;
    if (cmd) {
      const lease = await chrome.storage.session.get("activeCommand");
      if (lease.activeCommand === cmd.id) return;
      await chrome.storage.session.set({ activeCommand: cmd.id });
      try { await dispatchCommand(cmd); }
      catch (err) {
        await apiFetch("/api/agent/commands/ack", "POST", {
          id: cmd.id, result: { status: "needs_review" }, error: String(err),
        });
      }
      await chrome.storage.session.remove("activeCommand");
    }
  } catch (err) {
    console.warn("[Apply Control] poll", err);
  } finally {
    pollBusy = false;
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  // Any content-script traffic wakes the SW — also nudge the command poll.
  if (msg?.type === "api" || msg?.type === "poll_now" || msg?.type === "heartbeat_ping") {
    pollCommands().catch(() => {});
  }

  if (msg?.type === "linkedin_resume_picker" && Number.isInteger(msg.job_id)) {
    fillLinkedInResumePicker(sender, msg.job_id)
      .then(sendResponse)
      .catch(error => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (msg?.type === "cv_file" && Number.isInteger(msg.job_id)) {
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/api/jobs/${msg.job_id}/cv`, { signal: AbortSignal.timeout(30000) });
        if (!res.ok) throw new Error(`cv_http_${res.status}`);
        const bytes = new Uint8Array(await res.arrayBuffer());
        let binary = "";
        for (const byte of bytes) binary += String.fromCharCode(byte);
        sendResponse({ ok: true, base64: btoa(binary), filename: `resume-${msg.job_id}.pdf` });
      } catch (err) { sendResponse({ ok: false, error: String(err) }); }
    })();
    return true;
  }

  if (msg?.type === "api") {
    (async () => {
      try {
        const method = msg.method || "POST";
        const out = await apiFetch(msg.path, method, msg.body);
        sendResponse(out);
      } catch (err) {
        sendResponse({ ok: false, error: String(err) });
      }
    })();
    return true;
  }

  if (msg?.type === "poll_now") {
    sendResponse({ ok: true });
    return false;
  }

  if (msg?.type === "navigate" && msg.url) {
    (async () => {
      try {
        const tabId = sender.tab?.id;
        if (tabId != null) await chrome.tabs.update(tabId, { url: msg.url });
        else {
          const tabs = await agentTabs();
          if (tabs[0]?.id) await chrome.tabs.update(tabs[0].id, { url: msg.url });
        }
        sendResponse({ ok: true });
      } catch (err) {
        sendResponse({ ok: false, error: String(err) });
      }
    })();
    return true;
  }

  if (msg?.type === "ping") {
    sendResponse({ ok: true });
    return false;
  }

  if (msg?.type === "reload_agent_tabs") {
    reloadAgentTabs()
      .then(() => sendResponse({ ok: true }))
      .catch((err) => sendResponse({ ok: false, error: String(err) }));
    return true;
  }
});

async function fillLinkedInResumePicker(sender, jobId) {
  const { workerTabId, workerJobId, activeCommand } = await chrome.storage.session.get([
    "workerTabId", "workerJobId", "activeCommand",
  ]);
  if (sender.tab?.id !== workerTabId || workerJobId !== jobId || !activeCommand ||
      !sameLinkedInJob(sender.url, sender.tab?.url)) {
    return { ok: false, error: "resume_picker_not_owned_by_job" };
  }
  const target = { tabId: workerTabId };
  const response = await fetch(`${API_BASE}/api/jobs/${jobId}/cv`, { signal: AbortSignal.timeout(30000) });
  if (!response.ok) return { ok: false, error: `cv_http_${response.status}` };
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.length > 5_000_000) return { ok: false, error: "resume_exceeds_size_limit" };
  const filename = `resume-${jobId}.pdf`;
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  const [injection] = await chrome.scripting.executeScript({
    target,
    world: "MAIN",
    args: [sender.url, filename, btoa(binary)],
    func: function assignCreatedFileInput(expectedUrl, filename, encodedPdf) {
      function linkedInJobNumber(url) {
        if (!/(^|\.)linkedin\.com$/i.test(url.hostname)) return null;
        return url.pathname.match(/^\/jobs\/view\/(?:[^/]*-)?(\d+)\/?$/)?.[1] || null;
      }
      const expectedJob = linkedInJobNumber(new URL(expectedUrl));
      if (!expectedJob || linkedInJobNumber(location) !== expectedJob) {
        return { ok: false, error: "assigned_page_changed" };
      }
      const dialog = [...document.querySelectorAll("dialog[open]")].find(node => {
        const labelId = node.getAttribute("aria-labelledby");
        const label = labelId && node.querySelector(`#${CSS.escape(labelId)}`);
        const headings = [...node.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")];
        if (label) headings.unshift(label);
        return headings.some(heading => /^apply to\b/i.test(heading.textContent.trim()));
      });
      const upload = [...(dialog?.querySelectorAll("button,[role=button],label") || [])].find(node =>
        /^upload (?:a |your )?(?:new )?(?:resume|cv)$/i.test(node.textContent.trim()));
      if (!upload) return { ok: false, error: "resume_upload_button_missing" };
      const file = new File([Uint8Array.from(atob(encodedPdf), c => c.charCodeAt(0))], filename,
        { type: "application/pdf" });
      const proto = HTMLInputElement.prototype;
      const originalClick = proto.click;
      const originalPicker = proto.showPicker;
      let assigned = false;
      function assign(input) {
        if (input.type !== "file" || assigned) return false;
        const files = new DataTransfer();
        files.items.add(file);
        input.files = files.files;
        assigned = true;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      }
      function capture(event) {
        if (event.target instanceof HTMLInputElement && assign(event.target)) {
          event.preventDefault();
          event.stopImmediatePropagation();
        }
      }
      try {
        proto.click = function () { if (!assign(this)) return originalClick.call(this); };
        if (originalPicker) {
          proto.showPicker = function () { if (!assign(this)) return originalPicker.call(this); };
        }
        document.addEventListener("click", capture, true);
        upload.click();
        const input = dialog.querySelector('input[type="file"]');
        if (input && !assigned) assign(input);
      } finally {
        document.removeEventListener("click", capture, true);
        proto.click = originalClick;
        if (originalPicker) proto.showPicker = originalPicker;
      }
      return { ok: assigned, filename, error: assigned ? null : "linkedin_picker_unavailable" };
    },
  });
  return injection?.result || { ok: false, error: "linkedin_picker_injection_failed" };
}

async function reloadAgentTabs() {
  const tabs = await agentTabs();
  for (const t of tabs) {
    try {
      await chrome.tabs.reload(t.id);
    } catch (_) {
      try {
        await ensureContent(t.id);
      } catch (__) {
        /* ignore */
      }
    }
  }
}

chrome.runtime.onInstalled.addListener(() => {
  // Orphaned content scripts from a prior load cannot be clearedInterval'd —
  // they live in a dead isolated world. Reloading the tab destroys them.
  reloadAgentTabs();
});

// Background owns the command queue so a stale content script cannot block work.
// MV3 service workers sleep and kill setInterval — also use alarms + message wakeups.
setInterval(pollCommands, 2000);
try {
  chrome.alarms.create("apply_poll", { periodInMinutes: 1 });
} catch (_) {
  /* ignore */
}
if (chrome.alarms && chrome.alarms.onAlarm) {
  chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === "apply_poll") pollCommands();
  });
}
pollCommands();
