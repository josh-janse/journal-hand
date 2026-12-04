// One page model shared by the screen and the PDF. Everything is in PDF points (1/72 inch),
// so the sheet on screen is the same layout scaled to its width.

export const PAGE_W = 595.28; // A4, 210 mm
export const PAGE_H = 841.89; // A4, 297 mm
export const MARGIN_X = 62; // about 22 mm
export const MARGIN_TOP = 76;
export const MARGIN_BOTTOM = 56;
export const TEXT_W = PAGE_W - MARGIN_X * 2;

// Font metrics (pinned in @font-face with ascent/descent overrides so every browser agrees).
export const UPM = 1000;
export const ASCENT = 800;
export const DESCENT = 420;

export const SIZE_MIN = 14;
export const SIZE_MAX = 36;
export const SIZE_DEFAULT = 22;
export const LINE_RATIO = 1.6;

// The entry date sits in the top-left corner of the first PDF page, in the margin above the text.
export const DATE_SIZE = 16;
export const DATE_BASELINE = 44; // from the top of the page

/** A date as day.month.year, e.g. 4.12.26. */
export function shortDate(d = new Date()) {
  return `${d.getDate()}.${d.getMonth() + 1}.${String(d.getFullYear()).slice(-2)}`;
}

export type Ink = "navy" | "black" | "sepia" | "teal";

export const INKS: Record<Ink, { label: string; hex: string }> = {
  navy: { label: "Navy", hex: "#1d2b5e" },
  black: { label: "Black", hex: "#1c1c22" },
  sepia: { label: "Sepia", hex: "#5a3a22" },
  teal: { label: "Teal", hex: "#14514f" },
};

export type Paper = "cream" | "white" | "stone" | "sage";

export const PAPERS: Record<Paper, { label: string; hex: string }> = {
  cream: { label: "Cream", hex: "#faf4e6" },
  white: { label: "White", hex: "#ffffff" },
  stone: { label: "Stone", hex: "#ecebe6" },
  sage: { label: "Sage", hex: "#e9eee3" },
};

export interface Settings {
  size: number;
  ink: Ink;
  paper: Paper;
}

export function lineHeight(size: number) {
  return Math.round(size * LINE_RATIO * 100) / 100;
}

/** Distance from the top of a line box to its baseline (CSS half-leading model). */
export function baselineOffset(size: number) {
  const L = lineHeight(size);
  return (L - ((ASCENT + DESCENT) / UPM) * size) / 2 + (ASCENT / UPM) * size;
}

export function linesPerPage(size: number) {
  return Math.floor((PAGE_H - MARGIN_TOP - MARGIN_BOTTOM) / lineHeight(size));
}

/** Map characters the font lacks to ones it has. */
export function normaliseText(s: string) {
  return s
    .replace(/[‘’‚′]/g, "'")
    .replace(/[“”„″]/g, '"')
    .replace(/…/g, "...")
    .replace(/[–−]/g, "-")
    .replace(/ /g, " ")
    .replace(/\t/g, "    ")
    .replace(/\r\n?/g, "\n");
}
