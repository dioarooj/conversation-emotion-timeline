// A small box that follows the mouse and shows details about what is under it.
import type { ReactNode } from "react";

export type TooltipState = { x: number; y: number; content: ReactNode } | null;

export function Tooltip({ tip }: { tip: TooltipState }) {
  if (!tip) return null;
  return (
    <div className="tooltip" role="tooltip" style={{ left: tip.x, top: tip.y }}>
      {tip.content}
    </div>
  );
}
