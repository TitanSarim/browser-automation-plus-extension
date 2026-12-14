/** LinkedIn: Easy Apply helpers + recruiter post / content discovery. */
(function (global) {
  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
  const HIRING_RE =
    /\b(we(?:'re| are)? hiring|hiring|looking for|open role|job opening|vacancy|join (?:our|my) team|send (?:your )?(?:cv|resume)|apply (?:now|at)|dm me|role available|now hiring|urgent hiring|positions? open)\b/i;

  function extractEmail(text) {
    const matches = String(text || "").match(EMAIL_RE) || [];
    for (const m of matches) {
      const low = m.toLowerCase();
      if (low.includes("noreply") || low.includes("linkedin.com") || low.includes("example.com")) {
        continue;
      }
      return m;
    }
    return "";
  }

  function scrapeContentPosts(options = {}) {
    const cards = [];
    const seen = new Set();
    const nodes = Array.from(
      document.querySelectorAll(
        "div.feed-shared-update-v2, div.update-components-actor, article, div[data-urn*='activity']"
      )
    );
    const roots =
      nodes.length > 0
        ? nodes
        : Array.from(document.querySelectorAll("div.reusable-search__result-container, li.artdeco-list__item"));

    for (const root of roots) {
      const text = (root.innerText || "").replace(/\s+/g, " ").trim();
      if (!text || text.length < 40) continue;
      // Content search already includes "hiring" in the query — keep soft filter.
      if (!HIRING_RE.test(text) && !/\b(engineer|developer|software|backend|frontend|fullstack|full[- ]stack|\.net|react|python|java)\b/i.test(text)) {
        continue;
      }

      let url = "";
      const link =
        root.querySelector("a[href*='/posts/'], a[href*='/feed/update/'], a[href*='activity']") ||
        root.querySelector("a.app-aware-link[href*='linkedin.com']");
      if (link && link.href) {
        try {
          url = new URL(link.href, location.href).href.split("?")[0];
        } catch (_) {
          url = link.href;
        }
      }
      if (!url) {
        const urn = root.getAttribute("data-urn") || "";
        if (urn.includes("activity:")) {
          url = `https://www.linkedin.com/feed/update/${urn}/`;
        }
      }
      if (!url || seen.has(url)) continue;
      seen.add(url);

      const actor =
        root.querySelector(".update-components-actor__name, .feed-shared-actor__name, span.entity-result__title-text") ||
        null;
      const company = ((actor && actor.innerText) || "Recruiter post").replace(/\s+/g, " ").trim().slice(0, 120);
      const email = extractEmail(text);
      const titleBits = text.slice(0, 140);
      let title = titleBits;
      const m = text.match(
        /(?:hiring|looking for|open role for)\s+([A-Za-z0-9+#./\-\s]{4,80}?)(?:\.|,|!|\sat\s|\sin\s|$)/i
      );
      if (m) title = m[1].trim();
      if (title.length < 6) title = (options.title ? `${options.title} (recruiter post)` : "Hiring post");

      cards.push({
        job_id: "",
        url,
        title: title.slice(0, 160),
        company,
        location: options.location || options.country || "",
        description: text.slice(0, 1200),
        has_easy_apply: false,
        source: "li_posts",
        apply_channel: "linkedin_post",
        recruiter_email: email || null,
        external_apply_url: url,
        country: options.country || "",
      });
      if (cards.length >= Math.min(20, options.max_cards || 20)) break;
    }
    return cards;
  }

  function scrapeJobsSearch(options = {}) {
    const cards = [];
    const seen = new Set();
    const limit = Math.max(5, Math.min(25, Number(options.max_cards) || 20));
    const nodes = Array.from(
      document.querySelectorAll(
        "li.jobs-search-results__list-item, div.job-card-container, li.scaffold-layout__list-item, div[data-job-id], a[href*='/jobs/view/']",
      ),
    );
    for (const node of nodes) {
      const link =
        node.matches?.("a[href*='/jobs/view/']")
          ? node
          : node.querySelector?.("a[href*='/jobs/view/']");
      if (!link || !link.href) continue;
      let url = "";
      let jobId = "";
      try {
        const u = new URL(link.href, location.href);
        url = u.href.split("?")[0];
        const m = url.match(/\/jobs\/view\/(?:[\w-]+-)?(\d+)/i) || url.match(/\/jobs\/view\/(\d+)/i);
        jobId = (m && m[1]) || u.searchParams.get("currentJobId") || "";
      } catch (_) {
        url = link.href;
      }
      if (!url || seen.has(url)) continue;
      seen.add(url);

      const titleEl =
        node.querySelector?.(
          ".job-card-list__title, .artdeco-entity-lockup__title, a.job-card-container__link, .job-card-container__link",
        ) || link;
      const companyEl = node.querySelector?.(
        ".job-card-container__primary-description, .artdeco-entity-lockup__subtitle, .job-card-container__company-name",
      );
      const locEl = node.querySelector?.(
        ".job-card-container__metadata-item, .artdeco-entity-lockup__caption, .job-card-container__metadata-wrapper li",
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
      const locationText = ((locEl && locEl.innerText) || options.location || options.country || "")
        .replace(/\s+/g, " ")
        .trim();
      const body = (node.innerText || "").slice(0, 800);
      cards.push({
        job_id: jobId,
        url,
        title,
        company,
        location: locationText,
        description: body,
        has_easy_apply: /easy apply/i.test(body),
        source: "linkedin",
        apply_channel: "linkedin_easy",
        country: options.country || "",
      });
      if (cards.length >= limit) break;
    }
    return cards;
  }

  async function ingestCards(cards, options = {}) {
    const ingest = await ApplyBridge.api(
      "/api/jobs/ingest-cards",
      { cards, country: options.country || options.location || "" },
      "POST",
    );
    const body = ingest?.data || ingest || {};
    const ingestOk = !!(ingest && (ingest.ok || body.ok));
    return { ingest, body, ingestOk };
  }

  async function runLiPostsDiscover(options = {}) {
    if (!location.hostname.includes("linkedin.com")) {
      return { status: "error", reason: "not_linkedin", href: location.href };
    }
    if (/checkpoint|authwall|login|challenge/i.test(location.pathname)) {
      return { status: "needs_review", reason: "linkedin_access_check" };
    }
    await sleep(1500 + Math.random() * 2000);
    // Content search is lazy — nudge scroll so more posts hydrate.
    try {
      window.scrollBy(0, Math.floor(window.innerHeight * 0.8));
      await sleep(900);
      window.scrollBy(0, Math.floor(window.innerHeight * 0.8));
      await sleep(900);
    } catch (_) {
      /* ignore */
    }
    const cards = scrapeContentPosts(options);
    const { body, ingestOk } = await ingestCards(cards, options);

    await ApplyBridge.logEvent("li_posts_discover", {
      scraped: cards.length,
      added: body.added,
      ingest_ok: ingestOk,
      url: location.href,
    });

    return {
      status: cards.length ? (ingestOk ? "ok" : "ingest_failed") : "empty",
      scraped: cards.length,
      ingest: body,
      sample: cards.slice(0, 6).map((c) => c.title),
      url: location.href,
    };
  }

  async function runLiJobsDiscover(options = {}) {
    if (!location.hostname.includes("linkedin.com")) {
      return { status: "error", reason: "not_linkedin", href: location.href };
    }
    if (/checkpoint|authwall|login|challenge/i.test(location.pathname)) {
      return { status: "needs_review", reason: "linkedin_access_check" };
    }
    await sleep(1800 + Math.random() * 1200);
    try {
      window.scrollBy(0, Math.floor(window.innerHeight * 0.9));
      await sleep(800);
    } catch (_) {
      /* ignore */
    }
    const cards = scrapeJobsSearch(options);
    const { body, ingestOk } = await ingestCards(cards, options);
    await ApplyBridge.logEvent("li_jobs_discover", {
      scraped: cards.length,
      added: body.added,
      ingest_ok: ingestOk,
      url: location.href,
    });
    return {
      status: cards.length ? (ingestOk ? "ok" : "ingest_failed") : "empty",
      scraped: cards.length,
      ingest: body,
      sample: cards.slice(0, 6).map((c) => c.title),
      url: location.href,
    };
  }

  global.ApplyLinkedIn = {
    runLiPostsDiscover,
    runLiJobsDiscover,
    scrapeContentPosts,
    scrapeJobsSearch,
  };

  // Boot log
  (async function () {
    try {
      await ApplyBridge.logEvent("linkedin content script ready", {
        path: location.pathname,
        version: "0.5.21",
      });
    } catch (_) {
      /* ignore */
    }
  })();
})(self);
