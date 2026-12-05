// Decorative pixel scene in the Mistral style: stacked blocks, a diamond, our sentinel tower
// (beacon blinks) and a red "anomaly" sprite that walks the floor. Pure CSS motion, see globals.css.

const TOWER = ["..OOOO..", ".CCCCCC.", "..C..C..", "..CCCC..", "..C.CC..", "..CCCC..", "..CCCC..", ".CCCCCC.", ".CC..CC.", "CCCCCCCC"];
const GHOST = [".RRRRR.", "RRRRRRR", "RWRRWRR", "RRRRRRR", "RRRRRRR", "RR.R.RR"];
const FILL: Record<string, string> = { C: "#f6f5ee", O: "#ff8205", R: "#ef4136", W: "#f6f5ee" };

function Sprite({ rows, cell, className = "", blink }: { rows: string[]; cell: number; className?: string; blink?: string }) {
  return (
    <svg className={`px ${className}`} width={rows[0].length * cell} height={rows.length * cell} viewBox={`0 0 ${rows[0].length} ${rows.length}`} aria-hidden>
      {rows.flatMap((r, y) =>
        [...r].map((c, x) =>
          c === "." ? null : <rect key={`${x}-${y}`} x={x} y={y} width={1.02} height={1.02} fill={FILL[c]} className={c === blink ? "px-blink" : undefined} />,
        ),
      )}
    </svg>
  );
}

export default function PixelScene({ variant = "hero", alarm = false }: { variant?: "hero" | "band"; alarm?: boolean }) {
  const b = variant === "hero" ? 120 : 56; // block size
  const cell = variant === "hero" ? 6 : 4;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      {/* left stack */}
      <div className="absolute bottom-0 left-0 flex items-end">
        <div className="flex flex-col">
          <div className="px-bob relative flex justify-center" style={{ marginBottom: 0 }}>
            <Sprite rows={TOWER} cell={cell} blink="O" />
          </div>
          <div className="px-rise" style={{ width: b, height: b, background: "#ffa200", animationDelay: "0.2s" }} />
          <div className="px-rise" style={{ width: b, height: b, background: "#ff3326" }} />
        </div>
        <div className="px-rise" style={{ width: b / 2, height: b / 2, background: "#ffa200", animationDelay: "0.4s" }} />
      </div>
      {/* right stack */}
      <div className="absolute bottom-0 right-0 flex items-end">
        <div className="px-rise" style={{ width: b, height: b, background: "#ff3326", animationDelay: "0.3s" }} />
        <div className="flex flex-col items-center">
          <div className={`px-diamond mb-6 ${alarm ? "px-alarm" : ""}`} style={{ width: b * 0.6, height: b * 0.6, background: "#ff3326" }} />
          <div className="px-rise" style={{ width: b, height: b, background: "#ffa200", animationDelay: "0.1s" }} />
        </div>
      </div>
      {/* anomaly walking the floor */}
      <div className="absolute bottom-0 left-0 w-full">
        <div className="px-walk" style={{ marginLeft: b * 1.6 }}>
          <Sprite rows={GHOST} cell={cell} className="px-bob" />
        </div>
      </div>
    </div>
  );
}

export function PixelBands() {
  return (
    <div className="px-bands" aria-hidden>
      <i /><i /><i />
    </div>
  );
}
