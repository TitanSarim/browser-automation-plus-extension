async function load() {
  const api = document.getElementById("api");
  const dry = document.getElementById("dry");
  const kill = document.getElementById("kill");
  const out = document.getElementById("out");
  try {
    const res = await fetch("http://127.0.0.1:8030/api/agent/status");
    const data = await res.json();
    api.textContent = res.ok ? "up" : "down";
    api.className = `pill ${res.ok ? "ok" : "bad"}`;
    dry.textContent = data.dry_run ? "ON" : "OFF";
    dry.className = `pill ${data.dry_run ? "ok" : "bad"}`;
    kill.textContent = data.kill_switch ? "ON" : "off";
    kill.className = `pill ${data.kill_switch ? "bad" : "ok"}`;
    out.textContent = JSON.stringify(
      {
        connected: data.extension_connected,
        last_seen: data.last_seen,
        page: data.last_page,
      },
      null,
      2,
    );
  } catch (err) {
    api.textContent = "down";
    api.className = "pill bad";
    out.textContent = String(err);
  }
}

document.getElementById("refresh").addEventListener("click", load);
document.getElementById("reloadTabs").addEventListener("click", async () => {
  const out = document.getElementById("out");
  out.textContent = "Reloading agent tabs…";
  try {
    const res = await chrome.runtime.sendMessage({ type: "reload_agent_tabs" });
    out.textContent = res?.ok
      ? "Tabs reloaded. Clear the LinkedIn console — tick spam should be gone."
      : String(res?.error || "reload failed");
  } catch (err) {
    out.textContent = String(err);
  }
});
load();
