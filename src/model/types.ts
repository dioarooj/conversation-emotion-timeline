// The messages the page and the background worker send each other.

export type Score = { label: string; score: number };

// One turn to classify. `context` is the previous turns (may be empty).
export type Job = { id: number; context: string; utterance: string };

// Page -> worker: classify a whole conversation. `run` lets the page ignore
// results from an older run if the user starts a new one.
export type ToWorker = { type: "classify"; run: number; jobs: Job[] };

// Worker -> page
export type FromWorker =
  | { type: "progress"; percent: number }
  | { type: "ready" }
  | { type: "error"; message: string }
  | { type: "result"; run: number; id: number; scores: Score[] }
  | { type: "done"; run: number; ms: number };
