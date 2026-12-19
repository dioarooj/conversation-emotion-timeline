// Emotion dynamics: how emotions carry over from turn to turn.
//
// The same measures are implemented in research/dynamics.py, and the tests check
// that both give identical numbers on research/fixture.json.
//
// - valence: P(joy) minus the probability of the four negative emotions, from -1 to 1.
//   Surprise and neutral count as 0.
// - inertia: does a speaker stay in the same state? The correlation between the
//   valence of a speaker's turn and of their own previous turn.
// - contagion: does a speaker pick up the other person's state? The correlation
//   between the valence of a turn and of the other speaker's turn right before it.
//
// research/README.md shows that contagion is inflated when the classifier is
// given the previous turns as context, so measure it with context set to none.
import { LABELS } from "./analysis";
import type { Score } from "./model/types";

const NEGATIVE = ["anger", "disgust", "fear", "sadness"];

export function valenceOf(scores: Score[]): number {
  const p = Object.fromEntries(scores.map((s) => [s.label, s.score]));
  return (p.joy ?? 0) - NEGATIVE.reduce((sum, l) => sum + (p[l] ?? 0), 0);
}

export type Pair = [number, number]; // [previous, current]

// (previous, current) pairs. "cross": the previous turn is by another speaker.
// "self": the speaker's own previous turn. `filter` keeps only pairs whose
// previous and current speakers match.
export function lagPairs(
  speakers: string[],
  x: number[],
  kind: "cross" | "self",
  filter?: (prevSpeaker: string, speaker: string) => boolean,
): Pair[] {
  const pairs: Pair[] = [];
  const last = new Map<string, number>();
  speakers.forEach((s, t) => {
    if (kind === "cross" && t > 0 && speakers[t - 1] !== s && (!filter || filter(speakers[t - 1], s))) {
      pairs.push([x[t - 1], x[t]]);
    }
    if (kind === "self" && last.has(s) && (!filter || filter(s, s))) pairs.push([x[last.get(s)!], x[t]]);
    last.set(s, t);
  });
  return pairs;
}

// Pearson correlation; NaN with fewer than 3 pairs or no variation.
export function pearson(pairs: Pair[]): number {
  const n = pairs.length;
  if (n < 3) return NaN;
  const ma = pairs.reduce((s, p) => s + p[0], 0) / n;
  const mb = pairs.reduce((s, p) => s + p[1], 0) / n;
  let sab = 0, saa = 0, sbb = 0;
  for (const [a, b] of pairs) {
    sab += (a - ma) * (b - mb);
    saa += (a - ma) ** 2;
    sbb += (b - mb) ** 2;
  }
  if (saa === 0 || sbb === 0) return NaN;
  return sab / Math.sqrt(saa * sbb);
}

// Counts of top label at the previous turn -> top label now (rows: previous).
export function transitions(speakers: string[], top: number[]) {
  const zero = () => LABELS.map(() => LABELS.map(() => 0));
  const out = { same: zero(), cross: zero() };
  const last = new Map<string, number>();
  speakers.forEach((s, t) => {
    if (t > 0 && speakers[t - 1] !== s) out.cross[top[t - 1]][top[t]] += 1;
    if (last.has(s)) out.same[top[last.get(s)!]][top[t]] += 1;
    last.set(s, t);
  });
  return out;
}

export type Measure = { r: number; n: number };
export type SpeakerDynamics = {
  speaker: string;
  inertia: Measure;
  follows: { other: string; contagion: Measure }[];
};

// For every speaker: inertia, and contagion from each other speaker.
export function speakerDynamics(speakers: string[], turnSpeakers: string[], scores: Score[][]): SpeakerDynamics[] {
  const v = scores.map(valenceOf);
  const measure = (pairs: Pair[]): Measure => ({ r: pearson(pairs), n: pairs.length });
  return speakers.map((speaker) => ({
    speaker,
    inertia: measure(lagPairs(turnSpeakers, v, "self", (_, s) => s === speaker)),
    follows: speakers
      .filter((o) => o !== speaker)
      .map((other) => ({
        other,
        contagion: measure(lagPairs(turnSpeakers, v, "cross", (p, s) => p === other && s === speaker)),
      })),
  }));
}

// Below this many pairs a correlation is too noisy to report as a number.
export const MIN_PAIRS = 10;
