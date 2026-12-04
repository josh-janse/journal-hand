import { INKS, PAPERS, SIZE_DEFAULT, SIZE_MAX, SIZE_MIN, type Ink, type Paper, type Settings } from "./page";

const KEY = "journal-hand:v1";

export interface Saved extends Settings {
  text: string;
}

export const DEFAULTS: Saved = { text: "", size: SIZE_DEFAULT, ink: "navy", paper: "cream" };

export function loadSaved(): Saved {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return DEFAULTS;
    const v = JSON.parse(raw) as Partial<Saved>;
    return {
      text: typeof v.text === "string" ? v.text : "",
      size:
        typeof v.size === "number" && v.size >= SIZE_MIN && v.size <= SIZE_MAX ? Math.round(v.size) : SIZE_DEFAULT,
      ink: v.ink && v.ink in INKS ? (v.ink as Ink) : "navy",
      paper: typeof v.paper === "string" && v.paper in PAPERS ? (v.paper as Paper) : "cream",
    };
  } catch {
    return DEFAULTS;
  }
}

export function save(v: Saved) {
  try {
    localStorage.setItem(KEY, JSON.stringify(v));
  } catch {
    // Private mode or storage full: keep working without saving.
  }
}
