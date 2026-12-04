// Shaping and line breaking with HarfBuzz (the engine Chrome uses), so the PDF gets the same
// calt join forms and liga pairs as the page, and wraps at the same places.
import { TEXT_W, UPM, linesPerPage, normaliseText } from "./page";

type HB = typeof import("harfbuzzjs");

export interface PlacedGlyph {
  gid: number;
  x: number; // font units from the line start
}
export interface Line {
  glyphs: PlacedGlyph[];
  width: number; // font units, trailing spaces excluded
  text: string;
}

export interface Shaper {
  shape(text: string): { glyphs: PlacedGlyph[]; width: number };
  path(gid: number): string;
}

export async function createShaper(fontBytes: ArrayBuffer, hbModule?: HB): Promise<Shaper> {
  const hb = hbModule ?? (await import("harfbuzzjs"));
  const font = new hb.Font(new hb.Face(new hb.Blob(fontBytes)));
  const paths = new Map<number, string>();
  return {
    shape(text) {
      const buf = new hb.Buffer();
      buf.addText(text);
      buf.guessSegmentProperties();
      hb.shape(font, buf); // default features include calt and liga
      const infos = buf.getGlyphInfos();
      const pos = buf.getGlyphPositions();
      const glyphs: PlacedGlyph[] = [];
      let x = 0;
      infos.forEach((g, i) => {
        glyphs.push({ gid: g.codepoint, x: x + pos[i].xOffset });
        x += pos[i].xAdvance;
      });
      return { glyphs, width: x };
    },
    path(gid) {
      let p = paths.get(gid);
      if (p === undefined) {
        p = font.glyphToPath(gid);
        paths.set(gid, p);
      }
      return p;
    },
  };
}

/** Indexes where a new line may start, following the browser's rules for the characters we have. */
function breakPoints(p: string): number[] {
  const out: number[] = [];
  const sp = (c: string) => c === " ";
  for (let i = 1; i < p.length; i++) {
    const a = p[i - 1];
    const b = p[i];
    if (sp(b)) continue;
    if (sp(a)) out.push(i);
    else if (a === "-" && b !== "-") out.push(i);
    else if (a === "—" && b !== "—") out.push(i);
    else if (b === "—" && a !== "—") out.push(i);
  }
  out.push(p.length);
  return out;
}

function trimEndSpaces(s: string) {
  return s.replace(/ +$/, "");
}

export function layoutText(text: string, size: number, shaper: Shaper): Line[] {
  // Browsers lay out in sub-pixel units and let a line overflow by a hair; allow 0.07 pt
  // (measured against Chrome: 0.062 pt fits, 0.08 pt wraps).
  const max = ((TEXT_W + 0.07) / size) * UPM;
  const widthCache = new Map<string, number>();
  const width = (s: string) => {
    let w = widthCache.get(s);
    if (w === undefined) {
      w = s ? shaper.shape(s).width : 0;
      widthCache.set(s, w);
    }
    return w;
  };
  const makeLine = (s: string): Line => {
    const shaped = shaper.shape(s);
    return { glyphs: shaped.glyphs, width: width(trimEndSpaces(s)), text: s };
  };

  const lines: Line[] = [];
  for (const para of normaliseText(text).split("\n")) {
    if (para === "") {
      lines.push({ glyphs: [], width: 0, text: "" });
      continue;
    }
    const bps = breakPoints(para);
    let start = 0;
    let k = 0; // index into bps
    while (start < para.length) {
      // Take as many segments as fit; trailing spaces hang past the margin like in the browser.
      let end = -1;
      while (k < bps.length) {
        const cand = bps[k];
        if (width(trimEndSpaces(para.slice(start, cand))) <= max) {
          end = cand;
          k++;
        } else break;
      }
      if (end === -1) {
        // A single word wider than the line: break it between characters (overflow-wrap: break-word).
        const chars = Array.from(para.slice(start, bps[k]));
        let s = chars[0];
        for (let j = 1; j < chars.length; j++) {
          if (width(s + chars[j]) > max) break;
          s += chars[j];
        }
        end = start + s.length;
        if (end >= bps[k]) k++;
      }
      lines.push(makeLine(para.slice(start, end)));
      start = end;
    }
  }
  return lines;
}

export function paginate(lines: Line[], size: number): Line[][] {
  const n = linesPerPage(size);
  const pages: Line[][] = [];
  for (let i = 0; i < lines.length; i += n) pages.push(lines.slice(i, i + n));
  if (pages.length === 0) pages.push([]);
  return pages;
}
