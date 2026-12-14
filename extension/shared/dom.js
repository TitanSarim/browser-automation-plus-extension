/** Safe DOM helpers for content scripts (no webdriver). */
(function (global) {
  function visible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
      return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function textOf(el) {
    return (el.innerText || el.textContent || "").trim().replace(/\s+/g, " ");
  }

  function queryAll(sel, root = document) {
    return Array.from(root.querySelectorAll(sel)).filter(visible);
  }

  function readForm(root = document) {
    const fields = [];
    queryAll("input, textarea, select", root).forEach((el, index) => {
      const label =
        (el.labels && el.labels[0] && textOf(el.labels[0])) ||
        el.getAttribute("aria-label") ||
        el.getAttribute("placeholder") ||
        el.name ||
        el.id ||
        `field_${index}`;
      fields.push({
        index,
        tag: el.tagName.toLowerCase(),
        type: el.type || "",
        name: el.name || "",
        id: el.id || "",
        label,
        value: el.type === "password" ? "" : el.value || "",
        required: !!el.required,
      });
    });
    return fields;
  }

  function listButtons(root = document) {
    const nodes = [
      ...queryAll("button", root),
      ...queryAll('[role="button"]', root),
      ...queryAll("a", root).filter((a) => /apply|submit|next|continue|review|connect|message/i.test(textOf(a))),
    ];
    return nodes.map((el) => textOf(el)).filter(Boolean).slice(0, 40);
  }

  function fill(selectorOrLabel, value) {
    let bySelector = null;
    try { bySelector = document.querySelector(selectorOrLabel); } catch (_) {}
    let el =
      bySelector ||
      queryAll("input, textarea, select").find((node) => {
        const label =
          (node.labels && node.labels[0] && textOf(node.labels[0])) ||
          node.getAttribute("aria-label") ||
          node.placeholder ||
          "";
        return label.toLowerCase().includes(String(selectorOrLabel).toLowerCase());
      });
    if (!el) return { ok: false, error: "field not found" };
    el.focus();
    if (el.tagName === "SELECT") {
      const option = [...el.options].find(o => o.value === String(value) || o.text.trim().toLowerCase() === String(value).trim().toLowerCase());
      if (!option) return { ok: false, error: "option not found" };
      el.value = option.value;
      el.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }
    return { ok: true };
  }

  function isCompanySiteApplyText(t) {
    return /company\s*site|company\s*website|employer\s*site|external\s*site|on the company|apply externally|continue to apply/i.test(
      t || "",
    );
  }

  function clickText(label) {
    const needle = String(label).toLowerCase().trim();
    const nodes = [...queryAll("button"), ...queryAll('[role="button"]'), ...queryAll("a")];
    // Prefer exact / short matches so "Continue" does not hit "Continue reading".
    let el = nodes.find((node) => textOf(node).toLowerCase() === needle);
    if (!el) {
      el = nodes.find((node) => {
        const t = textOf(node).toLowerCase();
        return t === needle || (t.includes(needle) && t.length <= needle.length + 18);
      });
    }
    // Apply CTAs are often longer ("Apply with Indeed") — allow looser match,
    // but never steal "Apply on company site" when looking for Indeed Apply.
    if (!el && /apply/i.test(needle)) {
      el = nodes.find((node) => {
        const t = textOf(node).toLowerCase();
        if (isCompanySiteApplyText(t) && !/company|employer|external/i.test(needle)) {
          return false;
        }
        return (
          t.includes(needle) ||
          (needle.length >= 5 && t.startsWith(needle.slice(0, 5)) && t.includes("apply"))
        );
      });
    }
    if (!el) return { ok: false, error: "button not found" };
    el.click();
    return { ok: true, text: textOf(el) };
  }

  /** Prefer Indeed/Easy Apply CTAs; never click company-site apply. */
  function clickIndeedApply() {
    const hardSelectors = [
      "#indeedApplyButton",
      "button[id*='indeed-apply' i]",
      "button[id*='indeedApply' i]",
      "[data-indeed-apply-button]",
      "button.jobsearch-IndeedApplyButton-newDesign",
      "button[aria-label*='Apply with Indeed' i]",
      "button[aria-label*='Indeed Apply' i]",
      "a[aria-label*='Apply with Indeed' i]",
      "[data-tn-element='job-apply-button']",
    ];
    for (const sel of hardSelectors) {
      try {
        const el = document.querySelector(sel);
        if (el && visible(el) && !el.disabled) {
          const t = textOf(el);
          if (isCompanySiteApplyText(t)) continue;
          el.click();
          return { ok: true, text: t || sel, via: "selector" };
        }
      } catch (_) {
        /* ignore bad selector */
      }
    }

    const nodes = [...queryAll("button"), ...queryAll('[role="button"]'), ...queryAll("a")];
    const scored = [];
    for (const el of nodes) {
      if (el.disabled) continue;
      const t = textOf(el);
      const aria = (el.getAttribute("aria-label") || "").trim();
      const blob = `${t} ${aria}`.toLowerCase();
      if (!/apply/i.test(blob)) continue;
      if (isCompanySiteApplyText(blob)) {
        scored.push({ el, t: t || aria, score: -100 });
        continue;
      }
      let score = 0;
      if (/apply with indeed|indeed apply|easily apply/i.test(blob)) score += 100;
      if (/^apply now$/i.test(t)) score += 70;
      if (/^apply$/i.test(t)) score += 60;
      if (/indeed/i.test(blob)) score += 40;
      if (/easy apply/i.test(blob)) score += 50;
      if (el.id && /indeed|apply/i.test(el.id)) score += 30;
      if (score > 0) scored.push({ el, t: t || aria, score });
    }
    scored.sort((a, b) => b.score - a.score);
    const best = scored[0];
    if (!best || best.score < 50) {
      const companyOnly = scored.some((x) => x.score < 0);
      return {
        ok: false,
        error: companyOnly ? "company_site_apply_only" : "apply_button_not_found",
        candidates: scored.slice(0, 6).map((x) => ({ text: x.t, score: x.score })),
      };
    }
    best.el.click();
    return { ok: true, text: best.t, via: "scored", score: best.score };
  }

  function pageState() {
    return {
      url: location.href,
      host: location.hostname,
      title: document.title,
      forms: readForm(),
      buttons: listButtons(),
      modal: document.querySelector('[role="dialog"], .jobs-easy-apply-modal')
        ? "open"
        : null,
    };
  }

  global.ApplyDom = {
    visible,
    textOf,
    queryAll,
    readForm,
    listButtons,
    fill,
    clickText,
    clickIndeedApply,
    isCompanySiteApplyText,
    pageState,
  };
})(self);
