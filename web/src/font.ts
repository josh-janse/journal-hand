// The font comes straight from ../fonts, so rebuilding it updates the app.
import fontUrl from "../../fonts/JournalHand-Regular.otf?url";

export const FAMILY = "Journal Hand";
let bytesPromise: Promise<ArrayBuffer> | null = null;
let facePromise: Promise<void> | null = null;

export function fontBytes() {
  bytesPromise ??= fetch(fontUrl).then((r) => {
    if (!r.ok) throw new Error(`Font failed to load (${r.status})`);
    return r.arrayBuffer();
  });
  return bytesPromise;
}

/** Registers the webfont with pinned metrics so every browser puts the baseline in the same place. */
export function loadFontFace() {
  facePromise ??= fontBytes().then(async (buf) => {
    const face = new FontFace(FAMILY, buf.slice(0), {
      ascentOverride: "80%",
      descentOverride: "42%",
      lineGapOverride: "0%",
    });
    await face.load();
    document.fonts.add(face);
  });
  return facePromise;
}
