/** LinkedIn Easy Apply dry-run step machine (DOM only). */
(function (global) {
  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function modalRoot() {
    const native = [...document.querySelectorAll("dialog[open]")].find(
      dialog => {
        const labelId = dialog.getAttribute("aria-labelledby");
        const label = labelId && dialog.querySelector(`#${CSS.escape(labelId)}`);
        const headings = [...dialog.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")];
        if (label) headings.unshift(label);
        const applicationHeading = headings.some(heading => /^apply to\b/i.test(ApplyDom.textOf(heading)));
        // A native dialog's shell can be transitioning while its controls are already visible.
        return applicationHeading && (ApplyDom.visible(dialog) ||
          ApplyDom.listButtons(dialog).some(text => isNextLabel(text) || isSubmitLabel(text)));
      },
    );
    if (native) return native;
    return (
      document.querySelector(".jobs-easy-apply-modal") ||
      document.querySelector(".jobs-easy-apply-content") ||
      document.querySelector('[data-test-modal]') ||
      document.querySelector(".artdeco-modal.jobs-easy-apply-modal") ||
      document.querySelector('[role="dialog"]') ||
      null
    );
  }

  function jobDetailRoot() {
    return (
      document.querySelector(".jobs-details") ||
      document.querySelector(".job-view-layout") ||
      document.querySelector(".jobs-search__job-details") ||
      document.querySelector(".scaffold-layout__detail") ||
      document.body
    );
  }

  function isSubmitLabel(text) {
    const t = (text || "").trim();
    return /^submit application$/i.test(t) || /^submit$/i.test(t);
  }

  function isNextLabel(text) {
    const t = (text || "").trim();
    return /^(next|continue|review)$/i.test(t) || /^review your application$/i.test(t);
  }

  function clickEasyApply() {
    const root = jobDetailRoot();
    const buttons = [
      ...root.querySelectorAll("button"),
      ...root.querySelectorAll('[role="button"]'),
    ].filter((el) => ApplyDom.visible(el));

    // Prefer exact "Easy Apply" in the detail pane, not job-card snippets.
    let el = buttons.find((b) => /^easy apply$/i.test(ApplyDom.textOf(b)));
    if (!el) {
      el = buttons.find((b) => /easy apply/i.test(ApplyDom.textOf(b)) && ApplyDom.textOf(b).length < 40);
    }
    if (!el) {
      // fallback global
      return ApplyDom.clickText("Easy Apply");
    }
    el.click();
    return { ok: true, text: ApplyDom.textOf(el) };
  }

  async function answerFor(label) {
    let timer;
    const res = await Promise.race([
      ApplyBridge.api("/api/rag/answer", { question: label }, "POST"),
      new Promise(resolve => { timer = setTimeout(() => resolve(null), 20000); }),
    ]).finally(() => clearTimeout(timer));
    if (!res) return null;
    const data = res.data || {};
    if (!res.ok || !data.ok) return null;
    let a = (data.answer || "").trim();
    if (/not in profile|needs review/i.test(a)) return null;
    if (a.length > 120) a = a.split(/[.!\n]/)[0].trim();
    return a;
  }

  async function fillEmptyFields(root, gates) {
    const filled = [];
    const phoneField = root.querySelector('input[type="tel"]');
    const countryField = [...root.querySelectorAll("select")].find(
      select => /phone country code/i.test(select.labels?.[0]?.textContent || select.getAttribute("aria-label") || ""),
    );
    if (phoneField && countryField) {
      const match = phoneField.value.trim().match(/^\+([0-9][0-9\s()-]+)/);
      if (match) {
        const digits = match[1].replace(/\D/g, "");
        const options = [...countryField.options].map(option => ({
          option, prefix: option.text.match(/\(\+(\d+)\)/)?.[1],
        })).filter(item => item.prefix && digits.startsWith(item.prefix));
        const maxLength = Math.max(0, ...options.map(item => item.prefix.length));
        const matches = options.filter(item => item.prefix.length === maxLength);
        const selected = matches.find(item => item.option.selected) || (matches.length === 1 ? matches[0] : null);
        if (!selected || !countryField.id || !phoneField.id) {
          return [{ label: "Phone country code", status: "phone_country_code_unverified" }];
        }
        ApplyDom.fill("#" + CSS.escape(countryField.id), selected.option.value);
        ApplyDom.fill("#" + CSS.escape(phoneField.id), digits.slice(selected.prefix.length));
      }
    }
    const fields = ApplyDom.readForm(root || document);
    for (const f of fields) {
      if (gates.kill_switch) break;
      if (["hidden", "file", "checkbox", "radio"].includes(f.type)) continue;
      if (!f.required && /(?:city|location|photo)/i.test(f.label || "")) continue;
      // skip LinkedIn global search box
      if (/i'm looking for|search/i.test(f.label || "")) continue;
      if ((f.value || "").trim()) continue;
      const answer = await answerFor(f.label || f.name || f.id);
      if (!answer) {
        filled.push({ label: f.label, status: f.required ? "missing_required_answer" : "skipped" });
        continue;
      }
      const sel = f.id ? `#${CSS.escape(f.id)}` : f.label;
      const result = ApplyDom.fill(sel, answer);
      filled.push({ label: f.label, ...result, status: !result.ok && f.required ? "missing_required_answer" : undefined });
      await sleep(350 + Math.random() * 400);
    }
    const groups = new Map();
    for (const radio of root.querySelectorAll('input[type="radio"]')) {
      if (!radio.name) continue;
      if (!groups.has(radio.name)) groups.set(radio.name, []);
      groups.get(radio.name).push(radio);
    }
    for (const radios of groups.values()) {
      if (radios.some(r => r.checked)) continue;
      const group = radios[0].closest("fieldset, [role='group'], .jobs-easy-apply-form-section__grouping");
      const question = group?.querySelector("legend, [class*='label']")?.textContent || group?.innerText;
      if (!question) continue;
      const labels = radios.map(r => r.labels?.[0]?.innerText?.trim() || r.value);
      const answer = await answerFor(`${question} Choose exactly one: ${labels.join(" | ")}`);
      const index = labels.findIndex(label => label.toLowerCase() === answer?.toLowerCase());
      if (index >= 0) radios[index].click();
      else filled.push({ label: question, status: "missing_answer" });
    }
    return filled;
  }

  async function runEasyApply(options = {}) {
    const maxSteps = options.max_steps || 8;
    const log = [];
    let uploaded = false;
    let previousState = "";
    let repeats = 0;
    let gates = { dry_run: true, kill_switch: false, allow_submit: false };

    const hb = await ApplyBridge.heartbeat();
    gates = { ...gates, ...(hb.data || {}) };

    if (gates.kill_switch) {
      return { status: "stopped", reason: "kill_switch", log };
    }

    let modal = modalRoot();
    if (!modal) {
      const clicked = clickEasyApply();
      log.push({ step: "open", clicked });
      for (let attempt = 0; attempt < 20 && !modal; attempt++) {
        await sleep(400);
        modal = modalRoot();
      }
    }

    if (!modal) {
      return {
        status: "needs_review",
        reason: "easy_apply_modal_not_found",
        log,
        state: ApplyDom.pageState(),
        hint: "LinkedIn did not expose a recognized Easy Apply dialog after opening the job.",
      };
    }

    for (let step = 1; step <= maxSteps; step++) {
      const hb2 = await ApplyBridge.heartbeat();
      gates = { ...gates, ...(hb2.data || {}) };
      if (gates.kill_switch) {
        return { status: "stopped", reason: "kill_switch", log };
      }

      // LinkedIn can expose the dialog shell before rendering the actual page.
      modal = null;
      for (let attempt = 0; attempt < 25; attempt++) {
        const candidate = modalRoot();
        if (candidate && ApplyDom.listButtons(candidate).some(t => isNextLabel(t) || isSubmitLabel(t))) {
          modal = candidate;
          break;
        }
        await sleep(400);
      }
      if (!modal) return { status: "needs_review", reason: "application_step_not_loaded", log };
      const uploadButton = [...modal.querySelectorAll("button, label, [role=button]")].find(
        el => /^upload (?:a |your )?(?:new )?(?:resume|cv)$/i.test(ApplyDom.textOf(el)),
      );
      if (!uploaded && options.job_id && (uploadButton || modal.querySelector('input[type="file"]'))) {
        const input = modal.querySelector('input[type="file"]')
          || (uploadButton?.htmlFor ? document.getElementById(uploadButton.htmlFor) : null)
          || (uploadButton && document.querySelectorAll('input[type="file"]').length === 1
            ? document.querySelector('input[type="file"]') : null);
        const upload = input
          ? await ApplyExternal.uploadResumeFromApi(options.job_id, input)
          : await ApplyBridge.sendRuntime({ type: "linkedin_resume_picker", job_id: options.job_id });
        log.push({ step, upload });
        if (!upload?.ok) return {
          status: "needs_review", reason: "assigned_cv_upload_failed: " + (upload?.error || "no_response"), log,
        };
        for (let attempt = 0; attempt < 20 && !uploaded; attempt++) {
          await sleep(500);
          uploaded = Boolean(modalRoot()?.innerText.includes(upload.filename));
        }
        if (!uploaded) return { status: "needs_review", reason: "assigned_cv_upload_not_confirmed", log };
        modal = modalRoot() || modal;
        const assignedOption = [...modal.querySelectorAll('input[type="radio"]')].find(
          input => [...(input.labels || [])].some(label => label.innerText.includes(upload.filename)),
        );
        if (assignedOption && !assignedOption.checked) assignedOption.click();
      }
      const filled = await fillEmptyFields(modal, gates);
      const missing = filled.filter(field => field.status === "missing_required_answer" || field.status === "missing_answer");
      if (missing.length) {
        return { status: "needs_review", reason: "missing_answers: " + missing.map(field => field.label).join(", "), log };
      }
      if (filled.some(field => field.status === "phone_country_code_unverified")) {
        return { status: "needs_review", reason: "phone_country_code_unverified", log };
      }
      const signature = modal.innerText + JSON.stringify(ApplyDom.readForm(modal));
      repeats = signature === previousState ? repeats + 1 : 0;
      previousState = signature;
      if (repeats >= 2) return { status: "needs_review", reason: "form_not_advancing", log };
      const buttons = ApplyDom.listButtons(modal);
      log.push({ step, filled, buttons });
      await ApplyBridge.logEvent("linkedin_apply_step", { job_id: options.job_id, step, buttons });
      await ApplyBridge.sendPageState();

      const submitBtn = buttons.find(isSubmitLabel);
      if (submitBtn) {
        if (options.job_id && !modal.innerText.includes("resume-" + options.job_id + ".pdf")) {
          return { status: "needs_review", reason: "assigned_cv_not_verified", log };
        }
        if (!gates.allow_submit || gates.dry_run) {
          log.push({ step, action: "dry_run_stop_before_submit", button: submitBtn });
          await ApplyBridge.logEvent("easy_apply dry-run ready_to_submit", { step, button: submitBtn });
          return {
            status: "ready_to_submit",
            reason: "dry_run_blocks_submit",
            log,
            state: ApplyDom.pageState(),
          };
        }
        const finalGate = await ApplyBridge.heartbeat();
        if (!finalGate.data?.allow_submit) return { status: "stopped", reason: "submit_gate_closed", log };
        const button = [...modal.querySelectorAll("button")].find(el => ApplyDom.textOf(el) === submitBtn);
        if (!button || button.disabled) return { status: "needs_review", reason: "submit_disabled", log };
        button.click();
        const confirmed = await ApplyBridge.confirmSubmission();
        return { status: confirmed ? "applied" : "needs_review",
          reason: confirmed ? "submission_confirmed" : "submission_unconfirmed", log };
      }

      const nextBtn =
        buttons.find(isNextLabel) || buttons.find((b) => /next|continue|review/i.test(b));
      if (nextBtn) {
        const button = [...modal.querySelectorAll("button")].find(el => ApplyDom.textOf(el) === nextBtn);
        if (!button || button.disabled) return { status: "needs_review", reason: "next_disabled", log };
        button.click();
        await sleep(900 + Math.random() * 500);
        continue;
      }

      return {
        status: "needs_review",
        reason: "no_next_or_submit",
        log,
        state: ApplyDom.pageState(),
      };
    }

    return { status: "needs_review", reason: "max_steps", log, state: ApplyDom.pageState() };
  }

  global.ApplyEasy = { runEasyApply, modalRoot, clickEasyApply };
})(self);
