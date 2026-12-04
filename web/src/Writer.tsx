import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fontBytes, loadFontFace } from "./font";
import {
  INKS,
  PAPERS,
  SIZE_MAX,
  SIZE_MIN,
  TEXT_W,
  lineHeight,
  linesPerPage,
  normaliseText,
  type Ink,
  type Paper,
} from "./page";
import type { Shaper } from "./shape";
import { loadSaved, save } from "./storage";
import { InkDots, WakeSlider } from "./controls";

const spring = { type: "spring", stiffness: 420, damping: 30 } as const;
const inkOptions = (Object.keys(INKS) as Ink[]).map((k) => ({ value: k, ...INKS[k] }));
const paperOptions = (Object.keys(PAPERS) as Paper[]).map((k) => ({ value: k, ...PAPERS[k] }));

function today() {
  const d = new Date();
  const weekday = d.toLocaleDateString("en-ZA", { weekday: "long" });
  const month = d.toLocaleDateString("en-ZA", { month: "long" });
  return `${weekday} ${d.getDate()} ${month} ${d.getFullYear()}`;
}
const iconUrl = `${import.meta.env.BASE_URL}favicon.svg`;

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

/**
 * The whole screen is the paper. The writing column is the PDF's text block scaled to the
 * window, so lines wrap where they will in the PDF, and the line you're on stays in the middle
 * of the screen like a typewriter.
 */
export default function Writer() {
  const initial = useMemo(loadSaved, []);
  const [text, setText] = useState(initial.text);
  const [size, setSize] = useState(initial.size);
  const [ink, setInk] = useState<Ink>(initial.ink);
  const [paper, setPaper] = useState<Paper>(initial.paper);
  const date = useMemo(today, []);
  const [lines, setLines] = useState(1);
  const [immersive, setImmersive] = useState(false);
  const [fontReady, setFontReady] = useState(false);
  const [exportState, setExportState] = useState<ExportState>("idle");
  const [sel, setSel] = useState({ pos: initial.text.length, collapsed: true, focused: false });
  const [caret, setCaret] = useState({ x: 0, y: 0, h: 0, w: 2 });
  const [typing, setTyping] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const mirrorRef = useRef<HTMLDivElement>(null);
  const areaRef = useRef<HTMLTextAreaElement>(null);
  const anchorRef = useRef<HTMLSpanElement>(null);
  const nextRef = useRef<HTMLSpanElement>(null);
  const lastPointer = useRef<{ x: number; y: number } | null>(null);
  const typingTimer = useRef<number>(0);
  const firstCentre = useRef(true);

  useEffect(() => {
    loadFontFace()
      .then(() => setFontReady(true))
      .catch(() => setFontReady(true));
    const a = areaRef.current;
    if (a && window.matchMedia("(pointer: fine)").matches) {
      a.focus({ preventScroll: true });
      a.setSelectionRange(a.value.length, a.value.length);
    }
  }, []);

  // Follow the textarea's selection so the custom caret can be drawn.
  useEffect(() => {
    const read = () => {
      const a = areaRef.current;
      if (!a) return;
      setSel({
        pos: a.selectionEnd,
        collapsed: a.selectionStart === a.selectionEnd,
        focused: document.activeElement === a,
      });
    };
    document.addEventListener("selectionchange", read);
    const a = areaRef.current;
    a?.addEventListener("focus", read);
    a?.addEventListener("blur", read);
    a?.addEventListener("select", read);
    return () => {
      document.removeEventListener("selectionchange", read);
      a?.removeEventListener("focus", read);
      a?.removeEventListener("blur", read);
      a?.removeEventListener("select", read);
    };
  }, []);

  // Autosave (debounced).
  useEffect(() => {
    const t = setTimeout(() => save({ text, size, ink, paper }), 300);
    return () => clearTimeout(t);
  }, [text, size, ink, paper]);

  // The paper colour fills the whole window, including overscroll and the browser chrome.
  useEffect(() => {
    const hex = PAPERS[paper].hex;
    document.documentElement.style.setProperty("--page-bg", hex);
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", hex);
    return () => {
      document.documentElement.style.removeProperty("--page-bg");
    };
  }, [paper]);

  const L = lineHeight(size);
  const perPage = linesPerPage(size);

  // Count the wrapped lines from the mirror so the PDF page breaks can be marked.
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

  // Place the caret from a hidden copy of the text with an empty marker at the selection,
  // then scroll so that line sits in the middle of the screen.
  const pos = Math.min(sel.pos, text.length);
  useLayoutEffect(() => {
    const a = anchorRef.current;
    const n = nextRef.current;
    const area = areaRef.current;
    if (!a || !n || !area) return;
    const fs = parseFloat(getComputedStyle(a).fontSize);
    let x = a.offsetLeft;
    let top = a.offsetTop;
    const next = text[pos];
    // At a soft wrap the caret belongs at the start of the next line, like the native one.
    if (next && next !== "\n" && n.offsetTop > top + 1) {
      x = n.offsetLeft;
      top = n.offsetTop;
    }
    const baseline = top + 0.8 * fs;
    // Snap to device pixels so the bar is crisp, never smeared across two pixel columns.
    const dpr = window.devicePixelRatio || 1;
    const snap = (v: number) => Math.round(v * dpr) / dpr;
    const w = Math.max(2, Math.round(fs * 0.055 * dpr) / dpr);
    setCaret({ x: snap(x - w / 2), y: snap(baseline - 0.78 * fs), h: snap(0.98 * fs), w });

    if (!fontReady || !sel.collapsed) return;
    if (!sel.focused && !firstCentre.current) return;
    const lineMiddle = area.getBoundingClientRect().top + baseline - 0.3 * fs;
    const delta = lineMiddle - window.innerHeight / 2;
    if (Math.abs(delta) < 2) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollBy({ top: delta, behavior: firstCentre.current || reduce ? "auto" : "smooth" });
    firstCentre.current = false;
  }, [pos, text, size, fontReady, lines, sel.collapsed, sel.focused]);

  const pages = Math.max(1, Math.ceil(lines / perPage));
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
      const bytes = await buildPdf(text, { size, ink, paper }, shaper);
      const d = new Date();
      const stamp = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      download(bytes, `journal-${stamp}.pdf`);
      setExportState("done");
      const missing = [...new Set(text.replace(/\s/g, ""))].filter((c) =>
        shaper.shape(c).glyphs.some((g) => g.gid === 0),
      );
      if (missing.length) {
        setNotice(`Not in the font, so left out of the PDF: ${missing.join(" ")}`);
        setTimeout(() => setNotice(null), 6000);
      }
    } catch (err) {
      console.error(err);
      setExportState("error");
    }
    setTimeout(() => setExportState("idle"), 2200);
  };

  const columnStyle = {
    "--fs": size,
    "--lh": L,
    "--ink": INKS[ink].hex,
    "--tw": TEXT_W,
  } as React.CSSProperties;

  // Clicking the paper outside the text puts you back at the end of what you've written.
  const onPaperDown = (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse") wake();
    const a = areaRef.current;
    if (!a || e.target === a || (e.target as HTMLElement).closest(".toolbar, .topbar")) return;
    e.preventDefault();
    a.focus({ preventScroll: true });
    a.setSelectionRange(a.value.length, a.value.length);
  };

  return (
    <div
      className={immersive ? "writer immersive" : "writer"}
      style={{ "--paper": PAPERS[paper].hex } as React.CSSProperties}
      onPointerMove={onPointerMove}
      onPointerDown={onPaperDown}
    >
      <motion.header
        className="topbar"
        animate={{ opacity: immersive ? 0 : 1, y: immersive ? -8 : 0 }}
        transition={spring}
      >
        <span className="brand">
          <img src={iconUrl} alt="" width={22} height={22} />
          <span className="sr-only">Journal, </span>
          {date}
        </span>
        <span className="stats" aria-live="polite">
          {words} {words === 1 ? "word" : "words"} · {pages} {pages === 1 ? "page" : "pages"}
        </span>
      </motion.header>

      <main className="paper">
        <div className={fontReady ? "column-wrap ready" : "column-wrap"}>
          <div className="column" style={columnStyle}>
            <div className="grow">
              {Array.from({ length: pages - 1 }, (_, i) => (
                <div
                  key={i}
                  className="page-break"
                  style={{ top: `calc(${(i + 1) * perPage * L} * var(--u))` }}
                  aria-hidden="true"
                >
                  <span>page {i + 2}</span>
                </div>
              ))}
              <div ref={mirrorRef} className="mirror" aria-hidden="true">
                {text + "​"}
              </div>
              <div className="mirror" aria-hidden="true">
                {text.slice(0, pos)}
                <span ref={anchorRef} />
                <span ref={nextRef}>{text.slice(pos, pos + 1)}</span>
                {text.slice(pos + 1) + "​"}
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
                onKeyDown={(e) => {
                  if (e.key === "Escape") setImmersive((v) => !v);
                }}
                onChange={(e) => {
                  setImmersive(true);
                  setTyping(true);
                  window.clearTimeout(typingTimer.current);
                  typingTimer.current = window.setTimeout(() => setTyping(false), 650);
                  const v = normaliseText(e.target.value);
                  if (v !== e.target.value) {
                    const p = e.target.selectionStart - (e.target.value.length - v.length);
                    setText(v);
                    requestAnimationFrame(() => areaRef.current?.setSelectionRange(p, p));
                  } else setText(v);
                }}
              />
              {sel.focused && sel.collapsed && (
                <span
                  className={typing ? "caret typing" : "caret"}
                  aria-hidden="true"
                  style={{
                    transform: `translate(${caret.x}px, ${caret.y}px)`,
                    width: caret.w,
                    height: caret.h,
                  }}
                />
              )}
            </div>
          </div>
        </div>
      </main>
      <div className="fade fade-top" aria-hidden="true" />
      <div className="fade fade-bottom" aria-hidden="true" />

      <motion.div
        className="toolbar"
        role="toolbar"
        aria-label="Page settings"
        animate={{ opacity: immersive ? 0 : 1, y: immersive ? 18 : 0, scale: immersive ? 0.98 : 1 }}
        transition={spring}
        onFocus={wake}
      >
        <WakeSlider label="Size" value={size} min={SIZE_MIN} max={SIZE_MAX} unit="points" onChange={setSize} />
        <span className="divider" aria-hidden="true" />
        <InkDots label="Ink colour" value={ink} options={inkOptions} onChange={setInk} />
        <span className="divider" aria-hidden="true" />
        <InkDots kind="paper" label="Paper colour" value={paper} options={paperOptions} onChange={setPaper} />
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
      <AnimatePresence>
        {notice && (
          <motion.div
            className="toast"
            role="status"
            initial={{ opacity: 0, y: 12, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.98 }}
            transition={spring}
          >
            {notice}
          </motion.div>
        )}
      </AnimatePresence>
      <span className="sr-only" aria-live="polite">
        {exportState === "done" ? "PDF downloaded" : exportState === "error" ? "Export failed" : ""}
      </span>
    </div>
  );
}
