# Journal Hand

A font traced from journal handwriting (two pages, James 2:18 to 3:9). v0.1.

- `fonts/JournalHand-Regular.otf`: the font (58 characters)
- `preview.html`: photo vs font, type tester, character set
- `pipeline/`: scripts that turned the photos into the font
  - `mask.py` ink mask, `lines.py` line detection, `transcript.py` what each line says,
    `seg.py` word and letter cutting, `sheets.py` candidate contact sheets,
    `build.py` picks, tracing and font build, `preview.py` regenerates the preview
  - `glyphs.pkl` (git-ignored, 24 MB) holds every cut letter with its neighbours, for phase 2

Missing so far: q x 4 5 C D M O P Q U V X Z ( ) &

Phase 2: contextual alternates (letter forms that change with their neighbours) and th/ks ligatures.
