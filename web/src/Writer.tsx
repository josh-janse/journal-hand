import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fontBytes, loadFontFace } from "./font";
import {
  INKS,
  MARGIN_BOTTOM,
  MARGIN_TOP,
  MARGIN_X,
  PAGE_H,
  PAGE_W,
  SIZE_MAX,
  SIZE_MIN,
  TEXT_W,
  lineHeight,
  linesPerPage,
  normaliseText,
  type Ink,
} from "./page";
import type { Shaper } from "./shape";
import { loadSaved, save } from "./storage";
import { InkDots, TickSlider } from "./controls";

const spring = { type: "spring", stiffness: 420, damping: 30 } as const;
const inkOptions = (Object.keys(INKS) as Ink[]).map((k) => ({ value: k, ...INKS[k] }));

let shaperPromise: Promise<Shaper> | null = null;
function getShaper() {
  shaperPromise ??= Promise.all([fontBytes(), import("./shape")]).then(([buf, m]) => m.createShaper(buf));
  return shaperPromise;
}

function download(bytes: Uint8Array, name: string) {
  const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: "application/pdf" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

type ExportState = "idle" | "working" | "done" | "error";

export default function Writer() {
  const initial = useMemo(loadSaved, []);
  const [text, setText] = useState(initial.text);
  const [size, setSize] = useState(initial.size);
  const [ink, setInk] = useState<Ink>(initial.ink);
  const [lines, setLines] = useState(1);
  const [immersive, setImmersive] = useState(false);
  const [fontReady, setFontReady] = useState(false);
  const [exportState, setExportState] = useState<ExportState>("idle");
  const mirrorRef = useRef<HTMLDivElement>(null);
  const areaRef = useRef<HTMLTextAreaElement>(null);
  const lastPointer = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    loadFontFace()
      .then(() => setFontReady(true))
      .catch(() => setFontReady(true));
    if (window.matchMedia("(pointer: fine)").matches) areaRef.current?.focus({ preventScroll: true });
  }, []);

  // Autosave (debounced).
  useEffect(() => {
    const t = setTimeout(() => save({ text, size, ink }), 300);
    return () => clearTimeout(t);
  }, [text, size, ink]);

  const L = lineHeight(size);
  const perPage = linesPerPage(size);

  // Count the wrapped lines from the mirror so the sheet grows and page breaks can be marked.
  useLayoutEffect(() => {
    const el = mirrorRef.current;
    if (!el) return;
    const measure = () => {
      const lpx = parseFloat(getComputedStyle(el).lineHeight);
      if (lpx > 0) setLines(Math.max(1, Math.round(el.getBoundingClientRect().height / lpx)));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [fontReady]);

  const pages = Math.max(1, Math.ceil(lines / perPage));
  const sheetH = Math.max(PAGE_H, MARGIN_TOP + lines * L + MARGIN_BOTTOM + L);
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  const wake = useCallback(() => setImmersive(false), []);
  const onPointerMove = (e: React.PointerEvent) => {
    const p = lastPointer.current;
    lastPointer.current = { x: e.clientX, y: e.clientY };
    if (p && Math.hypot(e.clientX - p.x, e.clientY - p.y) > 3) wake();
  };

  const onExport = async () => {
    if (exportState === "working") return;
    setExportState("working");
    try {
      const [shaper, { buildPdf }] = await Promise.all([getShaper(), import("./pdf")]);
      const bytes = await buildPdf(text, { size, ink }, shaper);
      const d = new Date();
      const stamp = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      download(bytes, `journal-${stamp}.pdf`);
      setExportState("done");
    } catch (err) {
      console.error(err);
      setExportState("error");
    }
    setTimeout(() => setExportState("idle"), 2200);
  };

  const sheetStyle = {
    "--h": sheetH,
    "--fs": size,
    "--lh": L,
    "--ink": INKS[ink].hex,
    "--mx": MARGIN_X,
    "--mt": MARGIN_TOP,
    "--mb": MARGIN_BOTTOM,
    "--tw": TEXT_W,
    "--pw": PAGE_W,
  } as React.CSSProperties;

  return (
    <div
      className={immersive ? "writer immersive" : "writer"}
      onPointerMove={onPointerMove}
      onPointerDown={(e) => {
        if (e.pointerType !== "mouse" && e.target !== areaRef.current) wake();
      }}
    >
      <motion.header
        className="topbar"
        animate={{ opacity: immersive ? 0 : 1, y: immersive ? -8 : 0 }}
        transition={spring}
      >
        <span className="brand">Journal Hand</span>
        <span className="stats" aria-live="polite">
          {words} {words === 1 ? "word" : "words"} · {pages} {pages === 1 ? "page" : "pages"}
        </span>
      </motion.header>

      <main className="desk">
        <div className="sheet-wrap">
          <div className={fontReady ? "sheet ready" : "sheet"} style={sheetStyle}>
            <svg
              className="sheet-marks"
              viewBox={`0 0 ${PAGE_W} ${sheetH}`}
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              {Array.from({ length: pages - 1 }, (_, i) => {
                const y = MARGIN_TOP + (i + 1) * perPage * L;
                return (
                  <g key={i} className="page-break">
                    <line x1={10} x2={MARGIN_X - 14} y1={y} y2={y} />
                    <line x1={PAGE_W - MARGIN_X + 14} x2={PAGE_W - 10} y1={y} y2={y} />
                    <text x={12} y={y - 4}>
                      page {i + 2}
                    </text>
                  </g>
                );
              })}
            </svg>
            <div className="grow">
              <div ref={mirrorRef} className="mirror" aria-hidden="true">
                {text + "​"}
              </div>
              <textarea
                ref={areaRef}
                className="page-text"
                value={text}
                aria-label="Your page"
                placeholder="Start writing..."
                spellCheck={false}
                autoCorrect="off"
                autoCapitalize="sentences"
                onChange={(e) => {
                  setImmersive(true);
                  const v = normaliseText(e.target.value);
                  if (v !== e.target.value) {
                    const pos = e.target.selectionStart - (e.target.value.length - v.length);
                    setText(v);
                    requestAnimationFrame(() => areaRef.current?.setSelectionRange(pos, pos));
                  } else setText(v);
                }}
              />
            </div>
          </div>
        </div>
      </main>

      <motion.div
        className="toolbar"
        role="toolbar"
        aria-label="Page settings"
        animate={{ opacity: immersive ? 0 : 1, y: immersive ? 18 : 0, scale: immersive ? 0.98 : 1 }}
        transition={spring}
        onFocus={wake}
      >
        <TickSlider label="Size" value={size} min={SIZE_MIN} max={SIZE_MAX} unit="points" onChange={setSize} />
        <span className="divider" aria-hidden="true" />
        <InkDots label="Ink colour" value={ink} options={inkOptions} onChange={setInk} />
        <motion.button
          type="button"
          className="pill-button"
          onClick={onExport}
          whileHover={{ scale: 1.03 }}
          whileTap={{ scale: 0.95 }}
          transition={spring}
          aria-busy={exportState === "working"}
        >
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.span
              key={exportState}
              initial={{ y: 12, opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: -12, opacity: 0 }}
              transition={spring}
            >
              {exportState === "working"
                ? "Preparing..."
                : exportState === "done"
                  ? "Saved"
                  : exportState === "error"
                    ? "Try again"
                    : "Export PDF"}
            </motion.span>
          </AnimatePresence>
        </motion.button>
      </motion.div>
      <span className="sr-only" aria-live="polite">
        {exportState === "done" ? "PDF downloaded" : exportState === "error" ? "Export failed" : ""}
      </span>
    </div>
  );
}

