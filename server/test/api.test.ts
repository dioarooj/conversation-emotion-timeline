// API tests: request validation, storage, privacy defaults, study queries, and a
// cross-check that study-level contagion matches the Python research code.
import { readFileSync } from "node:fs";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { buildApp } from "../src/app";
import { openDb } from "../src/db";
import { dailyDialogSessions, ensurePredictions } from "../src/seed";

const flat = (p: Partial<Record<string, number>>) =>
  ({ neutral: 0, anger: 0, disgust: 0, fear: 0, joy: 0, sadness: 0, surprise: 0, ...p });
const session = (over: Record<string, unknown> = {}) => ({
  study: "furhat-pilot",
  participant: "P01",
  condition: "empathic",
  turns: [
    { speaker: "Robot", time: "00:01", text: "How are you feeling today?", scores: flat({ neutral: 0.9, joy: 0.1 }) },
    { speaker: "Participant", text: "Honestly, a bit anxious.", scores: flat({ fear: 0.6, neutral: 0.4 }) },
    { speaker: "Robot", text: "That sounds hard.", scores: flat({ sadness: 0.5, neutral: 0.5 }) },
  ],
  ...over,
});

describe("sessions", () => {
  const app = buildApp();
  afterAll(() => app.close());

  it("stores a session and returns it, without text by default", async () => {
    const r = await app.inject({ method: "POST", url: "/api/sessions", payload: session() });
    expect(r.statusCode).toBe(201);
    const s = (await app.inject(`/api/sessions/${r.json().id}`)).json();
    expect(s.n_turns).toBe(3);
    expect(s.turns.map((t: { top_label: string }) => t.top_label)).toEqual(["neutral", "fear", "neutral"]);
    expect(s.turns.every((t: { text: string | null }) => t.text === null)).toBe(true);
    expect(s.turns[1].valence).toBeCloseTo(-0.6);
    expect(s.turns[0].time).toBe("00:01");
  });

  it("keeps text only when asked to", async () => {
    const { id } = (await app.inject({ method: "POST", url: "/api/sessions", payload: session({ storeText: true }) })).json();
    expect((await app.inject(`/api/sessions/${id}`)).json().turns[1].text).toBe("Honestly, a bit anxious.");
  });

  it.each([
    ["missing study", { ...session(), study: undefined }],
    ["no turns", session({ turns: [] })],
    ["probability above 1", session({ turns: [{ speaker: "A", scores: flat({ joy: 1.2 }) }] })],
    ["missing label", session({ turns: [{ speaker: "A", scores: { joy: 1 } }] })],
    ["unknown field", session({ secret: 1 })],
  ])("rejects bad input: %s", async (_, body) => {
    expect((await app.inject({ method: "POST", url: "/api/sessions", payload: body })).statusCode).toBe(400);
  });

  it("lists and filters by participant and condition", async () => {
    await app.inject({ method: "POST", url: "/api/sessions", payload: session({ participant: "P02", condition: "neutral" }) });
    const all = (await app.inject("/api/sessions?study=furhat-pilot")).json();
    const p2 = (await app.inject("/api/sessions?study=furhat-pilot&participant=P02")).json();
    const emp = (await app.inject("/api/sessions?study=furhat-pilot&condition=empathic")).json();
    expect(all).toHaveLength(3);
    expect(p2.map((s: { participant: string }) => s.participant)).toEqual(["P02"]);
    expect(emp).toHaveLength(2);
    expect((await app.inject("/api/sessions")).statusCode).toBe(400);
  });

  it("summarises a study per condition and speaker in SQL", async () => {
    const { groups } = (await app.inject("/api/studies/furhat-pilot/summary")).json();
    const g = groups.find((x: { condition: string; speaker: string }) => x.condition === "empathic" && x.speaker === "Participant");
    expect(g).toMatchObject({ sessions: 2, turns: 2, share_fear: 1 });
    expect(g.mean_valence).toBeCloseTo(-0.6);
    expect(g.mean_intensity).toBeCloseTo(0.6);
  });

  it("exports a long-format CSV", async () => {
    const r = await app.inject("/api/studies/furhat-pilot/export.csv");
    const lines = r.body.split("\n");
    expect(r.headers["content-type"]).toContain("text/csv");
    expect(lines[0].startsWith("session_id,participant,condition,turn,speaker")).toBe(true);
    expect(lines).toHaveLength(1 + 9);
  });

  it("deletes a session and its turns", async () => {
    const { id } = (await app.inject({ method: "POST", url: "/api/sessions", payload: session() })).json();
    expect((await app.inject({ method: "DELETE", url: `/api/sessions/${id}` })).statusCode).toBe(204);
    expect((await app.inject(`/api/sessions/${id}`)).statusCode).toBe(404);
    expect((await app.inject({ method: "DELETE", url: `/api/sessions/${id}` })).statusCode).toBe(404);
  });
});

describe("access token", () => {
  const app = buildApp({ token: "s3cret" });
  afterAll(() => app.close());
  it("requires the bearer token except for /health", async () => {
    expect((await app.inject("/health")).statusCode).toBe(200);
    expect((await app.inject("/api/sessions?study=x")).statusCode).toBe(401);
    const ok = await app.inject({ url: "/api/sessions?study=x", headers: { authorization: "Bearer s3cret" } });
    expect(ok.statusCode).toBe(200);
  });
});

describe("study dynamics on 1,000 DailyDialog conversations", () => {
  const db = openDb();
  const app = buildApp({ db });
  const research = JSON.parse(readFileSync(new URL("../../research/results/validation.json", import.meta.url), "utf8"));
  beforeAll(async () => {
    for (const s of dailyDialogSessions(await ensurePredictions())) {
      const r = await app.inject({ method: "POST", url: "/api/sessions", payload: s });
      expect(r.statusCode).toBe(201);
    }
  });
  afterAll(() => app.close());

  it("pooled contagion matches research/validate.py", async () => {
    const d = (await app.inject("/api/studies/dailydialog-test/dynamics")).json();
    expect(d.sessions).toBe(research.conversations);
    expect(d.turns).toBe(research.turns);
    // validation.json reports the soft-probability model contagion to 3 decimals
    expect(d.contagion.r).toBeCloseTo(research.dynamics.valence_contagion.soft.r, 3);
  });

  it("never pairs turns across two sessions", async () => {
    const d = (await app.inject("/api/studies/dailydialog-test/dynamics")).json();
    // each conversation of n turns gives n - 1 cross-speaker pairs (A and B alternate)
    expect(d.contagion.n).toBe(research.turns - research.conversations);
  });
});
