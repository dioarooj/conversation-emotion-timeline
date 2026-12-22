// Data access: one SQLite file (node:sqlite, no native add-on), plain parameterised SQL.
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { LABELS } from "../../src/analysis";
import { valenceOf } from "../../src/dynamics";
import type { Score } from "../../src/model/types";

export type TurnIn = { speaker: string; time?: string; text?: string; scores: Record<string, number> };
export type SessionIn = {
  study: string;
  participant: string;
  condition?: string;
  label?: string;
  storeText?: boolean;
  turns: TurnIn[];
};
export type TurnRow = {
  idx: number; speaker: string; time: string | null; text: string | null; top_label: string;
  valence: number; scores: Score[];
};

const P = LABELS.map((l) => `p_${l}`);

export function openDb(path = ":memory:") {
  const db = new DatabaseSync(path);
  db.exec("PRAGMA foreign_keys = ON; PRAGMA journal_mode = WAL;");
  db.exec(readFileSync(new URL("./schema.sql", import.meta.url), "utf8"));
  return db;
}
export type Db = ReturnType<typeof openDb>;

const toScores = (row: Record<string, unknown>): Score[] =>
  LABELS.map((l) => ({ label: l, score: Number(row[`p_${l}`]) }));

export function insertSession(db: Db, s: SessionIn): number {
  const insS = db.prepare(
    "INSERT INTO sessions (study, participant, condition, label, n_turns) VALUES (?, ?, ?, ?, ?) RETURNING id",
  );
  const insT = db.prepare(
    `INSERT INTO turns (session_id, idx, speaker, time, text, top_label, ${P.join(", ")}, valence)
     VALUES (${Array(6 + P.length + 1).fill("?").join(", ")})`,
  );
  db.exec("BEGIN");
  try {
    const { id } = insS.get(s.study, s.participant, s.condition ?? null, s.label ?? null, s.turns.length) as {
      id: number;
    };
    s.turns.forEach((t, i) => {
      const scores = LABELS.map((l) => ({ label: l, score: t.scores[l] ?? 0 }));
      const top = scores.reduce((a, b) => (b.score > a.score ? b : a)).label;
      insT.run(id, i, t.speaker, t.time ?? null, s.storeText ? (t.text ?? null) : null, top,
        ...scores.map((x) => x.score), valenceOf(scores));
    });
    db.exec("COMMIT");
    return Number(id);
  } catch (e) {
    db.exec("ROLLBACK");
    throw e;
  }
}

export function listSessions(db: Db, study: string, participant?: string, condition?: string) {
  return db
    .prepare(
      `SELECT id, study, participant, condition, label, created_at, n_turns FROM sessions
       WHERE study = ? AND (? IS NULL OR participant = ?) AND (? IS NULL OR condition = ?)
       ORDER BY id`,
    )
    .all(study, participant ?? null, participant ?? null, condition ?? null, condition ?? null);
}

export function getSession(db: Db, id: number) {
  const s = db.prepare("SELECT * FROM sessions WHERE id = ?").get(id);
  if (!s) return null;
  const turns = db
    .prepare(`SELECT idx, speaker, time, text, top_label, valence, ${P.join(", ")} FROM turns WHERE session_id = ? ORDER BY idx`)
    .all(id)
    .map((r): TurnRow => ({
      idx: Number(r.idx), speaker: String(r.speaker), time: (r.time as string) ?? null, text: (r.text as string) ?? null,
      top_label: String(r.top_label), valence: Number(r.valence), scores: toScores(r),
    }));
  return { ...s, turns };
}

export function deleteSession(db: Db, id: number): boolean {
  return Number(db.prepare("DELETE FROM sessions WHERE id = ?").run(id).changes) > 0;
}

// Per condition and speaker: number of turns, share of each top emotion, mean intensity and valence.
export function studySummary(db: Db, study: string) {
  const shares = LABELS.map((l) => `AVG(t.top_label = '${l}') AS share_${l}`).join(", ");
  return db
    .prepare(
      `SELECT COALESCE(s.condition, '') AS condition, t.speaker,
              COUNT(DISTINCT s.id) AS sessions, COUNT(*) AS turns,
              AVG(1 - t.p_neutral) AS mean_intensity, AVG(t.valence) AS mean_valence, ${shares}
       FROM turns t JOIN sessions s ON s.id = t.session_id
       WHERE s.study = ?
       GROUP BY COALESCE(s.condition, ''), t.speaker
       ORDER BY condition, t.speaker`,
    )
    .all(study);
}

// Turns of every session in a study, for pooled dynamics and the CSV export.
export function studyTurns(db: Db, study: string, condition?: string) {
  return db
    .prepare(
      `SELECT s.id AS session_id, s.participant, s.condition, t.idx, t.speaker, t.time, t.text, t.top_label, t.valence,
              ${P.map((p) => "t." + p).join(", ")}
       FROM turns t JOIN sessions s ON s.id = t.session_id
       WHERE s.study = ? AND (? IS NULL OR s.condition = ?)
       ORDER BY s.id, t.idx`,
    )
    .all(study, condition ?? null, condition ?? null);
}
