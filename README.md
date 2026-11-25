# Journal Hand

A font traced from journal handwriting. v0.3: letters join the way the handwriting does.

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
   join point. Low joins meet at 118 units on a rising stroke. After b, h, o, r, t, v and w the join
   is at 292 units, nearly flat, because this hand leaves those letters from the top.
2. Define each join point and angle once in the final slanted space, so letters from pages with
   different slants still meet on one line. Both strokes run past the join point along the same
   line and overlap, so there's no seam or step at any size.
3. Build six forms of every lowercase letter: no, low or high lead-in, each with or without an exit.
   `calt` picks the forms from the neighbouring letters.
4. Add th, he, on, er, an and in as `liga` pairs cut whole from one word, so the stroke between them
   is real ink. Their outer ends go through the same join system.
5. Finish cuts that aren't joined (word starts and ends, capitals and digits cut from words) with a
   tapered pen-lift or a shallow rounded end, never a flat edge.

Build (from `pipeline/`): `python build.py ../fonts/JournalHand-Regular.otf`, then
`python check_joins.py ../fonts/JournalHand-Regular.otf` and `python preview.py ..`.
Needs `opencv-python-headless numpy scipy fonttools scikit-image pillow potracer` (and `uharfbuzz` for the check).
