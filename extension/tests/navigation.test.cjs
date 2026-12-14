const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const vm = require("node:vm");

const baytUrl = "https://www.bayt.com/en/jobs/software-developer-5501535/";
const indeedUrl = "https://ae.indeed.com/viewjob?jk=example";

function navigator(destination, tabs) {
  const acknowledgements = [];
  const updates = [];
  const event = { addListener() {} };
  const context = {
    URL, console, setInterval() {}, setTimeout: callback => callback(),
    fetch: async (_url, options) => {
      if (options.method === "POST") acknowledgements.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({}) };
    },
    chrome: {
      runtime: { onMessage: event, onInstalled: event },
      alarms: { create() {}, onAlarm: event },
      storage: { session: { get: async () => ({ workerTabId: 1 }), set: async () => {} } },
      tabs: { get: async () => tabs.shift(), update: async (_id, options) => {
        updates.push(options);
        return { id: 1 };
      } },
    },
  };
  vm.runInNewContext(readFileSync(join(__dirname, "../background.js"), "utf8"), context);
  return { acknowledgements, updates, navigate: () => context.dispatchCommand({
    id: 42, action: "navigate", payload: { url: destination, job_id: 51 },
  }) };
}

test("a pending Bayt navigation ignores the previous Indeed challenge title", async () => {
  const previous = { id: 1, status: "complete", url: indeedUrl, title: "Just a moment..." };
  const bayt = { id: 1, status: "complete", url: baytUrl, title: "Software Developer - Bayt.com" };
  const browser = navigator(baytUrl, [previous, { ...previous, pendingUrl: baytUrl }, bayt, bayt]);
  await browser.navigate();
  assert.equal(browser.acknowledgements[0].result.url, baytUrl);
});

test("a challenge on the requested page still stops navigation", async () => {
  const challenge = { id: 1, status: "complete", url: indeedUrl, title: "Just a moment..." };
  const browser = navigator(indeedUrl, [challenge, challenge]);
  await assert.rejects(browser.navigate(), /platform_verification_required/);
  assert.equal(browser.acknowledgements.length, 0);
});

test("an already-open Indeed job is focused without refreshing it", async () => {
  const tab = { id: 1, status: "complete", url: `${indeedUrl}&from=search`, title: "Software Developer - Indeed" };
  const browser = navigator(indeedUrl, [tab, tab, tab]);
  await browser.navigate();
  assert.equal(browser.updates.length, 1);
  assert.equal(browser.updates[0].url, undefined);
  assert.equal(browser.updates[0].active, true);
  assert.equal(browser.acknowledgements[0].result.url, tab.url);
});
