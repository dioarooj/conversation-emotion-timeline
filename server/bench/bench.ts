// Throughput and latency of the API on a study of 1,000 DailyDialog conversations.
//   npm run server:bench            (writes server/results/bench.json)
// Starts the server in this process on a temporary SQLite file and drives it
// over real HTTP with autocannon. Numbers depend on the machine.
import autocannon from "autocannon";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { cpus, tmpdir } from "node:os";
import { join } from "node:path";
import { performance } from "node:perf_hooks";
import { buildApp } from "../src/app";
import { openDb } from "../src/db";
import { dailyDialogSessions, ensurePredictions } from "../src/seed";

const sessions = dailyDialogSessions(await ensurePredictions());
const db = openDb(join(mkdtempSync(join(tmpdir(), "cet-")), "bench.db"));
const app = buildApp({ db });
const url = await app.listen({ port: 0, host: "127.0.0.1" });

// 1) ingest: POST every conversation once, one request at a time
let t0 = performance.now();
for (const s of sessions) {
  const r = await fetch(`${url}/api/sessions`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(s) });
  if (r.status !== 201) throw new Error(`ingest failed: ${r.status}`);
}
const ingestMs = performance.now() - t0;

async function hit(path: string, connections: number, extra: Partial<autocannon.Options> = {}) {
  const r = await autocannon({ url: url + path, connections, duration: 5, ...extra });
  return { path, connections, rps: Math.round(r.requests.average), p50_ms: r.latency.p50, p97_5_ms: r.latency.p97_5,
    p99_ms: r.latency.p99, errors: r.errors + r.non2xx };
}

const post = JSON.stringify({ ...sessions[0], study: "bench-writes" });
const results = [
  await hit("/api/sessions/500", 10),
  await hit("/api/sessions?study=dailydialog-test&participant=dialog-42", 10),
  await hit("/api/sessions", 10, { method: "POST", body: post, headers: { "content-type": "application/json" } }),
  await hit("/api/studies/dailydialog-test/summary", 10),
  await hit("/api/studies/dailydialog-test/dynamics", 4),
  await hit("/api/studies/dailydialog-test/export.csv", 4),
];
t0 = performance.now();
const dyn = (await (await fetch(`${url}/api/studies/dailydialog-test/dynamics`)).json()) as { contagion: unknown };
const dynMs = performance.now() - t0;
await app.close();

const out = {
  machine: `${cpus().length} vCPUs (${cpus()[0]?.model ?? "unknown"}), Node ${process.version}, SQLite file database, single process`,
  study: { sessions: sessions.length, turns: sessions.reduce((n, s) => n + s.turns.length, 0) },
  ingest: { sessions_per_s: Math.round(sessions.length / (ingestMs / 1000)), total_s: +(ingestMs / 1000).toFixed(2) },
  dynamics_single_request_ms: +dynMs.toFixed(1),
  pooled_contagion: dyn.contagion,
  endpoints: results,
};
mkdirSync(new URL("../results/", import.meta.url), { recursive: true });
writeFileSync(new URL("../results/bench.json", import.meta.url), JSON.stringify(out, null, 1));
console.log(JSON.stringify(out, null, 1));
