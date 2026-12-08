// Runs in a background thread (a Web Worker), so the page never freezes
// while the ~80 MB model downloads or while it makes a prediction.
import { AutoModelForSequenceClassification, AutoTokenizer, type ProgressInfo } from "@huggingface/transformers";
import { MODEL_ID } from "../config";
import type { FromWorker, Score, ToWorker } from "./types";

const send = (msg: FromWorker) => self.postMessage(msg);

// Track download progress across all the files the model needs.
const files = new Map<string, { loaded: number; total: number }>();
function onProgress(info: ProgressInfo) {
  if (info.status !== "progress") return;
  files.set(info.file, { loaded: info.loaded, total: info.total });
  let loaded = 0;
  let total = 0;
  for (const f of files.values()) {
    loaded += f.loaded;
    total += f.total;
  }
  if (total > 0) send({ type: "progress", percent: Math.round((loaded / total) * 100) });
}

// Start loading as soon as the worker starts.
const loading = Promise.all([
  AutoTokenizer.from_pretrained(MODEL_ID, { progress_callback: onProgress }),
  // "q8" picks the 8-bit quantised ONNX file: about 4x smaller, almost as accurate.
  AutoModelForSequenceClassification.from_pretrained(MODEL_ID, { dtype: "q8", progress_callback: onProgress }),
]);
loading.then(
  () => send({ type: "ready" }),
  (err: unknown) => send({ type: "error", message: err instanceof Error ? err.message : String(err) }),
);

// Turn raw model outputs (logits) into probabilities that add up to 1.
function softmax(logits: number[]): number[] {
  const max = Math.max(...logits);
  const exps = logits.map((v) => Math.exp(v - max));
  const sum = exps.reduce((a, b) => a + b, 0);
  return exps.map((v) => v / sum);
}

// Only the newest run matters. If a new conversation arrives while an old
// one is still being processed, the old loop stops early.
let currentRun = 0;

self.onmessage = async (event: MessageEvent<ToWorker>) => {
  const { run, jobs } = event.data;
  currentRun = run;
  const [tokenizer, model] = await loading;
  const id2label = (model.config as unknown as { id2label: Record<number, string> }).id2label;
  const start = performance.now();

  for (const { id, context, utterance } of jobs) {
    if (run !== currentRun) return;
    // Same input format as training: the previous turns (if any) are the first
    // segment and the utterance to classify is the second.
    const opts = { truncation: true, max_length: 128 };
    const inputs = context.trim()
      ? tokenizer(context, { ...opts, text_pair: utterance })
      : tokenizer(utterance, opts);

    const { logits } = await model(inputs);
    const probs = softmax(Array.from(logits.data as Float32Array));
    const scores: Score[] = probs.map((score, i) => ({ label: id2label[i], score }));
    send({ type: "result", run, id, scores });
  }
  send({ type: "done", run, ms: Math.round(performance.now() - start) });
};
