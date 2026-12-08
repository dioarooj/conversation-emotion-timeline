// The whole transcript as a table, with the predicted emotion for each turn.
// It doubles as an accessible, text-only version of the chart.
import { useEffect, useRef } from "react";
import { topLabel } from "../analysis";
import { EMOTIONS } from "../config";
import type { Analysis } from "../model/useClassifier";

export function TurnTable({ analysis, selected, onSelect }: { analysis: Analysis; selected: number | null; onSelect: (i: number) => void }) {
  const rows = useRef<(HTMLTableRowElement | null)[]>([]);

  // When a bar in the chart is clicked, scroll its row into view.
  useEffect(() => {
    if (selected !== null) rows.current[selected]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [selected]);

  const hasTimes = analysis.turns.some((t) => t.time);
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            {hasTimes && <th>Time</th>}
            <th>Speaker</th>
            <th>Said</th>
            <th>Emotion</th>
          </tr>
        </thead>
        <tbody>
          {analysis.turns.map((t, i) => {
            const s = analysis.scores[i];
            const top = s && topLabel(s);
            return (
              <tr
                key={i}
                ref={(el) => { rows.current[i] = el; }}
                className={selected === i ? "selected" : undefined}
                onClick={() => onSelect(i)}
              >
                <td className="num">{i + 1}</td>
                {hasTimes && <td className="num">{t.time}</td>}
                <td>{t.speaker}</td>
                <td>{t.text}</td>
                <td className="emo">
                  {top ? (
                    <>
                      <span className="dot" style={{ background: EMOTIONS[top.label]?.color }} />
                      {EMOTIONS[top.label]?.emoji} {top.label}{" "}
                      <span className="hint">{(top.score * 100).toFixed(0)}%</span>
                    </>
                  ) : (
                    <span className="hint">…</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
