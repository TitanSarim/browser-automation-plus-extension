/** Scrape Google (or Bing) SERP for LinkedIn jobs / recruiter posts. */
(function (global) {
  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;

  function extractEmail(text) {
    const matches = String(text || "").match(EMAIL_RE) || [];
    for (const m of matches) {
      const low = m.toLowerCase();
      if (low.includes("noreply") || low.includes("linkedin.com") || low.includes("example.com")) continue;
      return m;
    }
    return "";
  }

  function cleanTitle(raw) {
    return String(raw || "")
      .replace(/\s*[|–-]\s*LinkedIn.*$/i, "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 160);
  }

  function companyFromTitle(title) {
    const parts = title.split(/\s+[|–-]\s+/);
    if (parts.length >= 2) return parts[parts.length - 1].slice(0, 120);
    return "LinkedIn";
  }

  function serpLinks(mode) {
    const out = [];
    const seen = new Set();
    const wantIndeed = mode === "indeed" || mode === "indeed_google";
    const anchors = Array.from(
      document.querySelectorAll(
        "#search a[href], #rso a[href], a[href*='linkedin.com'], a[href*='indeed.'], li.b_algo h2 a[href], #b_results a[href]"
      )
    );
    for (const a of anchors) {
      let href = a.href || "";
      try {
        href = new URL(href, location.href).href;
      } catch (_) {
        continue;
      }
      // Google wraps some links — prefer ping / data attributes when present
      if (href.includes("google.com/url")) {
        try {
          const u = new URL(href);
          href = u.searchParams.get("q") || u.searchParams.get("url") || href;
        } catch (_) {
          /* keep */
        }
      }
      let host = "";
      try {
        host = new URL(href, location.href).hostname.toLowerCase();
      } catch (_) {
        continue;
      }
      if (wantIndeed) {
        // Query strings often contain "site:sa.indeed.com" — require the real host.
        if (!(host === "indeed.com" || host.endsWith(".indeed.com"))) continue;
      } else if (!(host === "linkedin.com" || host.endsWith(".linkedin.com"))) {
        continue;
      }
      // Keep jk query for Indeed; strip other noise.
      let key = href;
      try {
        const u = new URL(href);
        if (/indeed\./i.test(u.hostname) && u.searchParams.get("jk")) {
          key = `${u.origin}/viewjob?jk=${u.searchParams.get("jk")}`;
        } else {
          key = href.split("#")[0];
        }
      } catch (_) {
        key = href.split("?")[0];
      }
      if (seen.has(key)) continue;
      seen.add(key);
      const title = cleanTitle(a.innerText || a.getAttribute("aria-label") || "");
      const parent =
        a.closest("div.g, div.MjjYud, li.b_algo, div[data-sokoban-container], div.xpd") || a.parentElement;
      const snippet = ((parent && parent.innerText) || "").replace(/\s+/g, " ").trim().slice(0, 500);
      out.push({ href: key, title, snippet });
      if (out.length >= 40) break;
    }
    return out;
  }

  function toJobCards(links, mode, options) {
    const cards = [];
    const seen = new Set();
    const FOREIGN_FOR_KSA =
      /\b(dubai|abu dhabi|sharjah|ajman|uae|u\.a\.e|united arab emirates|doha|qatar|manama|bahrain)\b/i;
    const KSA_HINT =
      /\b(saudi|riyadh|jeddah|dammam|khobar|dhahran|neom|makkah|mecca|madinah|medina|jubail|yanbu|ksa)\b/i;
    const searchCountry = options.country || options.location || "";

    for (const item of links) {
      const href = item.href || "";
      if (seen.has(href)) continue;

      if (mode === "indeed" || mode === "indeed_google") {
        let host = "";
        try {
          host = new URL(href).hostname.toLowerCase();
        } catch (_) {
          continue;
        }
        if (!(host === "indeed.com" || host.endsWith(".indeed.com"))) continue;
        const jk =
          (href.match(/(?:[?&]|%3F|%26)(?:jk|vjk)(?:=|%3D)([a-f0-9]{8,})/i) || [])[1] || "";
        // Only real job postings — skip Indeed/Google search landing pages.
        if (!jk && !/\/(viewjob|rc\/clk|pagead\/clk|jobs\/view)/i.test(href)) continue;
        let url = href;
        try {
          if (jk) url = `https://${host}/viewjob?jk=${jk}`;
        } catch (_) {
          /* keep */
        }
        const blob = `${item.title || ""} ${item.snippet || ""} ${url}`;
        if (/saudi|ksa/i.test(searchCountry)) {
          if (FOREIGN_FOR_KSA.test(blob) && !KSA_HINT.test(blob)) continue;
          if (/ae\.indeed\.com/i.test(url)) continue;
        }
        seen.add(url);
        const title = (item.title || options.title || "Indeed job").slice(0, 160);
        cards.push({
          job_id: jk,
          url,
          title,
          company: companyFromTitle(item.title || "") || "Indeed",
          location: searchCountry || "",
          description: item.snippet || "",
          has_easy_apply: true,
          source: "indeed",
          apply_channel: "indeed",
          country: options.country || "",
        });
        if (cards.length >= 30) break;
        continue;
      }

      if (mode === "li_google") {
        // LinkedIn uses slug-id URLs: /jobs/view/software-engineer-at-acme-4499696534
        const m =
          href.match(/linkedin\.com\/jobs\/view\/(?:[^/?#]*-)?(\d{6,})/i) ||
          href.match(/[?&]currentJobId=(\d{6,})/i);
        if (!m) {
          // Keep collection / search hits that clearly look like a role title.
          if (!/linkedin\.com\/jobs\//i.test(href)) continue;
          if ((item.title || "").trim().length < 6) continue;
          seen.add(href);
          cards.push({
            job_id: "",
            url: href,
            title: (item.title || options.title || "LinkedIn job").slice(0, 160),
            company: companyFromTitle(item.title || ""),
            location: options.location || options.country || "",
            description: item.snippet || "",
            has_easy_apply: true,
            source: "li_google",
            apply_channel: "linkedin_easy",
            recruiter_email: extractEmail(item.snippet) || null,
            country: options.country || "",
          });
          continue;
        }
        seen.add(href);
        const url = `https://www.linkedin.com/jobs/view/${m[1]}`;
        const title = item.title || options.title || "LinkedIn job";
        cards.push({
          job_id: m[1],
          url,
          title: title.slice(0, 160) || options.title || "LinkedIn job",
          company: companyFromTitle(title),
          location: options.location || options.country || "",
          description: item.snippet || "",
          has_easy_apply: true,
          source: "li_google",
          apply_channel: "linkedin_easy",
          recruiter_email: extractEmail(item.snippet) || null,
          country: options.country || "",
        });
      } else {
        // recruiter posts
        if (!/linkedin\.com\/(posts|feed\/update|pulse)\//i.test(href) && !/\/posts\//i.test(href)) {
          // allow /in/... activity only if snippet screams hiring
          if (!/hiring|vacancy|looking for|send (cv|resume)/i.test(item.snippet || item.title || "")) {
            continue;
          }
          if (/\/jobs\//i.test(href)) continue;
        }
        seen.add(href);
        const title =
          item.title ||
          (options.title ? `${options.title} (recruiter post)` : "Hiring post");
        cards.push({
          job_id: "",
          url: href,
          title: String(title).slice(0, 160),
          company: companyFromTitle(item.title || "") || "Recruiter post",
          location: options.location || options.country || "",
          description: item.snippet || "",
          has_easy_apply: false,
          source: "li_posts",
          apply_channel: "linkedin_post",
          recruiter_email: extractEmail(`${item.snippet} ${item.title}`) || null,
          external_apply_url: href,
          country: options.country || "",
        });
      }
      if (cards.length >= 30) break;
    }
    return cards;
  }

  async function runGoogleSerpDiscover(options = {}) {
    const mode = options.mode || options.board || "li_google";
    const host = location.hostname.toLowerCase();
    if (!host.includes("google.") && !host.includes("bing.com")) {
      return { status: "error", reason: "not_serp", href: location.href };
    }

    await sleep(1800);
    window.scrollBy(0, 1000);
    await sleep(600);

    // Dismiss consent if present (best-effort)
    const consent =
      ApplyDom.clickText("Accept all") ||
      ApplyDom.clickText("I agree") ||
      ApplyDom.clickText("Accept") ||
      ApplyDom.clickText("Alle akzeptieren");
    if (consent) await sleep(1000);

    const links = serpLinks(mode);
    const cards = toJobCards(links, mode, options);

    const ingest = await ApplyBridge.api(
      "/api/jobs/ingest-cards",
      { cards, country: options.country || options.location || "" },
      "POST"
    );
    const body = ingest?.data || ingest || {};
    const ingestOk = !!(ingest && (ingest.ok || body.ok));

    await ApplyBridge.logEvent("google_serp_discover", {
      mode,
      links: links.length,
      scraped: cards.length,
      added: body.added,
      ingest_ok: ingestOk,
      url: location.href,
    });

    return {
      status: cards.length ? (ingestOk ? "ok" : "ingest_failed") : "empty",
      mode,
      links: links.length,
      scraped: cards.length,
      ingest: body,
      sample: cards.slice(0, 6).map((c) => c.title),
      url: location.href,
    };
  }

  global.ApplyGoogleSerp = { runGoogleSerpDiscover, serpLinks };
})(self);
