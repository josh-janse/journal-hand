// Toolbar controls in the bencho.dev spirit: a thumbless "wake" slider with a rolling counter,
// and ink dots.
import { motion } from "motion/react";
import { useId, useRef, useState } from "react";

const spring = { type: "spring", stiffness: 520, damping: 32, mass: 0.7 } as const;
const roll = { type: "spring", stiffness: 380, damping: 30 } as const;

/** Digits that roll into place like a mechanical counter. */
export function RollingNumber({ value }: { value: number }) {
  const digits = String(value).split("");
  return (
    <span className="rolling" aria-hidden="true">
      {digits.map((d, i) => (
        <span key={digits.length - i} className="roll-slot">
          <motion.span className="roll-strip" initial={false} animate={{ y: `${-Number(d) * 10}%` }} transition={roll}>
            {"0123456789".split("").map((n) => (
              <span key={n}>{n}</span>
            ))}
          </motion.span>
        </span>
      ))}
    </span>
  );
}

/**
 * Thumbless range slider: a row of ticks, filled up to the value. Ticks near the pointer swell
 * like a wake; at rest a small wake sits on the current value. A native range input on top
 * handles dragging, keys and screen readers.
 */
export function WakeSlider(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  unit?: string;
  onChange: (v: number) => void;
}) {
  const { label, value, min, max, unit, onChange } = props;
  const id = useId();
  const trackRef = useRef<HTMLDivElement>(null);
  const [pointer, setPointer] = useState<number | null>(null);
  const count = max - min + 1;
  const centre = pointer ?? value - min;
  const amp = pointer === null ? 0.55 : 1;

  const onMove = (e: React.PointerEvent) => {
    const r = trackRef.current?.getBoundingClientRect();
    if (!r) return;
    setPointer(Math.max(0, Math.min(count - 1, ((e.clientX - r.left) / r.width) * (count - 1))));
  };

  return (
    <div className="tick-slider">
      <label htmlFor={id} className="control-label">
        {label}
      </label>
      <div
        ref={trackRef}
        className="tick-track"
        onPointerMove={onMove}
        onPointerDown={onMove}
        onPointerLeave={() => setPointer(null)}
      >
        <div className="ticks" aria-hidden="true">
          {Array.from({ length: count }, (_, i) => {
            const d = i - centre;
            const swell = amp * Math.exp(-(d * d) / 4.5);
            return (
              <motion.span
                key={i}
                className={i + min <= value ? "tick on" : "tick"}
                animate={{ scaleY: 1 + swell * 0.9 }}
                transition={spring}
              />
            );
          })}
        </div>
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          step={1}
          value={value}
          aria-valuetext={`${value}${unit ? ` ${unit}` : ""}`}
          onChange={(e) => onChange(Number(e.target.value))}
        />
      </div>
      <output htmlFor={id} className="tick-value">
        <RollingNumber value={value} />
        <span className="sr-only">{value}</span>
        <span className="tick-unit">pt</span>
      </output>
    </div>
  );
}

export function InkDots<T extends string>(props: {
  label: string;
  kind?: "ink" | "paper";
  value: T;
  options: { value: T; label: string; hex: string }[];
  onChange: (v: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className={props.kind === "paper" ? "ink-dots paper-dots" : "ink-dots"}>
      <legend className="sr-only">{props.label}</legend>
      {props.options.map((o) => {
        const checked = o.value === props.value;
        return (
          <label key={o.value} className={checked ? "dot on" : "dot"} title={o.label}>
            <input
              type="radio"
              name={name}
              value={o.value}
              checked={checked}
              aria-label={`${o.label} ${props.kind === "paper" ? "paper" : "ink"}`}
              onChange={() => props.onChange(o.value)}
            />
            <motion.span
              className="dot-fill"
              style={{ background: o.hex }}
              animate={{ scale: checked ? 1 : 0.72 }}
              whileHover={{ scale: checked ? 1.06 : 0.84 }}
              whileTap={{ scale: 0.6 }}
              transition={spring}
            />
          </label>
        );
      })}
    </fieldset>
  );
}
