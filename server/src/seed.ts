// Load the DailyDialog test predictions (research/data) into a study database:
// one session per conversation, speakers A and B taking turns.
//   npx tsx server/src/seed.ts study.db
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { LABELS } from "../../src/analysis";
import { insertSession, openDb, type Db, type SessionIn } from "./db";

// Same file and source as research/validate.py: the browser model's predictions on the
// DailyDialog test set, published in the emotion-in-dialogue repository.
const URL_PRED =
  "https://raw.githubusercontent.com/dioarooj/emotion-in-dialogue/main/results/predictions/onnx-q8_ctx2_test-dailydialog.csv";
export const PREDICTIONS = new URL("../../research/data/predictions_dailydialog_test.csv", import.meta.url).pathname;

export async function ensurePredictions(path = PREDICTIONS): Promise<string> {
  if (!existsSync(path)) {
    const r = await fetch(URL_PRED);
    if (!r.ok) throw new Error(`download failed: ${r.status}`);
    mkdirSync(new URL(".", `file://${path}`).pathname, { recursive: true });
    writeFileSync(path, await r.text());
  }
  return path;
}

// Minimal CSV reader for the predictions file (quoted fields, doubled quotes).
export function readCsv(path: string): Record<string, string>[] {
  const src = readFileSync(path, "utf8");
  const rows: string[][] = [];
  let row: string[] = [], cell = "", inQ = false;
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (inQ) {
      if (c === '"' && src[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') inQ = false;
      else cell += c;
    } else if (c === '"') inQ = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (c !== "\r") cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const [head, ...body] = rows;
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}

export function dailyDialogSessions(path: string, study = "dailydialog-test"): SessionIn[] {
  const byDialog = new Map<string, Record<string, string>[]>();
  for (const r of readCsv(path)) byDialog.set(r.dialog_id, [...(byDialog.get(r.dialog_id) ?? []), r]);
  return [...byDialog.entries()].map(([id, rows]) => ({
    study,
    participant: `dialog-${id}`,
    turns: rows
      .sort((a, b) => Number(a.turn) - Number(b.turn))
      .map((r) => ({
        speaker: Number(r.turn) % 2 === 0 ? "A" : "B",
        text: r.text,
        scores: Object.fromEntries(LABELS.map((l) => [l, Number(r[`p_${l}`])])),
      })),
  }));
}

export function seed(db: Db, path: string) {
  const sessions = dailyDialogSessions(path);
  for (const s of sessions) insertSession(db, s);
  return sessions.length;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const db = openDb(process.argv[2] ?? "study.db");
  const n = seed(db, await ensurePredictions());
  console.log(`stored ${n} sessions`);
}
