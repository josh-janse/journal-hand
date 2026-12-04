// Builds a PDF without the browser: bun scripts/export-test.ts <out.pdf> [size]
import * as hb from "harfbuzzjs";
import { readFileSync, writeFileSync } from "fs";
import { createShaper } from "../src/shape";
import { buildPdf } from "../src/pdf";
import { shortDate } from "../src/page";

const SAMPLE = `On Monday 4 March the other inkwell ran dry, so I wrote in pencil until the light went. Then there was a long walk home along the river, thinking about the weather and the garden.

Faith without works is dead - and a well-known line like "show me your faith" (James 2:18) still lands; every quiet morning, the question is the same.`;

const out = process.argv[2] ?? "out.pdf";
const size = Number(process.argv[3] ?? 22);
const text = process.env.TEXT ?? SAMPLE.repeat(Number(process.env.REPEAT ?? 1));
const bytes = readFileSync(new URL("../../fonts/JournalHand-Regular.otf", import.meta.url));
const ab = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
const shaper = await createShaper(ab, hb);
writeFileSync(out, await buildPdf(text, { size, ink: "navy", paper: "cream" }, shaper, shortDate()));
console.log("wrote", out);
