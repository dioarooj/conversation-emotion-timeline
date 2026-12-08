// For each speaker: what share of their turns got each emotion, as one bar.
import { useRef, useState } from "react";
import { LABELS, type SpeakerSummary as Summary } from "../analysis";
import { EMOTIONS } from "../config";
import { Tooltip, type TooltipState } from "./Tooltip";

export function SpeakerSummary({ summaries }: { summaries: Summary[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<TooltipState>(null);

  return (
    <div className="summary" ref={box} onMouseLeave={() => setTip(null)}>
      {summaries.map((s) => (
        <div key={s.speaker} className="summary-row">
          <div className="summary-name">
            <b>{s.speaker}</b>
            <span className="hint">
              {s.turns} turn{s.turns === 1 ? "" : "s"} · {(s.meanIntensity * 100).toFixed(0)}% emotional on average
            </span>
          </div>
          <div className="stack">
            {LABELS.filter((l) => s.counts[l] > 0).map((l) => {
              const share = s.counts[l] / Math.max(1, s.turns);
              return (
                <span
                  key={l}
                  className="segment"
                  style={{ flexGrow: share, background: EMOTIONS[l].color }}
                  onMouseMove={(e) => {
                    const r = box.current!.getBoundingClientRect();
                    setTip({
                      x: Math.min(e.clientX - r.left + 12, r.width - 200),
                      y: e.clientY - r.top + 12,
                      content: (
                        <>
                          <b>{s.speaker}</b>: {EMOTIONS[l].emoji} {l} in {s.counts[l]} of {s.turns} turns (
                          {(share * 100).toFixed(0)}%)
                        </>
                      ),
                    });
                  }}
                >
                  {share >= 0.12 ? `${EMOTIONS[l].emoji} ${(share * 100).toFixed(0)}%` : ""}
                </span>
              );
            })}
          </div>
        </div>
      ))}
      <Tooltip tip={tip} />
    </div>
  );
}
