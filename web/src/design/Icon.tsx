// Drafting icon set: 16-unit grid, 1.5 stroke, square caps and mitred joins, like pen work on a drawing.
// Solid glyphs (transport) are filled; everything else is linework in currentColor.
import type { SVGProps } from "react";

const STROKE: Record<string, string> = {
  undo: "M6 4.5 3 7.5l3 3M3 7.5h6.5a3 3 0 0 1 0 6H7",
  redo: "m10 4.5 3 3-3 3M13 7.5H6.5a3 3 0 0 0 0 6H9",
  move: "M8 2v12M2 8h12M8 2 6.2 3.8M8 2l1.8 1.8M8 14l-1.8-1.8M8 14l1.8-1.8M2 8l1.8-1.8M2 8l1.8 1.8M14 8l-1.8-1.8M14 8l-1.8 1.8",
  rotate: "M13 8.5A5 5 0 1 1 11.2 4.2M13 2.5v3.5H9.5",
  world: "M8 2.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM2.5 8h11M8 2.5c-2.2 2.4-2.2 8.6 0 11M8 2.5c2.2 2.4 2.2 8.6 0 11",
  local: "M8 13.5V8m0 0 4.8-2.7M8 8 3.2 5.3M8 2.5l4.8 2.8v5.4L8 13.5l-4.8-2.8V5.3Z",
  save: "M3 2.5h8l2 2v9H3ZM5.5 2.5v3h5v-3M5.5 13.5V9.5h5v4",
  code: "M6 4 2.5 8 6 12M10 4l3.5 4-3.5 4",
  layout: "M2.5 3h11v10h-11ZM6.5 3v10M6.5 8.5h7",
  theme: "M8 2.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11Z",
  plus: "M8 3v10M3 8h10",
  search: "M7 2.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9ZM10.2 10.2 13.5 13.5",
};

const FILL: Record<string, string> = {
  play: "M5 3.2v9.6L12.6 8Z",
  pause: "M4.3 3.5h2.6v9H4.3ZM9.1 3.5h2.6v9H9.1Z",
  step: "M3.5 3.5v9L9.5 8ZM10.6 3.5h2v9h-2Z",
  stop: "M4 4h8v8H4Z",
  theme: "M8 2.5a5.5 5.5 0 0 0 0 11Z",
};

export type IconName = keyof typeof STROKE | keyof typeof FILL;

export function Icon({ name, size = 16, ...rest }: { name: IconName; size?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className="icon" {...rest}>
      {STROKE[name] && (
        <path d={STROKE[name]} fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="square"
          strokeLinejoin="miter" />
      )}
      {FILL[name] && <path d={FILL[name]} fill="currentColor" />}
    </svg>
  );
}

/** The Genesis Studio mark: a registration target, the alignment symbol printed on every drawing sheet. */
export function Mark({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" aria-hidden="true" className="mark">
      <circle cx="9" cy="9" r="5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M9 0.5v17M0.5 9h17" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="9" cy="9" r="1.6" fill="var(--gs-color-accent-base)" />
    </svg>
  );
}
