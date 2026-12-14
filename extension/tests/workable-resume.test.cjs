const test = require("node:test");
const assert = require("node:assert/strict");
const { File } = require("node:buffer");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function form({ acceptDrop = true, dryRun = false, verify = false } = {}) {
  const actions = [];
  let acceptedFilename;
  const field = {
    innerText: "Resume or drag and drop here",
    querySelector: () => null,
    querySelectorAll: () => [],
    dispatchEvent(event) {
      const file = event.dataTransfer.files[0];
      actions.push(["drop", file.name]);
      if (acceptDrop) acceptedFilename = file.name;
      field.innerText = acceptDrop ? file.name.replace("Developer", "Devel oper") : file.name + "\nFile is too big";
    },
  };
  const resume = {
    required: true, type: "file", parentElement: { parentElement: field }, value: "",
    dispatchEvent(event) {
      if (event.type !== "change") return;
      actions.push(["change", this.files[0].name]);
      field.innerText = this.files[0].name + "\nFile is too big\nDrag and drop here";
    },
  };
  const submit = {
    textContent: "Submit application", getAttribute: () => null,
    click() { actions.push(["submit"]); },
  };
  const document = {
    title: verify ? "Security verification" : "Senior Backend Developer",
    body: { innerText: "Submit application" },
    querySelector: () => null,
    querySelectorAll: selector => selector === 'input[type="file"]' ? [resume] : [],
  };
  const ctx = {
    document, File, Event, atob,
    setTimeout: fn => fn(),
    DragEvent: class { constructor(type, options) { Object.assign(this, { type }, options); } },
    DataTransfer: class {
      constructor() {
        this.files = [];
        this.items = { add: file => this.files.push(file) };
      }
    },
    location: { hostname: "apply.workable.com", href: "https://apply.workable.com/acme/j/1/apply" },
    ApplyBridge: {
      heartbeat: async () => ({ data: { dry_run: dryRun, allow_submit: !dryRun } }),
      api: async url => ({ data: url.endsWith("/profile")
        ? { full_name: "Muhammad Sarim" }
        : { title: "Senior Backend Developer" } }),
      sendRuntime: async () => ({ ok: true, base64: "JVBERi0=", filename: "resume-128.pdf" }),
      logEvent: async () => {}, sendPageState: async () => {},
      confirmSubmission: async () => true,
    },
    ApplyDom: {
      visible: () => true,
      readForm: () => [],
      listButtons: () => ["Submit application"],
      textOf: element => element.textContent,
      queryAll: selector => selector === "input, textarea, select"
        ? [resume, { type: "text", required: true, value: "filled" }]
        : selector === "button" ? [submit]
        : selector === "a[href]" && acceptedFilename
          ? [{ getAttribute: name => name === "aria-label" ? `view ${acceptedFilename}` : null }]
          : [],
    },
  };
  ctx.self = ctx;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../content/external_apply.js"), "utf8"), ctx);
  return { actions, run: () => ctx.ApplyExternal.runExternalApply({ job_id: 128 }) };
}

test("Workable retries the rejected PDF through its drop area and verifies it before submitting", async () => {
  const fixture = form();
  assert.equal((await fixture.run()).status, "applied");
  const filename = "Muhammad_Sarim_Senior_Backend_Developer.pdf";
  assert.deepEqual(fixture.actions, [["change", filename], ["drop", filename], ["submit"]]);
});

test("Workable stops after two rejections and never touches Submit", async () => {
  const fixture = form({ acceptDrop: false });
  assert.match((await fixture.run()).reason, /^resume_rejected_by_workable/);
  assert.deepEqual(fixture.actions.map(([action]) => action), ["change", "drop"]);
});

test("Workable dry run retries attachment but leaves Submit untouched", async () => {
  const fixture = form({ dryRun: true });
  assert.equal((await fixture.run()).status, "ready_to_submit");
  assert.deepEqual(fixture.actions.map(([action]) => action), ["change", "drop"]);
});

test("Workable verification wall prevents attachment attempts", async () => {
  const fixture = form({ verify: true });
  assert.equal((await fixture.run()).reason, "platform_verification_required");
  assert.deepEqual(fixture.actions, []);
});
