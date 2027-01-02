// GitHub's own timer can be hours late (2027-01-02: four). When no daily batch has started by 09:30 UTC (10:30 WAT), this starts it, once a day.
// To pause the batch, switch the workflow "Daily Shorts" off on GitHub: that stops this too. Needs GITHUB_DISPATCH_TOKEN (Actions: read and write).
const API = "https://api.github.com/repos/samsec-studio/clipchannel/actions/workflows/daily_shorts.yml", FILE = "state/kick.json";
export async function kick(env, now) {
  const key = String(env.GITHUB_DISPATCH_TOKEN || "").match(/(?:github_pat|gh[a-z])_\w+/)?.[0], at = new Date(now), minute = at.getUTCHours() * 60 + at.getUTCMinutes(), day = at.toISOString().slice(0, 10);
  if (!key || minute < 570 || minute >= 900) return "not now";
  const seen = await env.VAULT.get(FILE); if (seen && (await seen.json()).day === day) return "done today";
  const head = { Authorization: `Bearer ${key}`, Accept: "application/vnd.github+json", "User-Agent": "clip-engine" };
  const got = await fetch(`${API}/runs?per_page=5`, { headers: head }); if (!got.ok) return `GitHub said ${got.status}`;
  const ran = (await got.json()).workflow_runs.some((r) => r.created_at.startsWith(day) && r.created_at.slice(11, 16) >= "08:00" && r.conclusion !== "cancelled" && r.conclusion !== "failure");
  if (!ran) { const sent = await fetch(`${API}/dispatches`, { method: "POST", headers: { ...head, "Content-Type": "application/json" }, body: JSON.stringify({ ref: "main" }) }); if (!sent.ok) return `GitHub said ${sent.status}`; }
  await env.VAULT.put(FILE, JSON.stringify({ day })); return ran ? "it runs" : "started";
}
