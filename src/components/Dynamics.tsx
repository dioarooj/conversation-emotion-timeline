// Emotional inertia and contagion for each speaker, with a note on reliability.
import type { SpeakerDynamics } from "../dynamics";
import { MIN_PAIRS, type Measure } from "../dynamics";

function cell(m: Measure) {
  if (m.n < MIN_PAIRS || Number.isNaN(m.r)) return <span className="hint">too few turns ({m.n})</span>;
  return (
    <span title={`${m.n} pairs of turns`}>
      {m.r >= 0 ? "+" : ""}
      {m.r.toFixed(2)} <span className="hint">({m.n})</span>
    </span>
  );
}

export function Dynamics({ rows, contextSize }: { rows: SpeakerDynamics[]; contextSize: number }) {
  return (
    <div className="dynamics">
      <table>
        <thead>
          <tr>
            <th>Speaker</th>
            <th title="Correlation between the valence of a speaker's turn and of their own previous turn">Inertia</th>
            <th title="Correlation between the valence of a turn and of the other speaker's turn just before it">Contagion</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.speaker}>
              <td><b>{r.speaker}</b></td>
              <td>{cell(r.inertia)}</td>
              <td>
                {r.follows.map((f) => (
                  <div key={f.other}>
                    from {f.other}: {cell(f.contagion)}
                  </div>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">
        Correlations of valence (positive minus negative emotion) with the previous turn, from -1 to +1; the number of
        turn pairs is in brackets. Inertia: a speaker stays in their own state. Contagion: a speaker picks up the other
        person's state. These are descriptive numbers for one session: on DailyDialog, contagion measured in a single
        conversation agrees only moderately with human labels, so compare sessions or conditions, not single values.
      </p>
      {contextSize > 0 && (
        <p className="warning">
          Context is set to {contextSize} previous turn{contextSize === 1 ? "" : "s"}. The model then sees the other
          person's turn while labelling this one, which makes contagion look stronger than it is. Re-run with context
          set to none before you interpret contagion.
        </p>
      )}
    </div>
  );
}
