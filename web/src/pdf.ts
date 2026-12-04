// Builds the PDF from shaped lines. Each glyph is drawn as a filled vector outline (nonzero,
// fully opaque) so the joins look exactly as HarfBuzz and the browser compose them.
import {
  PDFDocument,
  PDFOperator,
  appendBezierCurve,
  closePath,
  concatTransformationMatrix,
  fill,
  lineTo,
  moveTo,
  popGraphicsState,
  pushGraphicsState,
  rgb,
  setFillingRgbColor,
} from "pdf-lib";
import {
  INKS,
  MARGIN_TOP,
  MARGIN_X,
  PAGE_H,
  PAGE_W,
  PAPERS,
  UPM,
  baselineOffset,
  lineHeight,
  type Settings,
} from "./page";
import { layoutText, paginate, type Shaper } from "./shape";

function hexToRgb(hex: string) {
  const n = parseInt(hex.slice(1), 16);
  return rgb(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255);
}

/** Turn a HarfBuzz SVG path (font units, y up, absolute M/L/Q/C/Z) into PDF path operators. */
function pathOps(d: string): PDFOperator[] {
  const ops: PDFOperator[] = [];
  const tokens = d.match(/[MLQCZ]|-?\d*\.?\d+(?:e[-+]?\d+)?/gi) ?? [];
  let i = 0;
  let cx = 0;
  let cy = 0;
  const num = () => parseFloat(tokens[i++]);
  while (i < tokens.length) {
    const cmd = tokens[i++].toUpperCase();
    if (cmd === "M") {
      cx = num();
      cy = num();
      ops.push(moveTo(cx, cy));
    } else if (cmd === "L") {
      cx = num();
      cy = num();
      ops.push(lineTo(cx, cy));
    } else if (cmd === "Q") {
      const qx = num();
      const qy = num();
      const x = num();
      const y = num();
      ops.push(
        appendBezierCurve(
          cx + (2 / 3) * (qx - cx),
          cy + (2 / 3) * (qy - cy),
          x + (2 / 3) * (qx - x),
          y + (2 / 3) * (qy - y),
          x,
          y,
        ),
      );
      cx = x;
      cy = y;
    } else if (cmd === "C") {
      const a = [num(), num(), num(), num(), num(), num()];
      ops.push(appendBezierCurve(a[0], a[1], a[2], a[3], a[4], a[5]));
      cx = a[4];
      cy = a[5];
    } else if (cmd === "Z") {
      ops.push(closePath());
    }
  }
  return ops;
}

export async function buildPdf(
  text: string,
  settings: Settings,
  shaper: Shaper,
  date?: string,
): Promise<Uint8Array> {
  const { size, ink, paper } = settings;
  const L = lineHeight(size);
  const bo = baselineOffset(size);
  const s = size / UPM;
  const pages = paginate(layoutText(text, size, shaper), size);
  const inkRgb = hexToRgb(INKS[ink].hex);
  const opsCache = new Map<number, PDFOperator[]>();

  const doc = await PDFDocument.create();
  doc.setTitle("Journal Hand");
  doc.setCreator("Journal Hand");
  doc.setProducer("Journal Hand");

  const glyphOps = (gid: number) => {
    let gops = opsCache.get(gid);
    if (!gops) {
      gops = pathOps(shaper.path(gid));
      opsCache.set(gid, gops);
    }
    return gops;
  };

  for (const [pageIndex, lines] of pages.entries()) {
    const page = doc.addPage([PAGE_W, PAGE_H]);
    page.drawRectangle({ x: 0, y: 0, width: PAGE_W, height: PAGE_H, color: hexToRgb(PAPERS[paper].hex) });
    const ops: PDFOperator[] = [pushGraphicsState(), setFillingRgbColor(inkRgb.red, inkRgb.green, inkRgb.blue)];
    // The date, at the writing's size, on the line just above the first line of page 1.
    if (date && pageIndex === 0) {
      const ds = s;
      const dateY = PAGE_H - (MARGIN_TOP + bo - L);
      for (const g of shaper.shape(date).glyphs) {
        const gops = g.gid === 0 ? [] : glyphOps(g.gid);
        if (gops.length === 0) continue;
        ops.push(
          pushGraphicsState(),
          concatTransformationMatrix(ds, 0, 0, ds, MARGIN_X + g.x * ds, dateY),
          ...gops,
          fill(),
          popGraphicsState(),
        );
      }
    }
    lines.forEach((line, k) => {
      const baseY = PAGE_H - (MARGIN_TOP + k * L + bo);
      for (const g of line.glyphs) {
        if (g.gid === 0) continue;
        const gops = glyphOps(g.gid);
        if (gops.length === 0) continue;
        ops.push(
          pushGraphicsState(),
          concatTransformationMatrix(s, 0, 0, s, MARGIN_X + g.x * s, baseY),
          ...gops,
          fill(),
          popGraphicsState(),
        );
      }
    });
    ops.push(popGraphicsState());
    page.pushOperators(...ops);
  }
  return doc.save();
}
