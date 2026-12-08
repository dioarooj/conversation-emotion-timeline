// Small helpers that summarise the model's predictions.
import { EMOTIONS } from "./config";
import type { Score } from "./model/types";

export const LABELS = Object.keys(EMOTIONS);

// The most likely emotion for one turn.
export function topLabel(scores: Score[]): Score {
  return scores.reduce((best, s) => (s.score > best.score ? s : best));
}

// How emotional a turn is: the chance that it is NOT neutral (0 to 1).
export function intensity(scores: Score[]): number {
  return 1 - (scores.find((s) => s.label === "neutral")?.score ?? 0);
}

export type SpeakerSummary = {
  speaker: string;
  turns: number;
  counts: Record<string, number>; // how many turns got each label
  meanIntensity: number;
};

// Per speaker: how many turns, and how often each emotion was the top label.
export function summariseSpeakers(speakers: string[], turnSpeakers: string[], scores: (Score[] | undefined)[]) {
  return speakers.map((speaker): SpeakerSummary => {
    const counts = Object.fromEntries(LABELS.map((l) => [l, 0]));
    let n = 0;
    let sum = 0;
    scores.forEach((s, i) => {
      if (!s || turnSpeakers[i] !== speaker) return;
      counts[topLabel(s).label] += 1;
      sum += intensity(s);
      n += 1;
    });
    return { speaker, turns: n, counts, meanIntensity: n ? sum / n : 0 };
  });
}

// Speakers in the order they first speak.
export function speakersOf(turnSpeakers: string[]): string[] {
  return [...new Set(turnSpeakers)];
}

// Build a CSV file of all predictions, for use in a spreadsheet, R or pandas.
export function toCsv(rows: { index: number; speaker: string; time?: string; text: string; scores: Score[] }[]): string {
  const q = (v: string) => `"${v.replaceAll('"', '""')}"`;
  const header = ["turn", "time", "speaker", "text", "top_emotion", ...LABELS.map((l) => `p_${l}`)];
  const lines = rows.map((r) => {
    const p = Object.fromEntries(r.scores.map((s) => [s.label, s.score]));
    return [r.index + 1, q(r.time ?? ""), q(r.speaker), q(r.text), topLabel(r.scores).label, ...LABELS.map((l) => (p[l] ?? 0).toFixed(4))].join(",");
  });
  return [header.join(","), ...lines].join("\n");
}
