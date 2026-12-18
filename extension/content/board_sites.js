/** Bayt + Naukrigulf + Indeed: discover / profile review / apply via logged-in DOM. */
(function (global) {
  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function boardFromHost() {
    const h = location.hostname.toLowerCase();
    if (h.includes("indeed.com")) return "indeed";
    if (h.includes("bayt.com")) return "bayt";
    if (h.includes("naukrigulf.com")) return "naukrigulf";
    return "";
  }

  function looksLikeAuthWall() {
    const t = (document.body?.innerText || "").slice(0, 5000).toLowerCase();
    return (
      /sign in|log in|create account|register|verify you are human|captcha/i.test(t) &&
      !!document.querySelector('input[type="password"]')
    );
  }

  function looksLikeChallenge() {
    const title = (document.title || "").toLowerCase();
    const t = `${title} ${(document.body?.innerText || "").slice(0, 2500)}`.toLowerCase();
    if (
      /security check|just a moment|verify you are human|attention required|access denied|cf-challenge|performing security/i.test(
        t
      )
    ) {
      return true;
    }
    return !!document.querySelector(
      "#challenge-form, #cf-challenge-running, .cf-browser-verification, iframe[src*='challenges.cloudflare']"
    );
  }

  const JUNK_TITLE =
    /^(apply|save|easy apply|sign in|upload|filters?|date posted|skills|designation|modify searche?|close|relevance|date|language|fresher|category|location|nationality|recent search|sort by|next|previous|home|jobs|search|login|register|acknowledge|find jobs|review changes|all locations|dubai|abu dhabi|riyadh|qatar|bahrain|uae|ksa)$/i;

  function companyNear(el) {
    const root =
      el.closest(
        "[data-jk], .job_seen_beacon, .resultContent, .card, li, article, .srp-tuple, .jobCard, [class*='job'], tr"
      ) || el.parentElement;
    if (!root) return "";
    const companyEl = root.querySelector(
      '[data-testid="company-name"], .companyName, .company, span.companyName, a[href*="/company/"], a[href*="-careers-cid-"], [class*="company"]'
    );
    if (companyEl && (companyEl.innerText || "").trim()) {
      return (companyEl.innerText || "").trim().slice(0, 120);
    }
    const text = (root.innerText || "")
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
    const candidate = text.find(
      (line, i) => i > 0 && line.length > 2 && line.length < 80 && !JUNK_TITLE.test(line)
    );
    return candidate ? candidate.slice(0, 120) : "";
  }

  function normalizeIndeedUrl(href) {
    try {
      const u = new URL(href, location.href);
      const jk =
        u.searchParams.get("jk") ||
        u.searchParams.get("vjk") ||
        (u.pathname.match(/\/viewjob/) ? u.searchParams.get("jk") : null);
      if (jk) return `${u.origin}/viewjob?jk=${jk}`;
      return u.href;
    } catch (_) {
      return href;
    }
  }

  function isJobHref(board, href) {
    let path = "";
    try {
      path = new URL(href, location.href).pathname || "";
    } catch (_) {
      return false;
    }
    const h = String(href || "");
    if (!/^https?:/i.test(h)) return false;

    if (board === "indeed") {
      return (
        /indeed\.[a-z.]+\/(viewjob|rc\/clk|pagead\/clk|jobs\/view)/i.test(h) ||
        /[?&](jk|vjk)=/i.test(h)
      );
    }
    if (board === "bayt") {
      // Detail pages: /en/uae/jobs/software-engineer-5488783/
      // Reject search indexes: .../software-engineer-jobs/
      return /\/jobs\/[^/?#]*-\d{5,}\/?$/i.test(path);
    }
    if (board === "naukrigulf") {
      // Canonical detail links end with -jid-<digits>
      return /-jid-\d+/i.test(path) || /\/job-listings-[^/?#]+/i.test(path);
    }
    return false;
  }

  function pushCard(cards, seen, board, href, title, company, location) {
    let url = href;
    if (board === "indeed") url = normalizeIndeedUrl(href);
    const key = board === "indeed" ? url.replace(/https?:\/\/[^/]+/, "") : url.split("?")[0];
    if (seen.has(key)) return;
    const cleanTitle = String(title || "").replace(/\s+/g, " ").trim();
    if (!cleanTitle || cleanTitle.length < 6 || cleanTitle.length > 180) return;
    if (JUNK_TITLE.test(cleanTitle)) return;
    // Bayt/Naukri filter chips often leak as short geo words
    if (/^(dubai|abu dhabi|sharjah|riyadh|jeddah|doha|manama)$/i.test(cleanTitle)) return;
    seen.add(key);
    let jobId = "";
    if (board === "bayt") {
      const m = url.match(/-(\d{5,})\/?(?:[?#]|$)/);
      jobId = m ? m[1] : "";
    } else if (board === "naukrigulf") {
      const m = url.match(/-jid-(\d+)/i);
      jobId = m ? m[1] : "";
    }
    cards.push({
      job_id: jobId,
      url,
      title: cleanTitle,
      company: (company || board).slice(0, 120),
      location: location || "",
      description: "",
      has_easy_apply: board === "indeed" || board === "bayt" || board === "naukrigulf",
      source: board,
      apply_channel: board,
    });
  }

  function locationNear(el) {
    const root =
      el.closest(
        "[data-jk], .job_seen_beacon, .resultContent, .card, li, article, [class*='job'], tr",
      ) || el.parentElement;
    if (!root) return "";
    const locEl = root.querySelector(
      '[data-testid="text-location"], .companyLocation, .location, [class*="location" i]',
    );
    if (locEl && (locEl.innerText || "").trim()) {
      return (locEl.innerText || "").replace(/\s+/g, " ").trim().slice(0, 120);
    }
    return "";
  }

  function scrapeIndeedCards() {
    const cards = [];
    const seen = new Set();

    const nodes = Array.from(
      document.querySelectorAll(
        "[data-jk], .job_seen_beacon, .resultContent, li.css-5lfssg, div.job_seen_beacon, .cardOutline",
      ),
    );
    for (const node of nodes) {
      const jk = node.getAttribute("data-jk") || node.querySelector("[data-jk]")?.getAttribute("data-jk");
      const titleEl =
        node.querySelector("a.jcs-JobTitle, h2.jobTitle a, a[data-jk], h2 a, a.jobTitle") ||
        node.querySelector("a[href*='jk='], a[href*='viewjob']");
      let href = titleEl?.href || "";
      if (!href && jk) href = `${location.origin}/viewjob?jk=${jk}`;
      const title =
        (titleEl?.innerText ||
          titleEl?.getAttribute("aria-label") ||
          node.querySelector("h2, .jobTitle")?.innerText ||
          "") + "";
      if (!href && !jk) continue;
      pushCard(
        cards,
        seen,
        "indeed",
        href || `${location.origin}/viewjob?jk=${jk}`,
        title,
        companyNear(node),
        locationNear(node),
      );
      if (cards.length >= 60) break;
    }

    if (cards.length < 5) {
      for (const a of document.querySelectorAll("a[href]")) {
        const href = a.href || "";
        if (!isJobHref("indeed", href)) continue;
        pushCard(
          cards,
          seen,
          "indeed",
          href,
          a.innerText || a.getAttribute("aria-label"),
          companyNear(a),
          locationNear(a),
        );
        if (cards.length >= 60) break;
      }
    }
    return cards;
  }


  function scrapeBaytCards() {
    const cards = [];
    const seen = new Set();
    // Prefer job-card anchors that already look like detail URLs.
    const anchors = Array.from(document.querySelectorAll("a[href*='/jobs/']"));
    for (const a of anchors) {
      let href = a.href || "";
      try {
        href = new URL(href, location.href).href;
      } catch (_) {
        continue;
      }
      if (!isJobHref("bayt", href)) continue;
      const root =
        a.closest("li, article, .card, tr, [class*='job'], [data-job-id]") || a.parentElement;
      const heading = root?.querySelector("h2, h3, .t-large, .job-title, [class*='title']");
      const title = ((heading && heading.innerText) || a.innerText || a.getAttribute("aria-label") || "")
        .replace(/\s+/g, " ")
        .trim();
      pushCard(cards, seen, "bayt", href, title, companyNear(a), "");
      if (cards.length >= 60) break;
    }
    return cards;
  }

  function scrapeNaukrigulfCards() {
    const cards = [];
    const seen = new Set();
    const anchors = Array.from(
      document.querySelectorAll("a[href*='-jid-'], a[href*='job-listings-'], a[href*='jid-']")
    );
    for (const a of anchors) {
      let href = a.href || "";
      try {
        href = new URL(href, location.href).href;
      } catch (_) {
        continue;
      }
      if (!isJobHref("naukrigulf", href)) continue;
      const root =
        a.closest("li, article, .card, tr, [class*='job'], [id*='job']") || a.parentElement;
      const heading = root?.querySelector("h2, h3, .desig, .job-title, [class*='title']");
      let title = ((heading && heading.innerText) || a.innerText || a.getAttribute("title") || "")
        .replace(/\s+/g, " ")
        .trim();
      // Naukrigulf anchors are often long SEO blobs — take first clause.
      if (title.length > 90) {
        title = title.split(/\s+[|–-]\s+/)[0].slice(0, 90).trim();
      }
      pushCard(cards, seen, "naukrigulf", href, title, companyNear(a), "");
      if (cards.length >= 60) break;
    }
    // Fallback: any -jid- link
    if (cards.length < 3) {
      for (const a of document.querySelectorAll("a[href]")) {
        const href = a.href || "";
        if (!/-jid-\d+/i.test(href)) continue;
        pushCard(cards, seen, "naukrigulf", href, a.innerText || a.getAttribute("title"), companyNear(a), "");
        if (cards.length >= 60) break;
      }
    }
    return cards;
  }

  function scrapeJobCards(board) {
    if (board === "indeed") return scrapeIndeedCards();
    if (board === "bayt") return scrapeBaytCards();
    if (board === "naukrigulf") return scrapeNaukrigulfCards();
    return [];
  }

  async function runBoardDiscover(options = {}) {
    const board = options.board || boardFromHost();
    if (!board) {
      return { status: "error", reason: "unknown_board", href: location.href };
    }
    if (looksLikeAuthWall()) {
      return {
        status: "needs_review",
        reason: "login_required",
        board,
        hint: "Log into this board in Chrome, then Discover selected again.",
      };
    }

    // Cloudflare / Indeed "Security Check" — wait for pass, then scrape.
    if (looksLikeChallenge()) {
      for (let i = 0; i < 18; i++) {
        await sleep(2500);
        if (!looksLikeChallenge()) break;
      }
      if (looksLikeChallenge()) {
        return {
          status: "needs_review",
          reason: "platform_verification_required",
          board,
          hint: "Pass the Indeed/Cloudflare security check in Chrome, then Discover again.",
          url: location.href,
        };
      }
    }

    await sleep(1800);

    const limit = Math.max(5, Math.min(25, Number(options.max_cards) || 20));
    let cards = scrapeJobCards(board).slice(0, limit);
    // One retry if the SERP was still hydrating.
    if (!cards.length) {
      await sleep(2200);
      cards = scrapeJobCards(board).slice(0, limit);
    }

    const searchCountry = options.country || options.location || "";
    const FOREIGN_FOR_KSA =
      /\b(dubai|abu dhabi|sharjah|ajman|uae|u\.a\.e|united arab emirates|doha|qatar|manama|bahrain)\b/i;
    const KSA_HINT =
      /\b(saudi|riyadh|jeddah|dammam|khobar|dhahran|neom|makkah|mecca|madinah|medina|jubail|yanbu|ksa)\b/i;

    for (const c of cards) {
      if (!c.location) c.location = options.location || searchCountry || "";
      if (options.country) c.country = options.country;
      // Prefer regional Indeed host as a location signal for backend geo filter.
      if (board === "indeed" && !c.location && /sa\.indeed\.com/i.test(location.hostname)) {
        c.location = "Saudi Arabia";
      }
      if (board === "indeed" && !c.location && /ae\.indeed\.com/i.test(location.hostname)) {
        c.location = "United Arab Emirates";
      }
    }

    // Client-side geo gate for KSA searches — drop obvious Gulf leakage before ingest.
    if (/saudi|ksa/i.test(searchCountry)) {
      cards = cards.filter((c) => {
        const blob = `${c.location || ""} ${c.country || ""} ${c.url || ""}`;
        if (FOREIGN_FOR_KSA.test(blob) && !KSA_HINT.test(blob)) return false;
        if (/ae\.indeed\.com/i.test(c.url || "") || /ae\.indeed\.com/i.test(location.hostname)) {
          return false;
        }
        return true;
      });
    }

    const ingest = await ApplyBridge.api(
      "/api/jobs/ingest-cards",
      { cards, country: searchCountry },
      "POST"
    );
    const body = ingest?.data || ingest || {};
    const added = body.added;
    const ingestOk = !!(ingest && (ingest.ok || body.ok));

    await ApplyBridge.logEvent("board_discover", {
      board,
      scraped: cards.length,
      added,
      ingest_ok: ingestOk,
      ingest_error: ingest?.error || body.error,
      url: location.href,
    });

    return {
      status: cards.length ? (ingestOk ? "ok" : "ingest_failed") : "empty",
      board,
      scraped: cards.length,
      ingest: body,
      error: ingestOk ? null : ingest?.error || body.error || "ingest failed",
      url: location.href,
      sample: cards.slice(0, 8).map((c) => c.title),
    };
  }

  function scrapeProfileFields() {
    const fields = {};
    const formFields = ApplyDom.readForm(document);
    for (const f of formFields) {
      if (!f.label && !f.name) continue;
      const key = (f.label || f.name || f.id || "").trim();
      if (key && (f.value || "").trim()) fields[key] = String(f.value).trim();
    }
    return fields;
  }

  async function runProfileReview(options = {}) {
    const board = options.board || boardFromHost() || "unknown";
    if (looksLikeAuthWall()) {
      return {
        status: "needs_review",
        reason: "login_required",
        board,
        hint: "Stay logged into Bayt/Naukrigulf in this Chrome profile, then re-queue.",
      };
    }

    ApplyDom.clickText("My Profile") ||
      ApplyDom.clickText("Profile") ||
      ApplyDom.clickText("Edit Profile") ||
      ApplyDom.clickText("My CV") ||
      ApplyDom.clickText("Resume");
    await sleep(900);

    const pageText = (document.body?.innerText || "").slice(0, 12000);
    const fields = scrapeProfileFields();
    const res = await ApplyBridge.api(
      "/api/agent/profile-review",
      {
        board,
        page_text: pageText,
        fields,
        url: location.href,
      },
      "POST"
    );
    const data = res.data || {};

    const fills = data.suggested_fills || {};
    const filled = [];
    for (const [field, value] of Object.entries(fills)) {
      if (!value) continue;
      const r = ApplyDom.fill(field, String(value));
      if (r.ok) filled.push({ field, value });
      await sleep(250);
    }

    await ApplyBridge.logEvent("profile_review done", {
      board,
      status: data.status,
      missing: data.missing,
      filled: filled.length,
    });

    return {
      status: data.status || "ok",
      board,
      missing: data.missing || [],
      present: data.present || [],
      filled,
      url: location.href,
      state: ApplyDom.pageState(),
    };
  }

  async function runBoardApply(options = {}) {
    const board = options.board || boardFromHost();
    const maxSteps = options.max_steps || 12;
    const log = [];

    if (looksLikeAuthWall()) {
      return {
        status: "needs_review",
        reason: "login_required",
        board,
        hint: "Log into this board in Chrome first — agent uses your session.",
      };
    }

    const gate = await ApplyBridge.heartbeat();
    if (gate.data?.kill_switch) return { status: "stopped", reason: "kill_switch" };
    const challenge = /just a moment|access denied|verify you are human|security verification/i.test(
      document.title + " " + (document.body?.innerText || "").slice(0, 1200));
    if (challenge) return { status: "needs_review", reason: "platform_verification_required", board };
    const controls = board === "bayt" ? document.querySelector("#jobToolsHeader") || document : document;
    const normalize = text => text.normalize("NFKC").replace(/[\u064b-\u065f\u0670]/g, "").trim();
    const buttons = ApplyDom.queryAll("button, a, [role=button]", controls);
    if (buttons.some(node => node.disabled && /^(?:applied|تم التقديم|تم تقديم الطلب)$/i.test(normalize(ApplyDom.textOf(node))))) {
      return { status: "applied", reason: "already_applied", board };
    }
    const cta = buttons.find(node => !node.disabled &&
      /^(?:apply|apply now|easy apply|quick apply|apply for this job|قدم|قدم الآن|تقدم الآن|التقديم الآن|التقديم السهل)$/i.test(
        normalize(ApplyDom.textOf(node))));
    const dialog = () => ApplyDom.queryAll("dialog[open], [role=dialog], .modal.show").find(node =>
      /apply|application/i.test(node.innerText) && node.querySelector("input, textarea, select"));
    if (!dialog()) {
      if (!cta) return { status: "needs_review", reason: "apply_button_not_found", board };
      const targetId = cta.getAttribute("aria-controls");
      const controlled = targetId && document.getElementById(targetId);
      const opensDialog = cta.getAttribute("aria-haspopup") === "dialog" ||
        cta.getAttribute("data-bs-toggle") === "modal" ||
        controlled?.matches("dialog, [role=dialog], .modal");
      if (!opensDialog) {
        return { status: "needs_review", reason: "apply_may_submit_without_review", board,
          hint: "The board does not expose a separate application form on this page." };
      }
      cta.click();
      for (let attempt = 0; attempt < 12 && !dialog(); attempt++) await sleep(500);
      if (!dialog()) return { status: "needs_review", reason: "board_application_form_not_opened", board };
    }
    log.push({ step: "open", open: { ok: true, method: "application_dialog" }, board });

    const result = await ApplyExternal.runExternalApply({ ...options, max_steps: maxSteps });
    return { ...result, board, log: [...log, ...(result.log || [])] };
  }

  global.ApplyBoard = {
    runProfileReview,
    runBoardApply,
    runBoardDiscover,
    boardFromHost,
  };
})(self);
