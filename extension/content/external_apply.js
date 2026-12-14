/** External careers / Indeed SmartApply filler — resume, questions, continue, submit. */
(function (global) {
  const VERSION = "0.5.20";
  let ragDisabledUntil = 0;

  function findSubmitButton() {
    const nodes = [
      ...ApplyDom.queryAll("button"),
      ...ApplyDom.queryAll('[role="button"]'),
      ...ApplyDom.queryAll('button[type="submit"]'),
      ...ApplyDom.queryAll("a"),
    ];
    return nodes.find((b) => {
      if (!ApplyDom.visible(b) || b.disabled) return false;
      const t = ApplyDom.textOf(b);
      return /submit/i.test(t) && /application|your app/i.test(t);
    });
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function isPlaceholderResumeLabel(text) {
    return /^(loading|please wait|skeleton|…|\.{2,}|select( a)? resume)?$/i.test(
      (text || "").trim(),
    ) || /\bloading\b/i.test(text || "");
  }

  function isWeakCoverDraft(text) {
    const t = (text || "").trim();
    if (!t) return true;
    if (t.length < 80) return true;
    return /willing to relocate|work authorized|no sponsorship required|software engineer,\s*\d+\s*years/i.test(
      t,
    );
  }

  function isWrongHearAboutAnswer(text) {
    const t = (text || "").trim();
    if (!t) return true;
    // Prior RAG answers sometimes hallucinate unrelated employers.
    return /saudi azm|i learned about .{3,40} through linkedin while exploring/i.test(t);
  }

  function looksLikeAuthWall() {
    const t = (document.body?.innerText || "").slice(0, 4000).toLowerCase();
    return (
      /create (an )?account|sign in|log in|verify you are human|captcha|cloudflare/i.test(t) &&
      !!document.querySelector('input[type="password"]')
    );
  }

  function isResumeSelectionPage() {
    const href = location.href.toLowerCase();
    const text = (document.body?.innerText || "").slice(0, 5000).toLowerCase();
    return (
      href.includes("resume-selection") ||
      href.includes("resume-module") ||
      (/upload or create a resume|select a resume|choose a resume|resume options/i.test(text) &&
        href.includes("indeedapply"))
    );
  }

  function isQuestionsPage() {
    const href = location.href.toLowerCase();
    return (
      href.includes("questions-module") ||
      href.includes("/questions/") ||
      href.includes("relevant-experience") ||
      href.includes("qualification")
    );
  }

  function isReviewOrSubmitPage() {
    const href = location.href.toLowerCase();
    const text = (document.body?.innerText || "").slice(0, 3000).toLowerCase();
    return (
      href.includes("review") ||
      href.includes("submit") ||
      /review your application|submit your application|submit application/i.test(text)
    );
  }

  function clickContinueLike() {
    const nodes = [
      ...ApplyDom.queryAll("button"),
      ...ApplyDom.queryAll('[role="button"]'),
      ...ApplyDom.queryAll('button[type="submit"]'),
    ];
    const order = [
      /^(continue|next|save and continue|review)$/i,
      /^continue$/i,
    ];
    for (const re of order) {
      const el = nodes.find((n) => re.test(ApplyDom.textOf(n)) && !n.disabled);
      if (el) {
        el.click();
        return { ok: true, text: ApplyDom.textOf(el) };
      }
    }
    const disabled = nodes.find((n) => /^continue$/i.test(ApplyDom.textOf(n)) && n.disabled);
    if (disabled) return { ok: false, error: "continue_disabled" };
    return { ok: false, error: "continue_not_found" };
  }

  function selectExistingResume() {
    const radios = ApplyDom.queryAll(
      'input[type="radio"], input[type="checkbox"], [role="radio"], [role="option"]',
    );
    for (const el of radios) {
      const label =
        (el.labels && el.labels[0] && ApplyDom.textOf(el.labels[0])) ||
        el.getAttribute("aria-label") ||
        el.closest("label")?.innerText ||
        "";
      if (isPlaceholderResumeLabel(label)) continue;
      const blob = `${label} ${el.name || ""} ${el.id || ""}`.toLowerCase();
      // Prefer real resume cards (pdf / cv), never click bare "Loading".
      if (!/\.pdf|resume|cv|curriculum/i.test(blob)) continue;
      try {
        el.click();
        if ("checked" in el) {
          el.checked = true;
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
        return { ok: true, method: "radio", label: (label || "").slice(0, 80) };
      } catch (_) {}
    }
    const cards = [
      ...ApplyDom.queryAll('[data-testid*="resume" i]'),
      ...ApplyDom.queryAll('[class*="resume" i]'),
      ...ApplyDom.queryAll("li, article, label, div").filter((el) => {
        const t = ApplyDom.textOf(el);
        return (
          t &&
          t.length < 200 &&
          !isPlaceholderResumeLabel(t) &&
          /\.pdf|resume|curriculum/i.test(t)
        );
      }),
    ];
    for (const card of cards.slice(0, 15)) {
      const text = ApplyDom.textOf(card);
      if (isPlaceholderResumeLabel(text)) continue;
      const clickable =
        card.closest("button, [role='button'], [role='radio'], label, a") || card;
      if (!ApplyDom.visible(clickable)) continue;
      clickable.click();
      return { ok: true, method: "card", text: text.slice(0, 80) };
    }
    return { ok: false, error: "no_resume_option" };
  }

  async function uploadResumeFromApi(jobId, input = null, { filename, dropTarget } = {}) {
    if (!jobId) return { ok: false, error: "no_job_id" };
    const fileInput = input || document.querySelector('input[type="file"]');
    if (!fileInput) return { ok: false, error: "no_file_input" };
    try {
      const res = await ApplyBridge.sendRuntime({ type: "cv_file", job_id: Number(jobId) });
      if (!res?.ok) return { ok: false, error: res?.error || "cv_download_failed" };
      const bytes = Uint8Array.from(atob(res.base64), c => c.charCodeAt(0));
      filename = filename || res.filename;
      if (bytes.length < 5 || String.fromCharCode(...bytes.subarray(0, 5)) !== "%PDF-") {
        return { ok: false, error: "invalid_cv_pdf" };
      }
      const file = new File([bytes], filename, { type: "application/pdf" });
      const dt = new DataTransfer();
      dt.items.add(file);
      if (dropTarget) {
        dropTarget.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: dt }));
      } else {
        fileInput.files = dt.files;
        fileInput.dispatchEvent(new Event("input", { bubbles: true }));
        fileInput.dispatchEvent(new Event("change", { bubbles: true }));
      }
      return { ok: true, method: dropTarget ? "drop" : "upload", filename, bytes: file.size };
    } catch (err) {
      return { ok: false, error: String(err) };
    }
  }

  function workableResumeInput() {
    const inputs = [...document.querySelectorAll('input[type="file"]')].filter(input =>
      input.required || /(?:^|,)(?:\.pdf|application\/pdf)(?:,|$)/i.test(input.accept || ""));
    return inputs.length === 1 ? inputs[0] : null;
  }

  function workableResumeState(input, filename) {
    const field = input?.parentElement?.parentElement;
    const text = field?.innerText || "";
    const error = text.match(/file (?:is )?too (?:big|large)|upload failed|invalid file type|could not upload/i)?.[0];
    const busy = field && ApplyDom.queryAll('[aria-busy="true"], [role="progressbar"], progress', field).length > 0;
    const viewLink = filename && field && ApplyDom.queryAll("a[href]", field).some(link => {
      const label = link.getAttribute("aria-label") || link.getAttribute("title") || link.textContent;
      return label?.trim().toLowerCase() === `view ${filename}`.toLowerCase();
    });
    return { field, error, accepted: Boolean(viewLink && !error && !busy) };
  }

  async function uploadWorkableResume(jobId, profile, title, log) {
    const filenamePart = value => String(value || "").trim().replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_|_$/g, "");
    const stem = [filenamePart(profile.full_name), filenamePart(title)].filter(Boolean).join("_").slice(0, 112);
    const filename = stem ? stem + ".pdf" : `resume-${jobId}.pdf`;
    let reason = "assigned_cv_upload_not_confirmed";
    for (let attempt = 1; attempt <= 2; attempt++) {
      const gate = await ApplyBridge.heartbeat();
      if (gate.data?.kill_switch) return { status: "stopped", reason: "kill_switch" };
      const challengeText = document.title + " " + (document.body?.innerText || "").slice(0, 1200);
      if (/verify you are human|security verification|just a moment/i.test(challengeText)) {
        return { status: "needs_review", reason: "platform_verification_required" };
      }
      const input = workableResumeInput();
      if (!input) return { status: "needs_review", reason: "assigned_cv_upload_failed: resume_input_unverified" };
      const previous = workableResumeState(input);
      if (previous.error) {
        previous.field.querySelector('button[aria-label="dismiss" i]')?.click();
      }
      const current = workableResumeInput() || input;
      const field = workableResumeState(current).field;
      const dropTarget = attempt === 2 && /drag and drop here/i.test(field?.innerText || "")
        ? [...field.querySelectorAll("span, p, label")].find(element => /drag and drop here/i.test(element.innerText)) || field
        : null;
      const upload = await uploadResumeFromApi(jobId, current, { filename, dropTarget });
      log.push({ step: "resume_upload", attempt, upload });
      if (!upload.ok) {
        reason = "assigned_cv_upload_failed: " + upload.error;
        if (upload.error === "invalid_cv_pdf") break;
        continue;
      }
      for (let check = 0; check < 6; check++) {
        await sleep(750);
        const state = workableResumeState(workableResumeInput(), filename);
        if (state.error) {
          reason = "resume_rejected_by_workable: " + state.error;
          break;
        }
        if (check >= 3 && state.accepted) return { filename };
        reason = "assigned_cv_upload_not_confirmed";
      }
    }
    return { status: "needs_review", reason };
  }

  async function handleResumeSelection(jobId) {
    const steps = [];
    if (!document.querySelector('input[type="file"]')) {
      for (const label of ["Upload a resume", "Resume options", "Upload"]) {
        if (ApplyDom.clickText(label).ok) { await sleep(800); break; }
      }
    }
    const uploaded = await uploadResumeFromApi(jobId);
    steps.push({ upload: uploaded });
    if (!uploaded.ok) return { ok: false, steps, error: "assigned_cv_upload_required" };
    await sleep(1500);
    const cont = clickContinueLike();
    steps.push({ continue: cont });
    await sleep(1400);
    return { ok: !!cont.ok || !isResumeSelectionPage(), steps };
  }

  async function loadProfile() {
    try {
      const res = await ApplyBridge.api("/api/jobs/profile", null, "GET");
      const data = (res && res.data) || {};
      // API may return the profile object directly or nested.
      if (data.linkedin_url || data.email || data.full_name) return data;
      if (data.profile && typeof data.profile === "object") return data.profile;
      return data;
    } catch (_) {
      return {};
    }
  }

  async function loadCoverLetter(jobId) {
    if (!jobId) return { text: "", company: "", title: "" };
    try {
      const res = await ApplyBridge.api(`/api/jobs/${jobId}/cover-text`, null, "GET");
      const data = (res && res.data) || {};
      return {
        text: (data.text || "").trim(),
        company: data.company || "",
        title: data.title || "",
      };
    } catch (_) {
      return { text: "", company: "", title: "" };
    }
  }

  async function runSanadApply(jobId, profile, title) {
    const form = document.querySelector("#apply form");
    const resume = form?.querySelector("#career-cv");
    const submit = form?.querySelector('button[type="submit"]');
    if (!jobId || !resume || !submit) {
      return { status: "needs_review", reason: "unsupported_careers_ats" };
    }
    const phone = String(profile.phone || "").split("|")[0].replace(/[^\d+]/g, "");
    const answers = {
      "#career-name": profile.full_name,
      "#career-email": profile.email,
      '[name="countryCode"]': "+966",
      "#career-phone": phone.match(/^\+966(5\d{8})$/)?.[1],
      "#career-linkedin": profile.linkedin_url,
      "#career-exceptional-work": savedAnswer(profile, "What exceptional engineering work have you done?"),
      "#career-ideal-candidate": savedAnswer(profile, "What makes you the ideal candidate for this position?"),
      "#career-availability": profile.notice_period,
    };
    const source = form.querySelector("#career-heard-about");
    for (const [selector, answer] of Object.entries(answers)) {
      const field = form.querySelector(selector);
      if (!field || !answer) return { status: "needs_review", reason: "missing_answers: " + selector };
      setNativeValue(field, answer);
    }
    if (!source?.querySelector('option[value="searchEngine"]')) {
      return { status: "needs_review", reason: "application_source_option_unavailable" };
    }
    source.value = "searchEngine";
    source.dispatchEvent(new Event("change", { bubbles: true }));
    const stem = [profile.full_name, title].filter(Boolean).join(" ").replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_|_$/g, "");
    const upload = await uploadResumeFromApi(jobId, resume, { filename: stem + ".pdf" });
    if (!upload.ok || resume.files?.[0]?.name !== upload.filename) {
      return { status: "needs_review", reason: "assigned_cv_upload_failed", log: [{ upload }] };
    }
    const invalid = [...form.querySelectorAll("input, select, textarea")].filter(field =>
      ApplyDom.visible(field) && !field.checkValidity());
    if (invalid.length) {
      return { status: "needs_review", reason: "required_fields_unanswered: " + invalid.map(field => field.name).join(", "), log: [{ upload }] };
    }
    const gate = await ApplyBridge.heartbeat();
    if (gate.data?.kill_switch) return { status: "stopped", reason: "kill_switch" };
    if (!gate.data?.allow_submit || gate.data.dry_run) {
      return { status: "ready_to_submit", reason: "dry_run_blocks_submit", log: [{ upload }] };
    }
    if (submit.disabled) return { status: "needs_review", reason: "submit_disabled", log: [{ upload }] };
    submit.click();
    const confirmed = await ApplyBridge.confirmSubmission();
    return { status: confirmed ? "applied" : "needs_review",
      reason: confirmed ? "submission_confirmed" : "submission_unconfirmed", log: [{ upload }] };
  }

  function questionPromptFor(el) {
    const bits = [];
    // Indeed often wires aria-labelledby to the real question stem.
    const labelledBy = el.getAttribute("aria-labelledby");
    if (labelledBy) {
      for (const id of labelledBy.split(/\s+/)) {
        const node = document.getElementById(id);
        if (node) bits.push(ApplyDom.textOf(node));
      }
    }
    const root =
      el.closest(
        "fieldset, [role='group'], [data-testid], section, form, li, [class*='question' i], [class*='Question' i]",
      ) || el.parentElement;
    if (root) {
      const legend = root.querySelector(
        "legend, h1, h2, h3, h4, [class*='question' i], [data-testid*='question' i]",
      );
      if (legend) bits.push(ApplyDom.textOf(legend));
      // Prefer a label that is NOT the Yes/No option text.
      const labels = [...root.querySelectorAll("label")].map((l) => ApplyDom.textOf(l));
      const stem = labels.find((t) => t && !/^(yes|no)$/i.test(t) && t.length > 3);
      if (stem) bits.push(stem);
      // Previous sibling text (common Indeed layout)
      let sib = root.previousElementSibling;
      if (sib) bits.push(ApplyDom.textOf(sib).slice(0, 200));
    }
    const ownLabel =
      (el.labels && el.labels[0] && ApplyDom.textOf(el.labels[0])) ||
      el.getAttribute("aria-label") ||
      el.name ||
      "";
    if (ownLabel && !/^(yes|no)$/i.test(ownLabel)) bits.push(ownLabel);
    return bits.filter(Boolean).join(" — ").slice(0, 320);
  }

  function heuristicAnswer(prompt, profile, extras = {}) {
    const p = (prompt || "").toLowerCase();
    const cover = (extras.coverText || "").trim();
    const company = extras.company || "";

    if (/cover letter|coverletter|motivation letter|letter of interest/.test(p)) {
      return cover || null;
    }
    // Indeed cover "Enter text" textarea often has a useless own-label.
    if (/^enter text$/.test((prompt || "").trim().toLowerCase()) && cover) {
      return cover;
    }
    if (/linkedin/.test(p)) {
      return profile.linkedin_url || "";
    }
    if (/github|portfolio|website|personal site|personal url/.test(p)) {
      return profile.portfolio_url || profile.github_url || "";
    }
    if (/email/.test(p)) return profile.email || "";
    if (/phone|mobile|whatsapp/.test(p)) return (profile.phone || "").split("|")[0].trim();
    if (/city|location|current city|where do you live|currently located/.test(p)) {
      return (profile.location || "").replace(/\s*\(.*?\)\s*/g, " ").trim() || "";
    }
    if (
      /desired (pay|salary)|salary expectation|compensation|expected salary|expected annual|total compensation|pay \*/.test(
        p,
      )
    ) {
      if (/annual|year|range|minimum and maximum|min(imum)?\s*(and|&|\/)\s*max/i.test(p)) {
        return profile.expected_salary && /-|to|–/.test(profile.expected_salary)
          ? profile.expected_salary
          : null;
      }
      return profile.expected_salary || null;
    }
    if (/tech stack|technologies|tools? you (use|know)|most familiar with/.test(p)) {
      return (
        (profile.skills || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .slice(0, 12)
          .join(", ") || null
      );
    }
    if (/hear about (this|the) (job|role|position|opportunity)|how did you find/.test(p)) {
      return company ? `Indeed — ${company}` : "Indeed";
    }
    if (/years? of (?:work )?experience|how many years/.test(p)) {
      return String(profile.experience_years || "").replace("+", "");
    }
    if (/authorized|work authori|legally (authorized|eligible)|right to work|iqama|transferable/.test(p)) {
      return profile.work_authorized === false ? "No" : "Yes";
    }
    if (/sponsor|visa|require sponsorship/.test(p)) {
      return profile.needs_sponsorship === true ? "Yes" : "No";
    }
    if (/relocat/.test(p)) {
      return profile.willing_to_relocate === false ? "No" : "Yes";
    }
    if (/notice period/.test(p)) return profile.notice_period || null;
    if (/full[- ]?name|your name/.test(p)) return profile.full_name || "";
    if (/tell us about|describe your|why (are you|do you want)|summary of your experience/.test(p)) {
      return (profile.summary || "").trim() || null;
    }
    return null;
  }

  function savedAnswer(profile, ...labels) {
    const normalize = text => String(text || "").trim().toLowerCase().replace(/^\*\s*/, "").replace(/[:?*\s]+$/, "");
    const questions = labels.map(normalize).filter(Boolean);
    let entries;
    try {
      entries = JSON.parse(profile.qa_json || "[]");
    } catch (_) {
      return null;
    }
    if (!Array.isArray(entries)) return null;
    const entry = entries.find(pair => pair && questions.includes(normalize(pair.q || pair.question)));
    return entry?.a || entry?.answer || null;
  }

  async function ragAnswer(prompt) {
    // Slow MiMo responses used to freeze Apply mid-page (no Continue / no clicks).
    if (Date.now() < ragDisabledUntil) return null;
    try {
      const res = await Promise.race([
        ApplyBridge.api("/api/rag/answer", { question: prompt }, "POST"),
        new Promise((resolve) =>
          setTimeout(() => resolve({ ok: false, error: "rag_client_timeout" }), 55000),
        ),
      ]);
      if (!res || res.error === "rag_client_timeout") {
        ragDisabledUntil = Date.now() + 60000;
        return null;
      }
      const data = res.data || {};
      if (!res.ok || !data.ok) {
        if (/timeout|timed out|Ollama/i.test(String(res.error || data.error || ""))) {
          ragDisabledUntil = Date.now() + 60000;
        }
        return null;
      }
      let a = (data.answer || "").trim();
      if (
        /not in profile|needs review|no information|provided context|not available|leave (this|the) field blank/i.test(
          a,
        )
      ) {
        return null;
      }
      if (a.length > 180) a = a.split(/[.!\n]/)[0].trim();
      return a;
    } catch (_) {
      ragDisabledUntil = Date.now() + 30000;
      return null;
    }
  }

  function setNativeValue(el, value) {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && desc.set) desc.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  function radioOptionLabels(name) {
    return ApplyDom.queryAll(`input[type="radio"][name="${CSS.escape(name)}"]`).map((r) => {
      const lab =
        (r.labels && r.labels[0] && ApplyDom.textOf(r.labels[0])) ||
        r.getAttribute("aria-label") ||
        r.value ||
        "";
      return { el: r, label: lab };
    });
  }

  function clickRadioByValue(name, wantYes) {
    const radios = radioOptionLabels(name);
    if (!radios.length) return { ok: false };
    const target = radios.find(({ label }) => {
      const t = label.toLowerCase().trim();
      return wantYes
        ? t === "yes" || t === "y" || t === "true" || /^yes\b/.test(t)
        : t === "no" || t === "n" || t === "false" || /^no\b/.test(t);
    });
    if (!target) return { ok: false, error: "answer_option_not_found" };
    const el = target.el;
    const label = el.labels && el.labels[0];
    if (label) label.click();
    else el.click();
    el.checked = true;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return { ok: true, value: el.value, label: ApplyDom.textOf(label || el) };
  }

  function clickRadioMatching(name, matcher) {
    const radios = radioOptionLabels(name);
    const hit = radios.find(({ label }) => matcher(label.toLowerCase()));
    if (!hit) return { ok: false };
    const el = hit.el;
    const label = el.labels && el.labels[0];
    if (label) label.click();
    else el.click();
    el.checked = true;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return { ok: true, value: el.value, label: hit.label };
  }

  async function fillSmartApplyFields(profile, extras = {}) {
    const filled = [];
    const seenRadioGroups = new Set();
    const fields = ApplyDom.readForm(document);
    const coverText = (extras.coverText || "").trim();

    for (const f of fields) {
      const el = f.id
        ? document.getElementById(f.id)
        : document.querySelector(`[name="${CSS.escape(f.name)}"]`);
      if (!el || !ApplyDom.visible(el)) continue;

      if (f.type === "radio") {
        if (!f.name || seenRadioGroups.has(f.name)) continue;
        seenRadioGroups.add(f.name);
        const group = ApplyDom.queryAll(`input[type="radio"][name="${CSS.escape(f.name)}"]`);
        const labels = radioOptionLabels(f.name).map((x) => x.label.toLowerCase());
        const isCoverMode = labels.some((t) => /enter text|upload a file|upload/.test(t));
        if (isCoverMode) {
          const picked = clickRadioMatching(f.name, (t) => /enter text|^text$/.test(t));
          filled.push({ group: f.name, kind: "cover_mode", ...picked });
          await sleep(220);
          continue;
        }
        const prompt = `${questionPromptFor(el)} ${f.label || ""}`;
        const checked = group.find((r) => r.checked);
        const checkedLabel =
          (checked &&
            ((checked.labels && checked.labels[0] && ApplyDom.textOf(checked.labels[0])) ||
              checked.getAttribute("aria-label") ||
              checked.value)) ||
          "";
        // Fix wrong sponsorship / felony defaults even if already selected.
        const mustFixSponsor =
          /sponsor|visa/i.test(prompt) &&
          profile.needs_sponsorship === false &&
          /^yes/i.test(checkedLabel);
        if (checked && !mustFixSponsor) {
          filled.push({ group: f.name, status: "already_selected", label: checkedLabel });
          continue;
        }
        const groupLabel = el.closest('[role="radiogroup"]')?.getAttribute("aria-labelledby");
        const groupQuestion = groupLabel && document.getElementById(groupLabel)?.textContent;
        let answer = savedAnswer(profile, groupQuestion, f.label) || heuristicAnswer(prompt, profile, extras);
        if (!answer) answer = await ragAnswer(prompt);
        const decision = /^(yes|no|true|false)[.!]?$/i.exec(String(answer || "").trim());
        if (!decision) {
          filled.push({ group: f.name, status: "unanswered" });
          continue;
        }
        const wantYes = /^(yes|true)$/i.test(decision[1]);
        filled.push({
          group: f.name,
          prompt: prompt.slice(0, 120),
          fixed: !!mustFixSponsor,
          ...clickRadioByValue(f.name, wantYes),
        });
        await sleep(280);
        continue;
      }

      if (["hidden", "file", "password", "checkbox"].includes(f.type)) continue;

      const workable = location.hostname === "apply.workable.com";
      const prompt = workable ? f.label || f.name || "" : `${questionPromptFor(el)} ${f.label || f.name || ""}`;
      const current = (f.value || el.value || "").trim();
      const asksCurrentPay = /current\s+(?:monthly\s+|annual\s+)?(?:salary|pay|ctc|compensation)|(?:salary|pay|ctc|compensation)\s+(?:do you currently|are you currently)/i.test(prompt);
      const monthlySarPay = asksCurrentPay && /\bsar\b/i.test(f.label) && !/annual|yearly/i.test(f.label);
      const recordedAnswer = savedAnswer(profile, f.label,
        monthlySarPay ? "What is your current salary in SAR" : null);
      const [firstName, ...lastNames] = String(profile.full_name || "").trim().split(/\s+/);
      const profileFields = { firstname: firstName, lastname: lastNames.join(" "), summary: profile.summary };
      const knownField = workable && Object.hasOwn(profileFields, f.id) ? profileFields[f.id] : null;
      if (asksCurrentPay && !recordedAnswer) {
        // An expected salary is never an answer to a current salary question.
        continue;
      }
      const isCoverField =
        /cover letter|coverletter|motivation letter/i.test(prompt) ||
        (/^enter text$/i.test((f.label || "").trim()) && coverText);
      const isHearAbout = /hear about (this|the) (job|role|position)/i.test(prompt);
      const isAnnualComp = /annual|total compensation|minimum and maximum/i.test(prompt);
      const isTechStack = /tech stack|most familiar with/i.test(prompt);
      const profileSkills = (profile.skills || "").trim();
      const isAiQuestion = /ai feature|business impact|machine learning|llm/i.test(prompt);
      const shouldOverwrite =
        (knownField && current !== knownField) ||
        (asksCurrentPay && recordedAnswer && current !== String(recordedAnswer)) ||
        (isCoverField && isWeakCoverDraft(current) && !!coverText) ||
        (isHearAbout && isWrongHearAboutAnswer(current)) ||
        (isAnnualComp && /18000|\/\s*month|monthly/i.test(current) && !/-|to|–/.test(current)) ||
        (isAiQuestion &&
          /no information|provided context|not in profile|needs review/i.test(current)) ||
        (isTechStack &&
          profileSkills &&
          (current.length < 60 || /^c#|\.net/i.test(current)) &&
          /node|python|typescript|react/i.test(profileSkills));
      if (current && !shouldOverwrite) continue;

      let answer = knownField || recordedAnswer || heuristicAnswer(prompt, profile, extras);
      // Hard overrides from known Indeed labels even if prompt scrape fails
      if (!answer && /linkedin/i.test(f.label || "")) {
        answer = profile.linkedin_url || "";
      }
      if (!answer && /desired pay|salary|compensation|annual total/i.test(f.label || "")) {
        answer = /annual|range|minimum and maximum/i.test(f.label || "")
          ? null
          : profile.expected_salary || null;
      }
      if (!answer && /tech stack|familiar with/i.test(f.label || "")) {
        answer = (profile.skills || "").split(",").map((s) => s.trim()).filter(Boolean).slice(0, 12).join(", ");
      }
      if (!answer && /ai feature|business impact/i.test(f.label || prompt)) {
        answer = heuristicAnswer("ai feature deployed business impact", profile, extras);
      }
      if (!answer && isCoverField && coverText) answer = coverText;
      if (!answer && !/salary|compensation|notice period|availability to join|nationalit|citizenship/i.test(prompt)) {
        answer = await ragAnswer(prompt || f.label);
      }
      if (!answer) {
        filled.push({ label: (f.label || prompt).slice(0, 80), status: "skipped" });
        continue;
      }
      el.focus();
      setNativeValue(el, answer);
      filled.push({
        label: (f.label || prompt).slice(0, 80),
        answer: String(answer).slice(0, 120),
        ok: true,
        overwritten: !!shouldOverwrite,
      });
      await sleep(280);
    }
    return filled;
  }

  function requiredEmptyCount(acceptedResume = null) {
    const seenRadios = new Set();
    return ApplyDom.queryAll("input, textarea, select").filter((el) => {
      if (!ApplyDom.visible(el) || el === acceptedResume) return false;
      if (el.type === "radio") {
        if (!el.name || seenRadios.has(el.name)) return false;
        seenRadios.add(el.name);
        const group = document.querySelectorAll(
          `input[type="radio"][name="${CSS.escape(el.name)}"]`,
        );
        return ![...group].some((r) => r.checked);
      }
      if (el.required || el.getAttribute("aria-required") === "true") {
        return !(el.value || "").trim();
      }
      const prompt = `${questionPromptFor(el)} ${el.getAttribute("aria-label") || ""}`;
      const labelText =
        (el.labels && el.labels[0] && ApplyDom.textOf(el.labels[0])) || "";
      if (
        (/\*/.test(prompt) || /\*/.test(labelText)) &&
        ["text", "textarea", "email", "tel", "url", ""].includes(el.type || "text")
      ) {
        return !(el.value || "").trim();
      }
      return false;
    }).length;
  }

  async function waitForSmartApplyReady(timeoutMs = 20000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      const buttons = ApplyDom.listButtons();
      const hasContinue = buttons.some((t) =>
        /^(continue|next|submit application|submit your application|send application|apply with indeed)$/i.test(
          t,
        ),
      );
      const hasForm = ApplyDom.queryAll("input, textarea, select").length > 0;
      const hasResumeUi = /resume|upload|curriculum|\.pdf/i.test(
        (document.body?.innerText || "").slice(0, 4000),
      );
      const hasReviewCopy = /review your application|submit your application/i.test(
        (document.body?.innerText || "").slice(0, 4000),
      );
      if (
        hasContinue ||
        hasForm ||
        hasResumeUi ||
        hasReviewCopy ||
        isQuestionsPage() ||
        isResumeSelectionPage() ||
        isReviewOrSubmitPage()
      ) {
        return { ok: true, buttons: buttons.slice(0, 10) };
      }
      await sleep(700);
    }
    return {
      ok: false,
      error: "smartapply_not_ready",
      url: location.href,
      buttons: ApplyDom.listButtons().slice(0, 10),
    };
  }

  async function openIndeedApplyIfNeeded() {
    if (location.hostname.includes("smartapply.indeed.com")) {
      const ready = await waitForSmartApplyReady(18000);
      return { ok: !!ready.ok, already: true, ready };
    }

    // Job page SPA often hydrates Apply CTAs after navigate — retry briefly.
    let last = { ok: false, error: "apply_button_not_found" };
    for (let attempt = 0; attempt < 8; attempt++) {
      const buttons = ApplyDom.listButtons();
      if (
        buttons.some((t) => /^applied$/i.test(t)) ||
        /\byou applied\b|\bapplication submitted\b/i.test(
          (document.body?.innerText || "").slice(0, 2500),
        )
      ) {
        return { ok: false, error: "already_applied", buttons: buttons.slice(0, 12) };
      }
      if (typeof ApplyDom.clickIndeedApply === "function") {
        last = ApplyDom.clickIndeedApply();
      } else {
        const labels = [
          "Apply with Indeed",
          "Indeed Apply",
          "Easily apply",
          "Apply now",
          "Apply",
        ];
        last = { ok: false, error: "apply_button_not_found" };
        for (const label of labels) {
          const hit = ApplyDom.clickText(label);
          if (hit?.ok && !ApplyDom.isCompanySiteApplyText?.(hit.text || "")) {
            last = hit;
            break;
          }
        }
      }
      if (last?.ok) {
        await sleep(1600);
        return last;
      }
      if (last?.error === "company_site_apply_only") {
        return last;
      }
      await sleep(700);
    }
    return last || { ok: false, error: "apply_button_not_found" };
  }

  async function runExternalApply(options = {}) {
    const maxSteps = options.max_steps || 20;
    const jobId = options.job_id || null;
    const log = [];
    let gates = { dry_run: true, kill_switch: false, allow_submit: false };
    const hb = await ApplyBridge.heartbeat();
    gates = { ...gates, ...(hb.data || {}) };
    const profile = await loadProfile();
    const coverMeta = await loadCoverLetter(jobId);
    const fillExtras = {
      coverText: coverMeta.text || "",
      company: String(coverMeta.company || "")
        .replace(/\s+/g, " ")
        .trim(),
      title: coverMeta.title || "",
    };

    // On review page, jump back into editable modules when answers look weak.
    if (isReviewOrSubmitPage()) {
      const bodyText = (document.body?.innerText || "").slice(0, 14000);
      const weakReview =
        /no information|provided context|software engineer,\s*\d+\s*years|willing to relocate|saudi azm|need any type of visa sponsorship[\s\S]{0,80}\byes\b/i.test(
          bodyText,
        );
      if (weakReview) {
        const editLinks = [...ApplyDom.queryAll("a, button")].filter(
          (el) => /^edit$/i.test(ApplyDom.textOf(el)) && ApplyDom.visible(el),
        );
        // Prefer the Questions / Cover letter edit control (usually not the first Contact edit).
        const preferred =
          editLinks.find((el) =>
            /question|cover|employer/i.test(
              ApplyDom.textOf(el.closest("section, article, div") || el.parentElement || el).slice(0, 200),
            ),
          ) || editLinks[1] || editLinks[0];
        if (preferred) preferred.click();
        await sleep(1100);
        log.push({ step: "review_edit", weakReview: true, edits: editLinks.length });
      }
    }

    await ApplyBridge.logEvent("smartapply run", {
      url: location.href,
      job_id: jobId,
      version: VERSION,
      profile_keys: Object.keys(profile || {}).slice(0, 12),
      has_linkedin: !!(profile && profile.linkedin_url),
      has_cover_text: !!fillExtras.coverText,
      cover_chars: fillExtras.coverText.length,
    });

    if (looksLikeAuthWall()) {
      return {
        status: "needs_review",
        reason: "login_or_account_required",
        log,
        state: ApplyDom.pageState(),
      };
    }

    if (location.hostname === "sanadfinance.sa" &&
        location.pathname === "/en/careers/senior-software-engineer") {
      return runSanadApply(jobId, profile, fillExtras.title);
    }

    const onSmartApply = /smartapply\.indeed\.com|indeedapply/i.test(location.href);
    const onIndeedJob = /indeed\.com/i.test(location.hostname) && !onSmartApply;

    if (onSmartApply) {
      const ready = await waitForSmartApplyReady(18000);
      log.push({ step: "ready", ready, url: location.href });
      if (!ready.ok) {
        return {
          status: "needs_review",
          reason: "smartapply_blank_or_loading",
          hint: "Refresh the SmartApply tab, then re-queue apply.",
          log,
          state: ApplyDom.pageState(),
        };
      }
    } else if (onIndeedJob) {
      const opened = await openIndeedApplyIfNeeded();
      log.push({ step: "open", opened, url: location.href });
      if (!opened?.ok) {
        if (opened?.error === "already_applied") {
          return {
            status: "applied",
            reason: "already_applied",
            opened,
            log,
            state: ApplyDom.pageState(),
          };
        }
        const companyOnly = opened?.error === "company_site_apply_only";
        return {
          status: "needs_review",
          reason: companyOnly ? "apply_on_company_site_only" : "apply_button_not_found",
          hint: companyOnly
            ? "Indeed only offers Apply on company site — skipped (no SmartApply)."
            : "Apply CTA not found after wait — page may still be loading or blocked.",
          opened,
          log,
          state: ApplyDom.pageState(),
        };
      }
      await sleep(1200);
      if (!/smartapply\.indeed\.com|indeedapply/i.test(location.href)) {
        // SmartApply almost always opens in a *new* tab — do not fail the job tab.
        // Background SW will wait for that tab and re-run apply there.
        return {
          status: "pending_smartapply_tab",
          reason: "smartapply_opened_in_other_tab",
          opened,
          log,
          state: ApplyDom.pageState(),
        };
      }
    } else if (!options.board) {
      // Careers / Greenhouse / Lever / RemoteOK — do not wait for Indeed SmartApply.
      // Prefer on-page Apply; never treat company-site redirects as success alone.
      const labels = [
        "Apply for this job",
        "Start application",
        "Apply now",
        "Apply",
      ];
      let open = { ok: false };
      for (const label of labels) {
        const button = ApplyDom.queryAll("button, a, [role=button]").find(node =>
          ApplyDom.textOf(node).toLowerCase() === label.toLowerCase() &&
          (node.getAttribute("aria-haspopup") === "dialog" || node.getAttribute("data-bs-toggle") === "modal"));
        if (button) {
          button.click();
          open = { ok: true, text: label };
          break;
        }
      }
      log.push({ step: "careers_open", open, url: location.href });
      await sleep(1400);
      const fields = ApplyDom.queryAll("input, textarea, select").filter((el) =>
        ApplyDom.visible(el),
      ).length;
      if (fields < 2 && !open?.ok) {
        return {
          status: "needs_review",
          reason: "unsupported_careers_ats",
          hint: "This careers site needs a manual apply or site-specific handler.",
          log,
          state: ApplyDom.pageState(),
        };
      }
      // Keep careers attempts short so one Dropbox/Greenhouse page cannot stall the queue.
      options.max_steps = Math.min(maxSteps, 6);
    }

    const stepLimit = options.max_steps || maxSteps;
    let workableResume = null;
    for (let step = 1; step <= stepLimit; step++) {
      const hb2 = await ApplyBridge.heartbeat();
      gates = { ...gates, ...(hb2.data || {}) };
      if (gates.kill_switch) return { status: "stopped", reason: "kill_switch", log };

      if (isResumeSelectionPage()) {
        const resumeStep = await handleResumeSelection(jobId);
        log.push({ step, kind: "resume", resumeStep, url: location.href });
        await ApplyBridge.sendPageState();
        if (!resumeStep.ok && isResumeSelectionPage()) {
          return {
            status: "needs_review",
            reason: "resume_selection_failed",
            hint: "Pick a resume once, then re-queue.",
            log,
            state: ApplyDom.pageState(),
          };
        }
        await sleep(900);
        continue;
      }

      if (location.hostname === "apply.workable.com" && jobId && !workableResume) {
        workableResume = await uploadWorkableResume(jobId, profile, fillExtras.title, log);
        if (!workableResume.filename) return { ...workableResume, log };
      }

      const acceptedResume = workableResume ? workableResumeInput() : null;
      let filled = await fillSmartApplyFields(profile, fillExtras);
      let emptyReq = requiredEmptyCount(acceptedResume);
      if (emptyReq > 0) {
        // Second pass after React re-render
        await sleep(400);
        const filled2 = await fillSmartApplyFields(profile, fillExtras);
        filled = filled.concat(filled2);
        emptyReq = requiredEmptyCount(acceptedResume);
      }

      log.push({
        step,
        kind: isQuestionsPage() ? "questions" : isReviewOrSubmitPage() ? "review" : "form",
        filled,
        emptyReq,
        url: location.href,
        buttons: ApplyDom.listButtons().slice(0, 15),
      });
      await ApplyBridge.sendPageState();

      const submitBtn = findSubmitButton();
      if (workableResume && !workableResumeState(workableResumeInput(), workableResume.filename).accepted) {
        return { status: "needs_review", reason: "assigned_cv_upload_not_confirmed", log };
      }
      // Review page already passed Indeed validation — don't block submit on emptyReq.
      if (submitBtn && (emptyReq === 0 || (onSmartApply && isReviewOrSubmitPage()))) {
        if (!gates.allow_submit || gates.dry_run) {
          return { status: "ready_to_submit", reason: "dry_run_blocks_submit", log };
        }
        try {
          submitBtn.scrollIntoView({ block: "center", behavior: "instant" });
        } catch (_) {}
        await sleep(200);
        const finalGate = await ApplyBridge.heartbeat();
        if (!finalGate.data?.allow_submit) return { status: "stopped", reason: "submit_gate_closed", log };
        if (workableResume && !workableResumeState(workableResumeInput(), workableResume.filename).accepted) {
          return { status: "needs_review", reason: "assigned_cv_upload_not_confirmed", log };
        }
        submitBtn.click();
        const confirmed = await ApplyBridge.confirmSubmission();
        return { status: confirmed ? "applied" : "needs_review",
          reason: confirmed ? "submission_confirmed" : "submission_unconfirmed", log, url: location.href };
      }

      if (emptyReq > 0) {
        // One more aggressive fill before Continue
        await fillSmartApplyFields(profile, fillExtras);
        emptyReq = requiredEmptyCount(acceptedResume);
        log.push({ step, kind: "refill", emptyReq });
      }

      const cont = clickContinueLike();
      log.push({ step, continue: cont, emptyReq });
      if (cont.ok) {
        await sleep(1200 + Math.random() * 500);
        continue;
      }

      // Continue still disabled — wait for SPA validation, refill, retry
      await sleep(1000);
      await fillSmartApplyFields(profile, fillExtras);
      emptyReq = requiredEmptyCount(acceptedResume);
      if (clickContinueLike().ok) {
        await sleep(1200);
        continue;
      }

      if (step >= 2 && emptyReq > 0) {
        return {
          status: "needs_review",
          reason: "required_fields_unanswered",
          emptyReq,
          log,
          state: ApplyDom.pageState(),
        };
      }

      if (step >= 3 && cont.error === "continue_disabled") {
        return {
          status: "needs_review",
          reason: "continue_disabled",
          emptyReq,
          log,
          state: ApplyDom.pageState(),
        };
      }
    }

    return {
      status: "needs_review",
      reason: "max_steps",
      log,
      state: ApplyDom.pageState(),
    };
  }

  async function runIndeedApply(options = {}) {
    return runExternalApply(options);
  }

  global.ApplyExternal = { uploadResumeFromApi, runExternalApply, runIndeedApply, version: VERSION };
})(self);
