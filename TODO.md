# To do

## Font: characters to provide (needs new handwriting samples)

The font has 76 characters (a–z, A–Z, 0–9, `.,;:!?-—"'()&/`). Anything else shows on screen in a
fallback face and is left out of the PDF. Write these on a page so they can be traced:

- Afrikaans and accented letters: é è ê ë á à â ï î ô ö û ü ç ñ (and capitals É Ê Ë Ô)
- Curly quotes and apostrophe: ‘ ’ “ ” (the app swaps them for straight ones for now)
- Ellipsis … and en dash – (the app writes ... and - for now)
- Symbols: % @ # $ * + = ° × [ ] _ < > ~ €

## Font: redo the comma

The comma needs redoing from a better sample (new handwriting for it, then rebuild with
`pipeline/build.py` and run `pipeline/check_joins.py`).

## Font: metadata

OS/2 cap height reads 650, while the README says capitals are scaled to 700 units.
