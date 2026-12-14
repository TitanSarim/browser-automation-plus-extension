const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

function fixture({ title = "Job", modalOpener = false, label = "Apply", disabled = false, board = "bayt" } = {}) {
  let clicked = false;
  const cta = {
    textContent: label,
    disabled,
    getAttribute(name) { return modalOpener && name === "aria-haspopup" ? "dialog" : null; },
    click() { clicked = true; },
  };
  const context = {
    document: { title, body: { innerText: "" }, querySelector: () => null },
    setTimeout: fn => fn(),
    ApplyBridge: { heartbeat: async () => ({ data: { dry_run: true } }) },
    ApplyDom: {
      textOf: element => element.textContent,
      queryAll: selector => selector.startsWith("dialog")
        ? (clicked ? [{ innerText: "Application", querySelector: () => ({}) }] : [])
        : [cta],
    },
    ApplyExternal: { runExternalApply: async () => ({ status: "ready_to_submit" }) },
  };
  context.self = context;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../content/board_sites.js"), "utf8"), context);
  return { run: () => context.ApplyBoard.runBoardApply({ board }), clicked: () => clicked };
}

test("board dry run does not click an unclassified Apply control", async () => {
  const board = fixture();
  assert.equal((await board.run()).reason, "apply_may_submit_without_review");
  assert.equal(board.clicked(), false);
});

test("board dry run opens a verified application dialog", async () => {
  const board = fixture({ modalOpener: true });
  assert.equal((await board.run()).status, "ready_to_submit");
  assert.equal(board.clicked(), true);
});

test("verification screens are reported without clicking", async () => {
  const board = fixture({ title: "Just a moment..." });
  assert.equal((await board.run()).reason, "platform_verification_required");
  assert.equal(board.clicked(), false);
});

test("Arabic Apply is recognized and is still protected by the same no-submit gate", async () => {
  const board = fixture({ label: "قدّم" });
  assert.equal((await board.run()).reason, "apply_may_submit_without_review");
  assert.equal(board.clicked(), false);
});

test("Naukrigulf Arabic Easy Apply requires a separate review form", async () => {
  const board = fixture({ board: "naukrigulf", label: "التقديم السهل" });
  assert.equal((await board.run()).reason, "apply_may_submit_without_review");
  assert.equal(board.clicked(), false);
});

test("an existing Applied indicator prevents a duplicate", async () => {
  const board = fixture({ label: "Applied", disabled: true });
  const result = await board.run();
  assert.equal(result.reason, "already_applied");
  assert.equal(board.clicked(), false);
});
