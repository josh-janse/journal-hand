// Draws the favicon and app icon from the font's own glyphs: bun scripts/make-icons.ts
// Writes public/favicon.svg; render PNGs with: magick -background none public/favicon.svg -resize 180x180 public/apple-touch-icon.png
import * as hb from "harfbuzzjs";
import { readFileSync, writeFileSync } from "fs";
import { fileURLToPath } from "url";
import { createShaper } from "../src/shape";

const TEXT = process.argv[2] ?? "a";
const out = process.argv[3] ?? fileURLToPath(new URL("../public/favicon.svg", import.meta.url));
const bytes = readFileSync(new URL("../../fonts/JournalHand-Regular.otf", import.meta.url));
const shaper = await createShaper(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer, hb);

// Shape the text, then fit its ink box into the tile.
const { glyphs } = shaper.shape(TEXT);
const nums = (d: string) => (d.match(/-?\d*\.?\d+/g) ?? []).map(Number);
let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
const parts = glyphs.map((g) => {
  const d = shaper.path(g.gid);
  const n = nums(d);
  for (let i = 0; i < n.length; i += 2) {
    x0 = Math.min(x0, n[i] + g.x); x1 = Math.max(x1, n[i] + g.x);
    y0 = Math.min(y0, n[i + 1]); y1 = Math.max(y1, n[i + 1]);
  }
  return `<path transform="translate(${g.x} 0)" d="${d}"/>`;
});
const T = 512, pad = 92;
const s = Math.min((T - 2 * pad) / (x1 - x0), (T - 2 * pad) / (y1 - y0));
const tx = (T - (x1 - x0) * s) / 2 - x0 * s;
const ty = (T + (y1 - y0) * s) / 2 + y0 * s;
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${T} ${T}">
<rect width="${T}" height="${T}" rx="116" fill="#1d2b5e"/>
<g fill="#faf4e6" transform="translate(${tx.toFixed(1)} ${ty.toFixed(1)}) scale(${s.toFixed(4)} ${(-s).toFixed(4)})">${parts.join("")}</g>
</svg>
`;
writeFileSync(out, svg);
console.log("wrote", out);
