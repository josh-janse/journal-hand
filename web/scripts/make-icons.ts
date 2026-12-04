// Draws the favicon and the share (Open Graph) image from the font's own glyphs, shaped with
// HarfBuzz so joins are real: bun scripts/make-icons.ts
// Writes public/favicon.svg, favicon-32.png, apple-touch-icon.png, icon-512.png and og.png
// (PNGs are rendered with ImageMagick's `magick`).
import * as hb from "harfbuzzjs";
import { execFileSync } from "child_process";
import { readFileSync, writeFileSync } from "fs";
import { fileURLToPath } from "url";
import { createShaper } from "../src/shape";

const pub = (f: string) => fileURLToPath(new URL(`../public/${f}`, import.meta.url));
const bytes = readFileSync(new URL("../../fonts/JournalHand-Regular.otf", import.meta.url));
const shaper = await createShaper(
  bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer,
  hb,
);

const NAVY = "#1d2b5e";
const CREAM = "#faf4e6";
const INK = "#1c1c22";

/** Shaped text as SVG paths (font units, y up) plus its ink box. */
function ink(text: string) {
  const { glyphs } = shaper.shape(text);
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  const paths = glyphs.map((g) => {
    const d = shaper.path(g.gid);
    const n = (d.match(/-?\d*\.?\d+/g) ?? []).map(Number);
    for (let i = 0; i < n.length; i += 2) {
      x0 = Math.min(x0, n[i] + g.x);
      x1 = Math.max(x1, n[i] + g.x);
      y0 = Math.min(y0, n[i + 1]);
      y1 = Math.max(y1, n[i + 1]);
    }
    return `<path transform="translate(${g.x} 0)" d="${d}"/>`;
  });
  return { paths: paths.join(""), x0, x1, y0, y1 };
}

/** Fit text into a box (bw x bh) centred in a W x H canvas. `stroke` thickens it (font units). */
function placed(text: string, W: number, H: number, bw: number, bh: number, fill: string, stroke = 0) {
  const t = ink(text);
  const s = Math.min(bw / (t.x1 - t.x0 + stroke), bh / (t.y1 - t.y0 + stroke));
  const tx = (W - (t.x1 - t.x0) * s) / 2 - t.x0 * s;
  const ty = (H + (t.y1 - t.y0) * s) / 2 + t.y0 * s;
  const st = stroke ? ` stroke="${fill}" stroke-width="${stroke}" stroke-linejoin="round"` : "";
  return `<g fill="${fill}"${st} transform="translate(${tx.toFixed(1)} ${ty.toFixed(1)}) scale(${s.toFixed(4)} ${(-s).toFixed(4)})">${t.paths}</g>`;
}

// Favicon: the hand's own full stop, black ink on a white tile.
const T = 512;
const favicon = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${T} ${T}">
<rect width="${T}" height="${T}" rx="116" fill="#ffffff"/>
${placed(".", T, T, 250, 250, INK)}
</svg>
`;
writeFileSync(pub("favicon.svg"), favicon);

// Share image: "journal" in navy on cream paper, 1200 x 630.
const og = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630">
<rect width="1200" height="630" fill="${CREAM}"/>
${placed("journal", 1200, 630, 820, 300, NAVY)}
</svg>
`;
const ogSvg = fileURLToPath(new URL("../og.tmp.svg", import.meta.url));
writeFileSync(ogSvg, og);

const magick = (args: string[]) => execFileSync("magick", args, { stdio: "inherit" });
// iOS rounds the corners itself, so the touch icon is full-bleed white.
magick(["-background", "#ffffff", pub("favicon.svg"), "-resize", "180x180", "-flatten", pub("apple-touch-icon.png")]);
magick(["-background", "none", pub("favicon.svg"), "-resize", "512x512", pub("icon-512.png")]);
magick(["-background", "none", pub("favicon.svg"), "-resize", "32x32", pub("favicon-32.png")]);
magick(["-density", "96", ogSvg, "-resize", "1200x630!", pub("og.png")]);
execFileSync("rm", [ogSvg]);
console.log("wrote favicon.svg, favicon-32.png, apple-touch-icon.png, icon-512.png, og.png");
