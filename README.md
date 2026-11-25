# Journal Hand

A font traced from journal handwriting. v0.2.

Sources: two journal pages (James 2:18 to 3:9) plus two copies of a paragraph written to cover the
missing letters ("On Monday 4 March…").

- `fonts/JournalHand-Regular.otf`: the font (76 characters: a–z, A–Z, 0–9, `.,;:!?-—"'()&/`)
- `preview.html`: photo vs font, type tester, character set
- `pipeline/`: scripts that turned the photos into the font
  - `mask.py` ink mask (first pages), `prep_pages.py` ink mask for the higher-res pages
    (segments at the first pages' scale, keeps full resolution for outlines)
  - `lines.py` line detection, `transcript.py` what each line says,
    `seg.py` word and letter cutting, `sheets.py` candidate contact sheets,
    `build.py` picks, tracing and font build, `preview.py` regenerates the preview
  - `glyphs_all.pkl` (git-ignored, ~40 MB) holds every cut letter with its neighbours

Next: make letters flow into each other (shared join height, plus real joined pairs like th, an, er).
