// Toolbar controls in the bencho.dev spirit: tick slider and ink dots.
import { motion } from "motion/react";
import { useId } from "react";

const spring = { type: "spring", stiffness: 520, damping: 32, mass: 0.7 } as const;

export function TickSlider(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  unit?: string;
  onChange: (v: number) => void;
}) {
  const { label, value, min, max, unit, onChange } = props;
  const id = useId();
  const ticks = [];
  for (let v = min; v <= max; v++) ticks.push(v);
  return (
    <div className="tick-slider">
      <label htmlFor={id} className="control-label">
        {label}
      </label>
      <div className="tick-track">
        <div className="ticks" aria-hidden="true">
          {ticks.map((v) => (
            <motion.span
              key={v}
              className={v <= value ? "tick on" : "tick"}
              animate={{ scaleY: v === value ? 1.45 : 1 }}
              transition={spring}
            />
          ))}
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
      <motion.output
        key={value}
        htmlFor={id}
        className="tick-value"
        initial={{ y: -5, opacity: 0.4 }}
        animate={{ y: 0, opacity: 1 }}
        transition={spring}
      >
        {value}
      </motion.output>
    </div>
  );
}

export function InkDots<T extends string>(props: {
  label: string;
  value: T;
  options: { value: T; label: string; hex: string }[];
  onChange: (v: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="ink-dots">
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
              aria-label={`${o.label} ink`}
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
