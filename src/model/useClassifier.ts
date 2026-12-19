// A React "hook": a reusable piece of logic that components can call.
// It starts the background worker, sends it a whole conversation, and
// collects the predictions as they come back, one turn at a time.
import { useCallback, useEffect, useRef, useState } from "react";
import type { Turn } from "../transcript/parse";
import { contextFor } from "../transcript/parse";
import type { FromWorker, Score } from "./types";

export type ModelStatus =
  | { state: "loading"; percent: number }
  | { state: "ready" }
  | { state: "error"; message: string };

export type Analysis = {
  turns: Turn[];
  scores: (Score[] | undefined)[]; // scores[i] belongs to turns[i]; undefined = not done yet
  done: number; // how many turns are finished
  ms?: number; // total time, once finished
  contextSize: number; // how many previous turns the model saw
};

export function useClassifier() {
  const worker = useRef<Worker | null>(null);
  const run = useRef(0);
  const [status, setStatus] = useState<ModelStatus>({ state: "loading", percent: 0 });
  const [analysis, setAnalysis] = useState<Analysis | null>(null);

  useEffect(() => {
    const w = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    worker.current = w;
    w.onmessage = (event: MessageEvent<FromWorker>) => {
      const msg = event.data;
      if (msg.type === "progress") setStatus({ state: "loading", percent: msg.percent });
      else if (msg.type === "ready") setStatus({ state: "ready" });
      else if (msg.type === "error") setStatus({ state: "error", message: msg.message });
      else if (msg.run !== run.current) return; // a result from an older run: ignore it
      else if (msg.type === "result") {
        setAnalysis((a) => {
          if (!a) return a;
          const scores = a.scores.slice();
          scores[msg.id] = msg.scores;
          return { ...a, scores, done: a.done + 1 };
        });
      } else if (msg.type === "done") setAnalysis((a) => (a ? { ...a, ms: msg.ms } : a));
    };
    return () => w.terminate();
  }, []);

  const analyze = useCallback((turns: Turn[], contextSize: number) => {
    if (!worker.current || turns.length === 0) return;
    const id = ++run.current;
    setAnalysis({ turns, scores: turns.map(() => undefined), done: 0, contextSize });
    const jobs = turns.map((t, i) => ({ id: i, context: contextFor(turns, i, contextSize), utterance: t.text }));
    worker.current.postMessage({ type: "classify", run: id, jobs });
  }, []);

  return { status, analysis, analyze };
}
