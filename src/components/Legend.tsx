import { EMOTIONS } from "../config";

export function Legend() {
  return (
    <ul className="legend" aria-label="Emotion colours">
      {Object.entries(EMOTIONS).map(([label, e]) => (
        <li key={label}>
          <span className="swatch" style={{ background: e.color }} />
          {e.emoji} {label}
        </li>
      ))}
    </ul>
  );
}
