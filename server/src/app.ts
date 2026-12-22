// HTTP API for storing and analysing many conversation sessions of a study.
//
// The browser app scores one transcript at a time. Studies have many
// participants and sessions; this server keeps their predictions in SQL and
// answers study-level questions (emotion shares per condition and speaker,
// inertia and contagion pooled over sessions) with the same code the app uses.
import Fastify from "fastify";
import { LABELS } from "../../src/analysis";
import { lagPairs, MIN_PAIRS, pearson, type Pair } from "../../src/dynamics";
import { deleteSession, getSession, insertSession, listSessions, openDb, studySummary, studyTurns, type Db,
  type SessionIn } from "./db";

export type Options = { db?: Db; dbPath?: string; token?: string; logger?: boolean };

const name = { type: "string", minLength: 1, maxLength: 100 } as const;
const sessionSchema = {
  type: "object",
  required: ["study", "participant", "turns"],
  additionalProperties: false,
  properties: {
    study: name, participant: name, condition: name, label: name,
    storeText: { type: "boolean", default: false },
    turns: {
      type: "array", minItems: 1, maxItems: 5000,
      items: {
        type: "object", required: ["speaker", "scores"], additionalProperties: false,
        properties: {
          speaker: { type: "string", minLength: 1, maxLength: 40 },
          time: { type: "string", maxLength: 20 },
          text: { type: "string", maxLength: 5000 },
          scores: {
            type: "object", required: LABELS, additionalProperties: false,
            properties: Object.fromEntries(LABELS.map((l) => [l, { type: "number", minimum: 0, maximum: 1 }])),
          },
        },
      },
    },
  },
} as const;

const q = (v: string) => `"${v.replaceAll('"', '""')}"`;

// Pool (previous, current) valence pairs over sessions, never across a session boundary.
function pooled(rows: Record<string, unknown>[], kind: "cross" | "self", speakerFilter?: (p: string, s: string) => boolean) {
  const pairs: Pair[] = [];
  let i = 0;
  while (i < rows.length) {
    let j = i;
    while (j < rows.length && rows[j].session_id === rows[i].session_id) j++;
    const part = rows.slice(i, j);
    pairs.push(...lagPairs(part.map((r) => String(r.speaker)), part.map((r) => Number(r.valence)), kind, speakerFilter));
    i = j;
  }
  return { r: pairs.length >= MIN_PAIRS ? pearson(pairs) : null, n: pairs.length };
}

export function buildApp(opts: Options = {}) {
  const db = opts.db ?? openDb(opts.dbPath);
  // Reject unknown fields instead of silently dropping them (Fastify strips them by default).
  const app = Fastify({ logger: opts.logger ?? false, bodyLimit: 5 * 1024 * 1024,
    ajv: { customOptions: { removeAdditional: false } } });

  if (opts.token) {
    app.addHook("onRequest", async (req, reply) => {
      if (req.url === "/health") return;
      if (req.headers.authorization !== `Bearer ${opts.token}`) return reply.code(401).send({ error: "unauthorized" });
    });
  }
  app.addHook("onClose", async () => db.close());

  app.get("/health", async () => ({ status: "ok" }));

  app.post("/api/sessions", { schema: { body: sessionSchema } }, async (req, reply) => {
    const id = insertSession(db, req.body as SessionIn);
    return reply.code(201).send({ id });
  });

  app.get<{ Querystring: { study: string; participant?: string; condition?: string } }>(
    "/api/sessions",
    { schema: { querystring: { type: "object", required: ["study"], properties: { study: name, participant: name, condition: name } } } },
    async (req) => listSessions(db, req.query.study, req.query.participant, req.query.condition),
  );

  app.get<{ Params: { id: number } }>(
    "/api/sessions/:id",
    { schema: { params: { type: "object", properties: { id: { type: "integer", minimum: 1 } } } } },
    async (req, reply) => getSession(db, req.params.id) ?? reply.code(404).send({ error: "not found" }),
  );

  app.delete<{ Params: { id: number } }>(
    "/api/sessions/:id",
    { schema: { params: { type: "object", properties: { id: { type: "integer", minimum: 1 } } } } },
    async (req, reply) => (deleteSession(db, req.params.id) ? reply.code(204).send() : reply.code(404).send({ error: "not found" })),
  );

  app.get<{ Params: { study: string } }>("/api/studies/:study/summary", async (req) => ({
    study: req.params.study,
    groups: studySummary(db, req.params.study),
  }));

  // Inertia and contagion pooled over all sessions (optionally one condition).
  app.get<{ Params: { study: string }; Querystring: { condition?: string } }>(
    "/api/studies/:study/dynamics",
    async (req) => {
      const rows = studyTurns(db, req.params.study, req.query.condition) as Record<string, unknown>[];
      const speakers = [...new Set(rows.map((r) => String(r.speaker)))];
      return {
        study: req.params.study,
        condition: req.query.condition ?? null,
        sessions: new Set(rows.map((r) => r.session_id)).size,
        turns: rows.length,
        contagion: pooled(rows, "cross"),
        inertia: pooled(rows, "self"),
        bySpeaker: speakers.map((s) => ({
          speaker: s,
          inertia: pooled(rows, "self", (_, cur) => cur === s),
          contagion: pooled(rows, "cross", (_, cur) => cur === s),
        })),
        note: "Valence correlations; contagion is only meaningful for predictions made without dialogue context.",
      };
    },
  );

  // Long-format CSV (one row per turn) for R or pandas.
  app.get<{ Params: { study: string } }>("/api/studies/:study/export.csv", async (req, reply) => {
    const rows = studyTurns(db, req.params.study) as Record<string, unknown>[];
    const head = ["session_id", "participant", "condition", "turn", "speaker", "time", "text", "top_emotion", "valence",
      ...LABELS.map((l) => `p_${l}`)];
    const lines = rows.map((r) =>
      [r.session_id, q(String(r.participant)), q(String(r.condition ?? "")), r.idx, q(String(r.speaker)),
        q(String(r.time ?? "")), q(String(r.text ?? "")), r.top_label, Number(r.valence).toFixed(4),
        ...LABELS.map((l) => Number(r[`p_${l}`]).toFixed(4))].join(","));
    reply.header("content-type", "text/csv; charset=utf-8");
    return [head.join(","), ...lines].join("\n");
  });

  return app;
}
