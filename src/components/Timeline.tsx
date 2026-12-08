// The main chart: one row ("lane") per speaker, one bar per turn.
//   - Bar position: when in the conversation the turn happened.
//   - Bar height: how emotional the turn is (the chance it is not neutral).
//   - Bar colour: the most likely emotion.
// It is drawn with plain SVG, so there is no chart library to learn.
import { useRef, useState } from "react";
import { intensity, topLabel } from "../analysis";
import { EMOTIONS } from "../config";
import type { Analysis } from "../model/useClassifier";
import { Tooltip, type TooltipState } from "./Tooltip";

const W = 900; // drawing width in SVG units; the SVG scales to fit the page
const LEFT = 110; // room for speaker names
const RIGHT = 10;
const LANE = 64; // height of each speaker's lane
const GAP = 14; // space between lanes
const AXIS = 26; // room for the turn numbers at the bottom

type Props = {
  analysis: Analysis;
  speakers: string[];
  selected: number | null;
  onSelect: (i: number) => void;
};

// A bar with rounded top corners and a flat bottom that sits on the baseline.
function barPath(x: number, y: number, w: number, h: number) {
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}

export function Timeline({ analysis, speakers, selected, onSelect }: Props) {
  const { turns, scores } = analysis;
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<TooltipState>(null);
  const [hover, setHover] = useState<number | null>(null);

  const n = turns.length;
  const plotW = W - LEFT - RIGHT;
  const step = plotW / n;
  const barW = Math.max(2, Math.min(22, step - 2)); // 2px gap between neighbours
  const height = speakers.length * (LANE + GAP) + AXIS;
  const laneTop = (s: string) => speakers.indexOf(s) * (LANE + GAP);

  // Show at most ~12 labels on the x axis so they never overlap.
  const every = Math.max(1, Math.ceil(n / 12));
  const hasTimes = turns.some((t) => t.time);

  function showTip(e: React.MouseEvent, i: number) {
    const rect = box.current!.getBoundingClientRect();
    const t = turns[i];
    const s = scores[i];
    const top3 = s ? [...s].sort((a, b) => b.score - a.score).slice(0, 3) : [];
    setHover(i);
    setTip({
      x: Math.min(e.clientX - rect.left + 12, rect.width - 260),
      y: e.clientY - rect.top + 12,
      content: (
        <>
          <div className="tip-head">
            Turn {i + 1}
            {t.time ? ` · ${t.time}` : ""} · <b>{t.speaker}</b>
          </div>
          <div className="tip-text">“{t.text}”</div>
          {s ? (
            <ul className="tip-scores">
              {top3.map((x) => (
                <li key={x.label}>
                  {EMOTIONS[x.label]?.emoji} {x.label} <span>{(x.score * 100).toFixed(0)}%</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="hint">Not analysed yet…</div>
          )}
        </>
      ),
    });
  }

  return (
    <div className="timeline" ref={box} onMouseLeave={() => { setTip(null); setHover(null); }}>
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-label="Emotion timeline per speaker">
        {speakers.map((s) => {
          const y = laneTop(s);
          return (
            <g key={s}>
              <text x={LEFT - 10} y={y + LANE / 2} className="lane-label" textAnchor="end" dominantBaseline="middle">
                {s.length > 14 ? s.slice(0, 13) + "…" : s}
              </text>
              {/* faint guide line at 50% and a solid baseline */}
              <line x1={LEFT} x2={W - RIGHT} y1={y + LANE / 2} y2={y + LANE / 2} className="grid" />
              <line x1={LEFT} x2={W - RIGHT} y1={y + LANE} y2={y + LANE} className="baseline" />
            </g>
          );
        })}

        {turns.map((t, i) => {
          const y = laneTop(t.speaker);
          const x = LEFT + i * step + (step - barW) / 2;
          const s = scores[i];
          const h = s ? Math.max(2, intensity(s) * LANE) : 2; // at least a thin tick, so every turn is visible
          const color = s ? EMOTIONS[topLabel(s).label]?.color ?? EMOTIONS.neutral.color : "var(--line)";
          const faded = hover !== null && hover !== i;
          return (
            <g key={i}>
              {(selected === i || hover === i) && (
                <rect x={LEFT + i * step} y={y - 4} width={step} height={LANE + 8} className="col-highlight" />
              )}
              <path d={barPath(x, y + LANE - h, barW, h)} fill={color} opacity={faded ? 0.45 : 1} />
              {/* invisible, wider hit area so small bars are easy to hover */}
              <rect
                x={LEFT + i * step}
                y={y - 4}
                width={step}
                height={LANE + 8}
                fill="transparent"
                style={{ cursor: "pointer" }}
                onMouseMove={(e) => showTip(e, i)}
                onClick={() => onSelect(i)}
              />
            </g>
          );
        })}

        {turns.map((t, i) =>
          i % every === 0 ? (
            <text key={i} x={LEFT + i * step + step / 2} y={height - 8} className="tick" textAnchor="middle">
              {hasTimes && t.time ? t.time.replace(/^00:/, "") : i + 1}
            </text>
          ) : null,
        )}
      </svg>
      <div className="axis-note">
        {hasTimes ? "Time" : "Turn number"} → · Bar height = how emotional the turn is (100% = certainly not neutral)
      </div>
      <Tooltip tip={tip} />
    </div>
  );
}
