# Journal Hand

A font traced from journal handwriting. v0.4: letters join the way the handwriting does, with smoother
joins and every letter sitting where this hand puts it.

Sources: two journal pages (James 2:18 to 3:9) plus two copies of a paragraph written to cover the
missing letters ("On Monday 4 March…").

- `fonts/JournalHand-Regular.otf`: the font (76 characters: a–z, A–Z, 0–9, `.,;:!?-—"'()&/`)
- `preview.html`: photo vs font, type tester, how the joins work, character set
- `pipeline/`: scripts that turned the photos into the font
  - `mask.py` ink mask (first pages), `prep_pages.py` ink mask for the higher-res pages
    (segments at the first pages' scale, keeps full resolution for outlines)
  - `lines.py` line detection, `transcript.py` what each line says,
    `seg.py` word and letter cutting, `sheets.py` candidate contact sheets,
    `build.py` picks, joins, tracing and font build, `joins.py` the join and stroke-finish drawing,
    `preview.py` regenerates the preview, `check_joins.py` tests every join in a built font
  - `glyphs_all.pkl` (git-ignored, ~40 MB) holds every cut letter with its neighbours

## How the joins work

Letters were cut out of joined words, so each one used to carry stubs of its neighbours' strokes,
ending in flat vertical cuts at different heights. Now, before tracing, `build.py` and `joins.py`:

1. Find each cut stub, trim it back near the letter, and draw a new pen stroke from there to a shared
   join point. Low joins meet at 118 units on a rising stroke. After b, h, o, r, s, t, v and w the join
   is at 292 units, nearly flat, because this hand leaves those letters from the top.
2. Define each join point and angle once in the final slanted space, so letters from pages with
   different slants still meet on one line. Both strokes run past the join point along the same
   line and overlap by a little under a pen width, so there's no seam or step at any size.
3. Build six forms of every lowercase letter: no, low or high lead-in, each with or without an exit.
   `calt` picks the forms from the neighbouring letters.
4. Add th, he, on, er, an and in as `liga` pairs cut whole from one word, so the stroke between them
   is real ink. Their outer ends go through the same join system.
5. Finish cuts that aren't joined (word starts and ends, capitals and digits cut from words) with a
   tapered pen-lift or a shallow rounded end, never a flat edge. A lead-in stroke appears only when
   something joins into the letter: on the forms with no entry (the letter starts a word) the lead-in is
   removed and the letter starts with its own rounded stroke (every lowercase letter except f, p, t, x
   and z, whose left strokes are part of the letter, and the pairs he on er an in; `noLeadIn` in
   `build.py`).
6. Smooth each drawn join: the connector width follows the stub's real (perpendicular) pen width, and
   around the connector concave corners are rounded with a 30-unit fillet (counters are kept) and the
   outline gets a light blur and re-threshold, so there's no notch, spur, elbow or valley where the new
   stroke meets the letter.

`check_joins.py` also looks for valleys: along each junction it follows the joining stroke into both
letters and reports concave corners sharper than a 15-unit radius, deeper than 8 units (v0.3 had 1527
such junctions, 444 deeper than 16 units). Most of what remains is 8 to 12 units deep: high exits from
o, b and h, low entries into the stem of h, and joins after f into letters whose lead-in climbs steeply
(r, u, v).

## Where letters sit

Every pick is fitted to where this hand usually puts that character, measured over every instance of
it in the glyph bank (median top and bottom against the line's baseline and the page's x-height).
Letters without descenders stand on the baseline at their typical height; descender letters hang
from their typical top. Capitals are scaled to a 700-unit cap height and figures to 620, standing on
the baseline (a capital's tail or loop well below the line stays below). Punctuation has fixed
targets (apostrophe and quotes at cap height). This hand writes descenders about 1.6 x-heights deep,
so below the baseline the outline is eased in smoothly (slope 1 at the baseline, half scale lower
down), bringing g, j, q and y to about -400 and f and p to about -300.

Build (from `pipeline/`): `python build.py ../fonts/JournalHand-Regular.otf`, then
`python check_joins.py ../fonts/JournalHand-Regular.otf` and `python preview.py ..`.
Needs `opencv-python-headless numpy scipy fonttools scikit-image pillow potracer` (and `uharfbuzz` for the check).

## Writing app (`web/`)

A focused, full-screen page for writing in Journal Hand and saving it as an A4 PDF. The whole
screen is paper (cream, white, stone or sage) and works like a typewriter: the line you're writing stays in the middle of
the screen, and the text above and below fades towards the edges. While you type, the toolbar and
header fade away; move the mouse (or press Esc) to bring them back. The top left shows today's date in the hand (4.12.26). The caret is drawn by
the app so it can be sized for handwriting: a plain bar in the ink colour, snapped to whole pixels
so it stays crisp, solid while you type and blinking when you pause. Ink comes
in navy, black, sepia or teal. The size control is a thumbless "wake" slider with a rolling counter,
after the bencho.dev blocks of the same names. Text and settings are kept in the browser
(localStorage).

```
cd web
bun install
bun run dev      # http://localhost:5173
bun run build    # static site in web/dist (hash routing, relative paths)
```

The app loads the font straight from `fonts/JournalHand-Regular.otf`, so a rebuilt font shows up
without copying anything.

**Export PDF** shapes every line with HarfBuzz (harfbuzzjs, the engine Chrome uses), so `calt`
picks the same join forms and `liga` the same pairs as on screen. It breaks lines with
HarfBuzz-measured widths and draws each glyph as a vector outline with pdf-lib, at the same size, ink
and paper colour as the page, with the date at the top left of the first page. The writing column on screen is the PDF's text block scaled to the window, so
lines wrap where they will in the PDF, at phone and desktop width. Line breaks were checked against Chrome on
about 10,000 lines: at desktop width about 1 line in 4,000 can wrap one word differently (a line
within a tenth of a point of the margin), at phone width none did. A faint dashed "page 2" line shows where
the PDF will start a new page. Text in the PDF is drawn as shapes, so it can't be selected or searched. Characters the font
doesn't have (é, %, @, # and so on) show on screen in a fallback face but are left out of the PDF;
the app lists them after an export.
`bun scripts/export-test.ts out.pdf [size]` builds a PDF without a browser.

The favicon and app icon are the hand's own full stop, black on white, and the share image says
"journal" in black on white, in the hand. `bun scripts/make-icons.ts` redraws them all from the current font (needs ImageMagick).
Once the site has a domain, make `og:image` in `web/index.html` an absolute URL.

**Letters page:** open `#/letters` (for example `http://localhost:5173/#/letters`). It isn't
linked from anywhere. It reads the glyph list from the font at runtime and shows every lowercase
letter in its six join forms, the pair ligatures, capitals, digits and punctuation. Click a glyph
for a large view with baseline, x-height, cap height, descent and advance-width guides; arrow keys
step through glyphs and Esc closes.
