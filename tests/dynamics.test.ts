import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { lagPairs, pearson, speakerDynamics, transitions, valenceOf } from "../src/dynamics";
import type { Score } from "../src/model/types";

// Shared with research/test_dynamics.py: both implementations must give these numbers.
const fixture = JSON.parse(readFileSync(new URL("../research/fixture.json", import.meta.url), "utf8")) as {
  labels: string[];
  speakers: string[];
  probs: number[][];
  expected: { valence: number[]; contagion: number; inertia: number; transitions_cross: number[][]; transitions_same: number[][] };
};
const scores: Score[][] = fixture.probs.map((row) => row.map((score, i) => ({ label: fixture.labels[i], score })));
const v = scores.map(valenceOf);

describe("matches the Python implementation", () => {
  it("valence", () => v.forEach((x, i) => expect(x).toBeCloseTo(fixture.expected.valence[i], 5)));
  it("contagion", () => expect(pearson(lagPairs(fixture.speakers, v, "cross"))).toBeCloseTo(fixture.expected.contagion, 5));
  it("inertia", () => expect(pearson(lagPairs(fixture.speakers, v, "self"))).toBeCloseTo(fixture.expected.inertia, 5));
  it("transitions", () => {
    const top = fixture.probs.map((p) => p.indexOf(Math.max(...p)));
    const t = transitions(fixture.speakers, top);
    expect(t.cross).toEqual(fixture.expected.transitions_cross);
    expect(t.same).toEqual(fixture.expected.transitions_same);
  });
});

describe("dynamics", () => {
  const one = (label: string): Score[] => fixture.labels.map((l) => ({ label: l, score: l === label ? 1 : 0 }));

  it("valence of single labels", () => {
    expect(valenceOf(one("joy"))).toBe(1);
    expect(valenceOf(one("anger"))).toBe(-1);
    expect(valenceOf(one("surprise"))).toBe(0);
  });

  it("pairs follow speaker changes and own previous turns", () => {
    const s = ["A", "B", "B", "A"];
    const x = [1, 2, 3, 4];
    expect(lagPairs(s, x, "cross")).toEqual([[1, 2], [3, 4]]);
    expect(lagPairs(s, x, "self")).toEqual([[2, 3], [1, 4]]);
  });

  it("pearson handles too few pairs and constant input", () => {
    expect(pearson([[1, 2], [2, 3]])).toBeNaN();
    expect(pearson([[1, 1], [2, 1], [3, 1]])).toBeNaN();
    expect(pearson([[1, 2], [2, 4], [3, 6]])).toBeCloseTo(1);
  });

  it("a listener who mirrors the speaker has contagion close to +1", () => {
    const labels = ["joy", "joy", "anger", "anger", "joy", "joy", "sadness", "sadness", "neutral", "neutral",
      "joy", "joy", "fear", "fear", "joy", "joy", "anger", "anger", "joy", "joy", "sadness", "sadness", "joy", "joy"];
    const speakers = labels.map((_, i) => (i % 2 ? "Robot" : "User"));
    const [user, robot] = speakerDynamics(["User", "Robot"], speakers, labels.map(one));
    expect(robot.follows[0].contagion.r).toBeCloseTo(1);
    expect(robot.follows[0].contagion.n).toBe(12);
    expect(user.follows[0].contagion.r).toBeLessThan(0.5);
  });
});
