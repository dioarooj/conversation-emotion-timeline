import { useMemo, useState } from "react";
import { speakersOf, summariseSpeakers, toCsv } from "./analysis";
import { Dynamics } from "./components/Dynamics";
import { Legend } from "./components/Legend";
import { ModelStatus } from "./components/ModelStatus";
import { SpeakerSummary } from "./components/SpeakerSummary";
import { Timeline } from "./components/Timeline";
import { TurnTable } from "./components/TurnTable";
import { GITHUB_URL, MODEL_ID } from "./config";
import { speakerDynamics } from "./dynamics";
import type { Score } from "./model/types";
import { useClassifier } from "./model/useClassifier";
import { SAMPLES } from "./samples";
import { parseTranscript } from "./transcript/parse";
import "./App.css";

export default function App() {
  const { status, analysis, analyze } = useClassifier();
  const [text, setText] = useState(SAMPLES[0].text);
  const [contextSize, setContextSize] = useState(2);
  const [selected, setSelected] = useState<number | null>(null);
  const ready = status.state === "ready";

  // Re-parse the transcript whenever the text changes, to show a live preview.
  const turns = useMemo(() => parseTranscript(text), [text]);
  const previewSpeakers = useMemo(() => speakersOf(turns.map((t) => t.speaker)), [turns]);

  // Everything below is about the last analysed conversation, not the text box.
  const speakers = useMemo(() => (analysis ? speakersOf(analysis.turns.map((t) => t.speaker)) : []), [analysis]);
  const summaries = useMemo(
    () => (analysis ? summariseSpeakers(speakers, analysis.turns.map((t) => t.speaker), analysis.scores) : []),
    [analysis, speakers],
  );
  const finished = analysis !== null && analysis.done === analysis.turns.length;
  const dynamics = useMemo(
    () => (analysis && finished ? speakerDynamics(speakers, analysis.turns.map((t) => t.speaker), analysis.scores as Score[][]) : []),
    [analysis, finished, speakers],
  );

  function run() {
    setSelected(null);
    analyze(turns, contextSize);
  }

  async function onFile(file: File | undefined) {
    if (file) setText(await file.text());
  }

  function downloadCsv() {
    if (!analysis) return;
    const rows = analysis.turns.map((t, i) => ({ ...t, scores: analysis.scores[i]! }));
    const blob = new Blob([toCsv(rows)], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "emotion-timeline.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <main>
      <header>
        <h1>Conversation Emotion Timeline</h1>
        <p className="lead">
          Paste or upload a conversation transcript, for example from a human-robot interaction study. Every turn is
          labelled with one of seven emotions, and you see how each speaker's emotions change over the conversation.
          It all runs in your browser: the transcript never leaves your computer.
        </p>
      </header>

      <ModelStatus status={status} />

      <section className="input">
        <div className="input-head">
          <label htmlFor="transcript">Transcript</label>
          <span className="hint">One turn per line: <code>Speaker: text</code>, optionally with <code>[00:01:23]</code> in front. CSV with <code>speaker,text</code> columns also works.</span>
        </div>
        <textarea
          id="transcript"
          rows={10}
          value={text}
          spellCheck={false}
          onChange={(e) => setText(e.target.value)}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            onFile(e.dataTransfer.files[0]);
          }}
        />
        <div className="input-row">
          <label className="file-button">
            Upload .txt or .csv
            <input type="file" accept=".txt,.csv,text/plain,text/csv" onChange={(e) => onFile(e.target.files?.[0])} />
          </label>
          <span className="hint">Examples:</span>
          {SAMPLES.map((s) => (
            <button key={s.name} type="button" className="chip" title={s.description} onClick={() => setText(s.text)}>
              {s.name}
            </button>
          ))}
        </div>

        <div className="input-row">
          <label htmlFor="ctx" className="inline">Context</label>
          <select id="ctx" value={contextSize} onChange={(e) => setContextSize(Number(e.target.value))}>
            <option value={0}>None: each turn on its own</option>
            <option value={1}>1 previous turn</option>
            <option value={2}>2 previous turns (how the model was trained)</option>
          </select>
        </div>

        <div className="input-row">
          <button type="button" className="primary" disabled={!ready || turns.length === 0} onClick={run}>
            Analyse conversation
          </button>
          <span className="hint">
            {turns.length === 0
              ? "No turns found yet. Check the format above."
              : `Found ${turns.length} turns from ${previewSpeakers.length} speaker${previewSpeakers.length === 1 ? "" : "s"}: ${previewSpeakers.join(", ")}`}
          </span>
        </div>
      </section>

      {analysis && (
        <section className="results" aria-live="polite">
          <div className="results-head">
            <h2>Emotion timeline</h2>
            {finished ? (
              <span className="hint">
                {analysis.turns.length} turns in {((analysis.ms ?? 0) / 1000).toFixed(1)} s
              </span>
            ) : (
              <span className="hint">
                Analysing turn {analysis.done + 1} of {analysis.turns.length}…
                <progress max={analysis.turns.length} value={analysis.done} />
              </span>
            )}
          </div>
          <Legend />
          <Timeline analysis={analysis} speakers={speakers} selected={selected} onSelect={setSelected} />

          <h2>Per speaker</h2>
          <SpeakerSummary summaries={summaries} />

          {finished && (
            <>
              <h2>Emotion dynamics</h2>
              <Dynamics rows={dynamics} contextSize={analysis.contextSize} />
            </>
          )}

          <div className="results-head">
            <h2>Turn by turn</h2>
            <button type="button" className="secondary" disabled={!finished} onClick={downloadCsv}>
              Download CSV
            </button>
          </div>
          <p className="hint">Click a bar in the chart to jump to its turn here. The CSV has every emotion's probability for every turn, ready for R, pandas or a spreadsheet.</p>
          <TurnTable analysis={analysis} selected={selected} onSelect={setSelected} />
        </section>
      )}

      <section className="about">
        <h2>About</h2>
        <p>
          Built for human-robot interaction research: after a user study with a social robot such as Furhat, load the
          session transcript to see where participants got frustrated, surprised or happy, and how the robot's lines
          relate to it. The CSV export makes it easy to compare sessions or conditions.
        </p>
        <p>
          The model is DistilRoBERTa fine-tuned on DailyDialog, everyday written conversations, using the two previous
          turns as context (78% accuracy on the DailyDialog test set). It runs in your browser with Transformers.js.
          Most conversation is neutral, so the model is cautious and often labels mild emotions as neutral. It reads
          only the words, not tone of voice or facial expression, and spoken transcripts differ from the written
          dialogue it was trained on, so treat the output as a starting point for analysis, not ground truth.
        </p>
      </section>

      <footer>
        <a href={GITHUB_URL}>Code on GitHub</a> · <a href={`https://huggingface.co/${MODEL_ID}`}>Model card</a> · Built with
        React, TypeScript and Transformers.js
      </footer>
    </main>
  );
}
