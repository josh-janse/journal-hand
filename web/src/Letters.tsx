// Hidden page (#/letters): every glyph in the font, read at runtime so it follows rebuilds.
import { AnimatePresence, motion } from "motion/react";
import { parse, type Font, type Glyph } from "opentype.js";
import { useEffect, useMemo, useRef, useState } from "react";
import { fontBytes } from "./font";

const FORMS = [
  { suffix: "", label: "none" },
  { suffix: ".x", label: "exit" },
  { suffix: ".l", label: "low lead-in" },
  { suffix: ".lx", label: "low + exit" },
  { suffix: ".h", label: "high lead-in" },
  { suffix: ".hx", label: "high + exit" },
];
const DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
const spring = { type: "spring", stiffness: 420, damping: 32 } as const;

interface Item {
  glyph: Glyph;
  name: string;
  path: string;
  xMin: number;
  xMax: number;
  yMin: number;
  yMax: number;
  adv: number;
}

interface Groups {
  lower: { key: string; forms: (Item | null)[] }[];
  ligs: { key: string; forms: (Item | null)[] }[];
  caps: Item[];
  digits: Item[];
  punct: Item[];
  other: Item[];
  all: Item[];
}

function toItem(g: Glyph): Item {
  const bb = g.getBoundingBox();
  const adv = g.advanceWidth ?? 0;
  return {
    glyph: g,
    name: g.name ?? `gid${g.index}`,
    // y flipped for SVG: 1 unit = 1 font unit.
    path: g.getPath(0, 0, 1000).toPathData(1),
    xMin: Math.min(bb.x1, 0),
    xMax: Math.max(bb.x2, adv),
    yMin: bb.y1,
    yMax: bb.y2,
    adv,
  };
}

function group(font: Font): Groups {
  const byName = new Map<string, Item>();
  for (let i = 0; i < font.glyphs.length; i++) {
    const it = toItem(font.glyphs.get(i));
    byName.set(it.name, it);
  }
  const used = new Set<string>([".notdef", "space"]);
  const take = (n: string) => {
    const it = byName.get(n) ?? null;
    if (it) used.add(n);
    return it;
  };
  const names = [...byName.keys()];
  const lower = names
    .filter((n) => /^[a-z]$/.test(n))
    .sort()
    .map((key) => ({ key, forms: FORMS.map((f) => take(key + f.suffix)) }));
  const ligs = names
    .filter((n) => /^[a-z]_[a-z]$/.test(n))
    .map((key) => ({ key, forms: FORMS.map((f) => take(key + f.suffix)) }));
  const caps = names
    .filter((n) => /^[A-Z]$/.test(n))
    .sort()
    .map((n) => take(n)!);
  const digits = DIGITS.map(take).filter((x): x is Item => !!x);
  const punct = names
    .filter((n) => !used.has(n) && byName.get(n)!.glyph.unicode !== undefined)
    .sort((a, b) => (byName.get(a)!.glyph.unicode ?? 0) - (byName.get(b)!.glyph.unicode ?? 0))
    .map((n) => take(n)!);
  const other = names.filter((n) => !used.has(n)).map((n) => take(n)!);
  const all = [
    ...lower.flatMap((r) => r.forms),
    ...ligs.flatMap((r) => r.forms),
    ...caps,
    ...digits,
    ...punct,
    ...other,
  ].filter((x): x is Item => !!x);
  return { lower, ligs, caps, digits, punct, other, all };
}

function GlyphCell(props: { item: Item; width: number; yTop: number; yBot: number; onOpen: (i: Item) => void }) {
  const { item, width, yTop, yBot } = props;
  const cx = (item.xMin + item.xMax) / 2;
  const vb = `${cx - width / 2} ${-yTop} ${width} ${yTop - yBot}`;
  return (
    <motion.button
      type="button"
      className="glyph-cell"
      onClick={() => props.onOpen(item)}
      whileHover={{ y: -2 }}
      whileTap={{ scale: 0.95 }}
      transition={spring}
      aria-label={`Glyph ${item.name}`}
      data-glyph={item.name}
    >
      <svg viewBox={vb} aria-hidden="true">
        <line className="baseline-mark" x1={cx - width / 2} x2={cx + width / 2} y1={0} y2={0} />
        <path className="glyph-ink" d={item.path} />
      </svg>
      <span className="gname">{item.name}</span>
    </motion.button>
  );
}

function Detail(props: { item: Item; font: Font; onClose: () => void; onStep: (d: number) => void }) {
  const { item, font } = props;
  const closeRef = useRef<HTMLButtonElement>(null);
  const os2 = font.tables.os2 as { sxHeight?: number; sCapHeight?: number };
  const xh = os2.sxHeight || 400;
  const cap = os2.sCapHeight || 700;
  const asc = font.ascender;
  const desc = font.descender;
  const x0 = Math.min(item.xMin, 0) - 260;
  const x1 = Math.max(item.xMax, item.adv) + 120;
  const yT = Math.max(item.yMax, asc) + 80;
  const yB = Math.min(item.yMin, desc) - 80;
  const label = (y: number, text: string, cls: string) => (
    <text x={x0 + 16} y={-y - 10} className={`guide-label ${cls}`} fontSize={38} fill="currentColor">
      {text}
    </text>
  );
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") props.onClose();
      else if (e.key === "ArrowRight") props.onStep(1);
      else if (e.key === "ArrowLeft") props.onStep(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props]);
  const u = item.glyph.unicode;
  return (
    <motion.div
      className="backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={(e) => e.target === e.currentTarget && props.onClose()}
    >
      <motion.div
        className="detail"
        role="dialog"
        aria-modal="true"
        aria-labelledby="detail-title"
        initial={{ scale: 0.94, y: 12 }}
        animate={{ scale: 1, y: 0 }}
        exit={{ scale: 0.96, y: 8 }}
        transition={spring}
      >
        <div className="detail-head">
          <div>
            <h2 id="detail-title">{item.name}</h2>
            <span className="sub">Use the arrow keys to step through glyphs</span>
          </div>
          <div className="detail-nav">
            <button type="button" className="icon-button" onClick={() => props.onStep(-1)} aria-label="Previous glyph">
              ←
            </button>
            <button type="button" className="icon-button" onClick={() => props.onStep(1)} aria-label="Next glyph">
              →
            </button>
            <button ref={closeRef} type="button" className="icon-button dark" onClick={props.onClose}>
              Close
            </button>
          </div>
        </div>
        <div className="detail-stage">
          <svg viewBox={`${x0} ${-yT} ${x1 - x0} ${yT - yB}`} role="img" aria-label={`${item.name} with guides`}>
            <g style={{ color: "#b86a3c" }}>
              <line className="guide base" x1={x0} x2={x1} y1={0} y2={0} />
              {label(0, "baseline 0", "")}
            </g>
            <g style={{ color: "#5a83c9" }}>
              <line className="guide xh" x1={x0} x2={x1} y1={-xh} y2={-xh} />
              {label(xh, `x-height ${xh}`, "")}
            </g>
            <g style={{ color: "#8fa6cc" }}>
              <line className="guide cap" x1={x0} x2={x1} y1={-cap} y2={-cap} />
              {label(cap, `cap ${cap}`, "")}
            </g>
            <g style={{ color: "#b4a27c" }}>
              <line className="guide desc" x1={x0} x2={x1} y1={-desc} y2={-desc} />
              {label(desc, `descent ${desc}`, "")}
            </g>
            <g style={{ color: "#3d9a6a" }}>
              <line className="guide adv" x1={0} x2={0} y1={-yT} y2={-yB} />
              <line className="guide adv" x1={item.adv} x2={item.adv} y1={-yT} y2={-yB} />
              <text x={item.adv / 2} y={-yB - 22} textAnchor="middle" className="guide-label" fontSize={38} fill="currentColor">
                advance {item.adv}
              </text>
            </g>
            <path className="glyph-ink" d={item.path} />
          </svg>
        </div>
        <div className="detail-facts">
          <span className="fact">
            <b>Name</b>
            {item.name}
          </span>
          <span className="fact">
            <b>Unicode</b>
            {u !== undefined ? `U+${u.toString(16).toUpperCase().padStart(4, "0")}` : "none (reached by calt or liga)"}
          </span>
          <span className="fact">
            <b>Advance</b>
            {item.adv}
          </span>
          <span className="fact">
            <b>Ink box</b>
            {Math.round(item.glyph.getBoundingBox().x1)} to {Math.round(item.glyph.getBoundingBox().x2)},{" "}
            {Math.round(item.yMin)} to {Math.round(item.yMax)}
          </span>
          <span className="fact">
            <b>Glyph id</b>
            {item.glyph.index}
          </span>
        </div>
      </motion.div>
    </motion.div>
  );
}

function fontVersion(font: Font): string {
  const n = font.names as unknown as Record<string, Record<string, Record<string, string>> | undefined>;
  const v = n.windows?.version?.en ?? n.macintosh?.version?.en ?? n.unicode?.version?.en;
  return typeof v === "string" ? v : "";
}

function extent(items: (Item | null)[]) {
  let w = 0;
  for (const it of items) if (it) w = Math.max(w, it.xMax - it.xMin);
  return w + 80;
}

export default function Letters() {
  const [font, setFont] = useState<Font | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Item | null>(null);
  const lastCell = useRef<HTMLElement | null>(null);

  useEffect(() => {
    document.title = "Journal Hand letters";
    fontBytes()
      .then((b) => setFont(parse(b)))
      .catch((e) => setError(String(e)));
    return () => {
      document.title = "Journal Hand";
    };
  }, []);

  const groups = useMemo(() => (font ? group(font) : null), [font]);
  if (error) return <div className="loading">Could not read the font: {error}</div>;
  if (!font || !groups) return <div className="loading">Reading the font</div>;

  const yTop = font.ascender + 60;
  const yBot = font.descender - 40;
  const onOpen = (i: Item) => {
    lastCell.current = document.activeElement as HTMLElement;
    setOpen(i);
  };
  const onClose = () => {
    setOpen(null);
    requestAnimationFrame(() => lastCell.current?.focus());
  };
  const onStep = (d: number) => {
    if (!open) return;
    const i = groups.all.findIndex((it) => it.name === open.name);
    setOpen(groups.all[(i + d + groups.all.length) % groups.all.length]);
  };

  const formTable = (rows: { key: string; forms: (Item | null)[] }[]) => {
    const w = extent(rows.flatMap((r) => r.forms));
    return (
      <div role="table">
        <div className="form-row header" role="row">
          <span />
          {FORMS.map((f) => (
            <span key={f.suffix} role="columnheader">
              {f.label}
            </span>
          ))}
        </div>
        {rows.map((r) => (
          <div className="form-row" role="row" key={r.key}>
            <span className="row-key" role="rowheader">
              {r.key.replace("_", "")}
            </span>
            {r.forms.map((it, i) =>
              it ? (
                <GlyphCell key={i} item={it} width={w} yTop={yTop} yBot={yBot} onOpen={onOpen} />
              ) : (
                <span key={i} />
              ),
            )}
          </div>
        ))}
      </div>
    );
  };

  const flat = (title: string, items: Item[]) => {
    if (items.length === 0) return null;
    const w = extent(items);
    return (
      <section className="group">
        <h2>
          {title}
          <span>{items.length}</span>
        </h2>
        <div className="glyph-grid">
          {items.map((it) => (
            <GlyphCell key={it.name} item={it} width={w} yTop={yTop} yBot={yBot} onOpen={onOpen} />
          ))}
        </div>
      </section>
    );
  };

  return (
    <main className="letters">
      <header className="letters-head">
        <h1>Journal Hand letters</h1>
        <p>
          {font.glyphs.length} glyphs{fontVersion(font) ? ` · ${fontVersion(font)}` : ""}
        </p>
      </header>
      <section className="group">
        <h2>
          Lowercase<span>{groups.lower.length} letters, six join forms each</span>
        </h2>
        {formTable(groups.lower)}
      </section>
      {groups.ligs.length > 0 && (
        <section className="group">
          <h2>
            Pair ligatures<span>{groups.ligs.length} pairs</span>
          </h2>
          {formTable(groups.ligs)}
        </section>
      )}
      {flat("Capitals", groups.caps)}
      {flat("Digits", groups.digits)}
      {flat("Punctuation", groups.punct)}
      {flat("Other glyphs", groups.other)}
      <AnimatePresence>
        {open && <Detail key="detail" item={open} font={font} onClose={onClose} onStep={onStep} />}
      </AnimatePresence>
    </main>
  );
}
