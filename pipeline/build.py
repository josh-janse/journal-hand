import pickle, collections, sys, os, json, base64
import numpy as np, cv2, potrace
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
import joins as J

OUT = sys.argv[1]
G = pickle.load(open('glyphs_all.pkl', 'rb'))
old = pickle.load(open('oldmap.pkl', 'rb'))
L = pickle.load(open('lines2_all.pkl', 'rb'))
def O(i): return old[i]

# --- picks: int = glyph id (new numbering); ('g', id, x0, x1) crop glyph; ('w', id, x0, x1) crop from whole word
PICKS = {
 'a': O(1038), 'b': O(183), 'c': O(1083), 'd': O(310), 'e': O(1307),
 'h': 47, 'i': O(562), 'j': O(535), 'k': O(664), 'l': O(742), 'm': O(95), 'n': 1620,
 'o': O(1014), 'r': O(764), 't': O(1320), 'u': O(190), 'v': O(272),
 'w': O(214), 'y': O(602), 'z': O(1168),
 'A': O(182), 'B': O(0), 'E': O(144), 'G': O(434), 'H': O(1144), 'I': O(83),
 'K': O(721), 'L': ('g', 1006, 0.0, 0.45), 'R': O(517), 'S': 365, 'W': O(176),
 'J': ('g', 13, 0.0, 0.81), 'T': ('g', 1278, 0.0, 0.86), 'N': 5, 'Y': ('g', 288, 0.0, 0.62),
 '0': ('g', 24, 0.62, 1.0), '1': 1386, '2': 206, '3': 716, '6': 720, '7': 4, '8': ('g', 22, 0.42, 1.0), '9': 1387,
 '.': O(437), ',': O(851), ';': O(134), ':': O(976), '!': O(1186), '?': O(603), '-': O(164),
 '—': O(413), '"': O(18), "'": ('g', O(18), 0.0, 0.45),
}
# from the font paragraph pages (ids >= 1551)
PICKS.update({
 'q': 1953, 'g': 1740, 's': 291, 'x': 2272, 'k': 1647, 'f': 51, 'p': 1122, 'F': 1551,
 'C': 1691, 'D': ('g', 1915, 0.0, 0.68), 'M': 1566, 'O': 1865, 'P': ('c', 1608, 0.0, 0.03), 'Q': 1996,
 'U': 1794, 'V': ('g', 1622, 0.0, 0.55), 'X': 1799, 'Z': 1754,
 '4': 2026, '5': 1588, '(': 1838, ')': 1596, '&': 2344, "'": ('c', 2409, 0.66, 0.67), '/': 2135,
})
if len(sys.argv) > 2:
    PICKS.update(json.loads(open(sys.argv[2]).read()))

def word_glyphs(g):
    return [h for h in G if h['page'] == g['page'] and h['line'] == g['line'] and h['wi'] == g['wi']]

def render(gs):
    """union of glyphs (hi-res) -> (img, ox, oy) in 1x units (ox rel word left, oy rel baseline)"""
    K = gs[0]['K']
    x0 = min(h['ox'] for h in gs); y0 = min(h['oy'] for h in gs)
    x1 = max(h['ox'] + h['img'].shape[1] / K for h in gs); y1 = max(h['oy'] + h['img'].shape[0] / K for h in gs)
    c = np.zeros((int((y1 - y0) * K) + 2, int((x1 - x0) * K) + 2), np.uint8)
    for h in gs:
        r = int(round((h['oy'] - y0) * K)); q = int(round((h['ox'] - x0) * K))
        hh, ww = h['img'].shape
        c[r:r + hh, q:q + ww] |= h['img']
    return c, x0, y0

def get(spec):
    if isinstance(spec, int):
        g = G[spec]; return dict(g, img=g['img'].copy())
    kind, gid, f0, f1 = spec
    g = G[gid]
    if kind == 'g':
        img, ox, oy = g['img'], g['ox'], g['oy']
    elif kind == 'c':
        img, ox, oy = render(word_glyphs(g))
    else:
        img, ox, oy = render(word_glyphs(g))
    W = img.shape[1]; a, b = int(f0 * W), int(f1 * W)
    if kind == 'c':  # whole connected components whose left edge falls in [f0, f1]
        n, lab, st, _ = cv2.connectedComponentsWithStats(img, 8)
        keep = [i for i in range(1, n) if a <= st[i, 0] <= b]
        sub = np.isin(lab, keep).astype(np.uint8)
    else:
        sub = np.zeros_like(img); sub[:, a:b] = img[:, a:b]
    ys, xs = np.nonzero(sub)
    cropL = kind != 'c' and a > 0 and img[:, a].any() and xs.min() == a
    cropR = kind != 'c' and b < W and img[:, b - 1].any() and xs.max() == b - 1
    if kind == 'g':   # an uncropped side keeps the glyph's own cut status
        cl, cr = cut_sides(gid, g)
        cropL = cropL or (a == 0 and cl); cropR = cropR or (b >= W and cr)
    sub = sub[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    K = g['K']
    return dict(g, img=sub, ox=ox + xs.min() / K, oy=oy + ys.min() / K, cropL=bool(cropL), cropR=bool(cropR))

# --- per-page x-height and per-line baseline correction
XL = set('acemnorsuvwz')
page_h = collections.defaultdict(list); line_b = collections.defaultdict(list)
for g in G:
    if g['ch'] in XL:
        h = g['img'].shape[0] / g['K']
        page_h[g['page']].append(h)
        line_b[(g['page'], g['line'])].append(g['oy'] + h)
XP = {p: float(np.median(v)) for p, v in page_h.items()}
CORR = {k: float(np.median(v)) for k, v in line_b.items()}
print('page x-heights', XP)

UPM = 1000; XH = 400; ASC = 800; DESC = -420
SNAP = set('abcdehiklmnorstuvwxz') | set('ABCDEFGHIKLMNOPRSTUVWXYZ0123456789')

def clean(img, K, X):
    n, lab, st, _ = cv2.connectedComponentsWithStats(img, 8)
    keep = np.zeros_like(img)
    big = st[1:, 4].max() if n > 1 else 0
    for i in range(1, n):
        if st[i, 4] >= max(0.02 * (X * K) ** 2, 0.03 * big):
            keep[lab == i] = 1
    # padded first: a closing against the image border would leave the ink flat where it touches the edge
    keep = cv2.morphologyEx(np.pad(keep, 4), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    return keep[4:-4, 4:-4]


# --- which sides of a pick are cuts (flat edges made by the letter cutter or a crop), not pen ends
def cut_sides(spec, g):
    if isinstance(spec, int):
        a, b = g['slot']; K = g['K']; ww = g['img'].shape[1] / K
        wend = max(h['slot'][1] for h in word_glyphs(g))
        return a > 0 and g['ox'] <= a + 1.5, b < wend and g['ox'] + ww >= b - 1.5
    return g.get('cropL', False), g.get('cropR', False)

def flat_sides(cv):
    """a side whose outermost ink column holds a tall run was sliced flat (by the cutter, the word crop or the
    deslant), whatever the bookkeeping says"""
    a, b = cv.cols()
    f = lambda j: max([(e - s) * J.R for s, e in J.runs(cv.ink[:, j])] + [0]) >= 36
    return f(a), f(b)

def ink_rows(g):
    """cleaned ink cropped to its rows: (img, top, bottom), top/bottom in 1x units below the line baseline"""
    X = XP[g['page']]
    img = clean(g['img'], g['K'], X)
    if not img.any():
        img = g['img'].copy()
    rows = np.nonzero(img.any(1))[0]
    img = img[rows[0]:rows[-1] + 1]
    oy = g['oy'] + rows[0] / g['K'] - CORR.get((g['page'], g['line']), 0.0)
    return img, oy, oy + img.shape[0] / g['K']

# --- typical extents of every character in this hand: median top and bottom of all its bank instances, in units
# (line baseline 0, page x-height XH). Picks are fitted to these, so every letter sits where this hand usually puts it
_ext = collections.defaultdict(list)
for _g in G:
    if (_g['page'], _g['line']) in CORR:
        _i, _t, _b = ink_rows(_g); _f = XH / XP[_g['page']]
        _ext[_g['ch']].append((-_b * _f, -_t * _f))
TYP = {c: (float(np.median([e[0] for e in v])), float(np.median([e[1] for e in v])), len(v)) for c, v in _ext.items()}

CAP = 700        # cap height: every capital's height above the baseline
FIG = 620        # figure height
DESC_LC = set('fgjpqy')
# punctuation: (bottom, top) targets in units; None keeps that end free (the glyph keeps its page scale)
PUNCT = {'.': (0, None), ',': (None, 90), ':': (0, None), ';': (None, 420), '!': (0, CAP), '?': (0, CAP),
         '"': (None, CAP), "'": (None, CAP), '&': (0, CAP), '(': (-170, 780), ')': (-170, 780), '/': (-170, 780),
         '-': ('mid', 210), '—': ('mid', 230)}

def place(g, ch=None):
    """cleaned ink, scale and vertical offset (oy = top of the image in 1x units, negative above the baseline).
    Lowercase: fitted to the character's typical extents in the bank (TYP): letters without descenders stand on
    the baseline, descender letters hang from their typical top; the scale follows the typical height, kept
    within 0.8 to 1.25 of the page scale. Capitals and figures: on the line's baseline (a stroke reaching well
    below it stays below), scaled to CAP / FIG. Punctuation: explicit targets"""
    ch = ch or g['ch']
    K = g['K']; X = XP[g['page']]; sc0 = XH / X
    img, top, bot = ink_rows(g)
    h1 = bot - top
    clamp = lambda s: min(max(s, 0.8 * sc0), 1.25 * sc0)
    letters = ch.replace('_', '')
    if letters.islower():
        tb = [TYP.get(c, (0, 400, 0)) for c in letters]
        ttop = max(t[1] for t in tb)
        if any(c in DESC_LC for c in letters):
            tbot = min(t[0] for t in tb)
            sc = clamp((ttop - tbot) / h1) if min(t[2] for t in tb) >= 5 else sc0
            return img, K, sc, -ttop / sc
        # too few instances to trust (z): fit the x-height class instead
        sc = clamp((ttop if min(t[2] for t in tb) >= 8 else XH) / h1)
        return img, K, sc, -h1
    if ch.isupper() or ch.isdigit():
        H = CAP if ch.isupper() else FIG
        # a stroke well below the line (a tail or loop) stays below it; otherwise the lowest ink is the baseline
        base = 0.0 if (bot > 0.6 * X and ch.isupper()) else bot
        sc = H / (base - top)
        return img, K, sc, top - base
    lo, hi = PUNCT.get(ch, (0, None))
    if lo is not None and hi is not None and lo != 'mid':
        sc = (hi - lo) / h1
        return img, K, sc, -hi / sc
    sc = sc0
    if lo == 'mid':
        return img, K, sc, -(hi / sc + h1 / 2)
    if hi is not None:
        return img, K, sc, -hi / sc
    return img, K, sc, -h1 - lo / sc

def to_glyph(cv, shift, adv):
    """trace the canvas; return charstring and lsb in final (slanted) space"""
    paths = J.trace(cv.ink)
    s = cv.s
    def P(p):
        x = cv.xa + p.x * J.R; y = cv.yt - p.y * J.R
        return (round(x - shift + s * y), round(y))
    pen = T2CharStringPen(adv, None); xs = []
    for c in paths:
        pts = [P(c.start_point)]; pen.moveTo(pts[0])
        for sg in c.segments:
            if sg.is_corner:
                q1, q2 = P(sg.c), P(sg.end_point); pen.lineTo(q1); pen.lineTo(q2); pts += [q1, q2]
            else:
                q = [P(sg.c1), P(sg.c2), P(sg.end_point)]; pen.curveTo(*q); pts += q
        pen.closePath(); xs += [p[0] for p in pts]
    return pen.getCharString(), (min(xs) if xs else 0)

def finish_cut(cv, side, stub_ok):
    """finish a flat cut on a non-joining glyph. Where the cutter cut through a joining stroke (stub_ok), the
    stub is shortened and given a tapered end; otherwise the face just gets a convex, rounded finish"""
    st = J.find_stub(cv, side) if stub_ok else []
    xl, xr = cv.ink_xrange()
    if len(st) * J.R > 0.5 * (xr - xl):   # the "stub" is most of the glyph (a dash): it is the stroke itself
        st = []
    if len(st) >= 5:
        A, r, d = J.stub_end(cv, st, J.KEEP); J.finish(cv, A, r, d)
    else:   # gentle: this may be a short dash or a serif, which a strong opening would eat
        J.round_edge(cv, side, rad=10.0)

NAMES = {'.': 'period', ',': 'comma', ';': 'semicolon', ':': 'colon', '!': 'exclam', '?': 'question',
         '-': 'hyphen', '(': 'parenleft', ')': 'parenright', '&': 'ampersand', '/': 'slash', '—': 'emdash', '"': 'quotedbl', "'": 'quotesingle',
         **{d: n for d, n in zip('0123456789', ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'])}}
def gname(ch): return NAMES.get(ch, ch)

LC = 'abcdefghijklmnopqrstuvwxyz'
HIGH_EXIT = set('bhovwrts')
def lowercase_forms(ch, g, spec, cuts=None):
    """the six joining forms of a lowercase letter (or a real-ink pair named like t_h):
    entry none/low/high x exit none/native. The exit height follows the last letter"""
    img, K, sc, oy = place(g, ch)
    base = J.Canvas(img, K, sc, oy, L[g['page']]['slant'])
    J.compress_desc(base)
    cutL, cutR = cuts if cuts else cut_sides(spec, g)
    fl, fr = flat_sides(base); cutL |= fl; cutR |= fr
    ov = OVR.get(ch, {})
    out = {}
    xk = 'h' if ch[-1] in HIGH_EXIT else 'l'
    for e in ('', 'l', 'h'):
        for x in ('', xk):
            cv = base.copy()
            # stubs are looked for in the height band of the join they will feed (any height for plain finishes)
            band = {'': (-45, 480), 'l': (-45, 330), 'h': (150, 480)}
            stL = J.find_stub(cv, -1, *band[e]); stR = J.find_stub(cv, 1, *band[x])
            # a cut through the body (no stub to work with) is rounded off in every form;
            # a cut stub at the other height than the join uses is removed and the body rounded there
            for side, cut, k in ((-1, cutL, e), (1, cutR, x)):
                if not cut:
                    continue
                anyst = J.find_stub(cv, side, *band[''])
                if len(anyst) < 5:   # too short to be a stroke: a face sliced through the body
                    J.round_edge(cv, side)
                    if side < 0: stL = J.find_stub(cv, -1, *band[e])
                    else: stR = J.find_stub(cv, 1, *band[x])
                    continue
                if not k:
                    continue
                st = stL if side < 0 else stR
                if len(anyst) >= 2 and (len(st) < 2 or abs(anyst[0][0] - st[0][0]) > 2):
                    J.round_cut(cv, anyst)
                    if side < 0: stL = J.find_stub(cv, -1, *band[e])
                    else: stR = J.find_stub(cv, 1, *band[x])
            att = {}
            # left side
            if e == '':
                lead = J.find_stub(cv, -1, *band['']) if (ov.get('noLeadIn') or NOLEAD_ALL) else []
                if len(lead) >= 3 and len(lead) * J.R < 0.5 * (cv.ink_xrange()[1] - cv.ink_xrange()[0]):
                    # nothing joins into this form (the letter starts a word): the lead-in stroke goes
                    # completely and the letter starts with its own rounded stroke
                    J.round_cut(cv, lead)
                elif cutL and len(stL) >= 2:
                    A, r, d = J.stub_end(cv, stL, ov.get('keepL', J.KEEP)); J.finish(cv, A, r, d)
            elif e == 'l' and len(stL) >= 2 and not ov.get('bandL'):
                att['L'] = J.stub_end(cv, stL, ov.get('keepL', J.KEEP))
            else:
                if stL and (e == 'h' or ov.get('bandL')): J.round_cut(cv, stL)
                lo, hi = (ov.get('bandLh', (210, 430)) if e == 'h' else ov.get('bandLl', (40, 260)))
                att['L'] = J.band_attach(cv, -1, lo, hi, corner=(e == 'h'))
            # right side
            if x == '':
                if cutR and len(stR) >= 2:
                    A, r, d = J.stub_end(cv, stR, ov.get('keepR', J.KEEP)); J.finish(cv, A, r, d)
            elif len(stR) >= 2 and not ov.get('bandR'):
                att['R'] = J.stub_end(cv, stR, ov.get('keepR', J.KEEP))
            else:
                if stR: J.round_cut(cv, stR)
                lo, hi = ov.get('bandR', (210, 430) if x == 'h' else (30, 260))
                att['R'] = J.band_attach(cv, 1, lo, hi)
            xl, xr = cv.ink_xrange()
            s = cv.s
            if e:
                yJ, m = J.JOINS[e]
                shift = xl - J.GAP - ov.get('gapL', 0)
                Jp = np.array([shift - (s - J.S0) * yJ, yJ])
                A, r, d = att['L']
                J.connect(cv, A, r, d, Jp, cv.fdir(m), J.TJ / 2, entering=True)
            else:
                shift = xl - J.SB
            if x:
                yJ, m = J.JOINS[x]
                adv = int(round(xr + J.GAP + ov.get('gapR', 0) - shift))
                Jp = np.array([adv + shift - (s - J.S0) * yJ, yJ])
                A, r, d = att['R']
                J.connect(cv, A, r, d, Jp, cv.fdir(m), J.TJ / 2, entering=False)
            else:
                adv = int(round(xr + J.SB - shift))
            J.smooth_joins(cv)
            name = ch + ('.' + e + ('x' if x else '') if (e or x) else '')
            out[name] = (cv, shift, adv)
    return out

# per-letter adjustments (units): keepL/keepR stub length kept, bandL/bandR force attaching to the outermost ink
# in a height band instead of the stub, gapL/gapR extra connector length
NOLEAD_ALL = bool(os.environ.get('NOLEAD_ALL'))   # testing aid: apply noLeadIn to every letter
OVR = {
    # a low lead-in into t climbed to the crossbar's cut stub and left a sliver of paper beside the stem:
    # attach it lower on the stem instead
    't': {'bandL': True, 'bandLl': (40, 200)},
    't_h': {'bandL': True, 'bandLl': (40, 200)},
    # the lead-in into x came down to the tip of its lower arm and left a notch under the join: keep less of the
    # arm and give the connector more room
    'x': {'keepL': 8, 'gapL': 30},
    # f leaves from a short crossbar right beside its stem: a longer exit stroke keeps the join from dropping
    # steeply into a notch before the next letter
    'f': {'gapR': 30},
}
# a lead-in stroke shows only when something joins into the letter: on the forms with no entry (the letter starts
# a word) these letters lose the lead-in they were cut with. Left out on purpose: letters whose left stroke is
# part of the letter (the crossbars of f and t, the arms of x and z, the pen-start hook of p); th has none
for _c in ['a', 'b', 'c', 'd', 'e', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'q', 'r', 's', 'u', 'v', 'w', 'y',
           'h_e', 'o_n', 'e_r', 'a_n', 'i_n']:
    OVR.setdefault(_c, {})['noLeadIn'] = True
if os.path.exists('joins_ovr.json'):
    OVR.update(json.load(open('joins_ovr.json')))

order = ['.notdef', 'space']; cmap = {32: 'space'}; charstrings = {}; metrics = {}
pen = T2CharStringPen(500, None); charstrings['.notdef'] = pen.getCharString(); metrics['.notdef'] = (500, 0)
pen = T2CharStringPen(int(XH * 0.9), None); charstrings['space'] = pen.getCharString(); metrics['space'] = (int(XH * 0.9), 0)
FORMS = {}
for ch, spec in PICKS.items():
    g = get(spec)
    n = gname(ch); cmap[ord(ch)] = n
    if ch in LC:
        forms = lowercase_forms(ch, g, spec)
    else:
        img, K, sc, oy = place(g, ch)
        cv = J.Canvas(img, K, sc, oy, L[g['page']]['slant'])
        J.compress_desc(cv)
        cL, cR = cut_sides(spec, g)
        fl, fr = flat_sides(cv)
        if cL or fl: finish_cut(cv, -1, cL)
        if cR or fr: finish_cut(cv, 1, cR)
        xl, xr = cv.ink_xrange()
        sb = XH * (0.10 if ch in '.,;:!?"\'()/' else 0.05)
        # a side cut from a joining stroke ends in a pen-lift tail; it sits tight, as v0.2 did
        sbl = -0.02 * XH if cL else sb; sbr = -0.02 * XH if cR else sb
        forms = {n: (cv, xl - sbl, int(round(xr - xl + sbl + sbr)))}
    for fn, (cv, shift, adv) in forms.items():
        order.append(fn)
        cs, lsb = to_glyph(cv, shift, adv)
        charstrings[fn] = cs; metrics[fn] = (adv, lsb)
    FORMS[ch] = list(forms)

# --- real-ink pairs: frequent pairs cut whole from one word, so the join between them is a real pen stroke.
# Each id is the first letter's glyph; the second is the next letter of the same word.
LIGS = {'th': 1143, 'he': 1849, 'on': 1147, 'er': 1732, 'an': 415, 'in': 1925}
WIDX = {(h['page'], h['line'], h['wi'], h['pos']): i for i, h in enumerate(G)}
for pair, gid in LIGS.items():
    g1 = G[gid]; gid2 = WIDX[(g1['page'], g1['line'], g1['wi'], g1['pos'] + 1)]; g2 = G[gid2]
    assert g1['ch'] + g2['ch'] == pair, (pair, g1['word'])
    img, x0, y0 = render([g1, g2])
    name = pair[0] + '_' + pair[1]
    forms = lowercase_forms(name, dict(g1, img=img, ox=x0, oy=y0), None,
                            cuts=(cut_sides(gid, g1)[0], cut_sides(gid2, g2)[1]))
    for fn, (cv, shift, adv) in forms.items():
        order.append(fn)
        cs, lsb = to_glyph(cv, shift, adv)
        charstrings[fn] = cs; metrics[fn] = (adv, lsb)
    FORMS[name] = list(forms)

# --- contextual joins: a letter followed by a letter takes its exit form; a letter after an exit takes the
# entry form matching that exit's height (low, or high after b h o r s t v w)
def cls(names): return '[' + ' '.join(names) + ']'
lc = [c for c in LC if c in PICKS] + [p[0] + '_' + p[1] for p in LIGS]
xk = {c: ('h' if c[-1] in HIGH_EXIT else 'l') for c in lc}
fea = f"""
lookup LIGA {{ {' '.join(f'sub {p[0]} {p[1]} by {p[0]}_{p[1]};' for p in LIGS)} }} LIGA;
@LC = {cls(lc)};
@LCX = {cls(c + '.x' for c in lc)};
@ANY = {cls(n for c in lc for n in FORMS[c])};
@EXLOW = {cls(n for c in lc if xk[c] == 'l' for n in FORMS[c] if n.endswith('x'))};
@EXHIGH = {cls(n for c in lc if xk[c] == 'h' for n in FORMS[c] if n.endswith('x'))};
@IN = {cls(lc + [c + '.x' for c in lc])};
@INL = {cls([c + '.l' for c in lc] + [c + '.lx' for c in lc])};
@INH = {cls([c + '.h' for c in lc] + [c + '.hx' for c in lc])};
lookup EXIT {{ sub @LC' @ANY by @LCX; }} EXIT;
lookup ENTRY {{ sub @EXLOW @IN' by @INL; sub @EXHIGH @IN' by @INH; }} ENTRY;
feature liga {{ lookup LIGA; }} liga;
feature calt {{ lookup EXIT; lookup ENTRY; }} calt;
"""

fb = FontBuilder(UPM, isTTF=False)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(cmap)
fam = 'Journal Hand'
fb.setupCFF(psName='JournalHand-Regular', fontInfo={'FullName': fam + ' Regular'}, charStringsDict=charstrings, privateDict={})
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=ASC, descent=DESC)
fb.setupNameTable({'familyName': fam, 'styleName': 'Regular', 'fullName': fam + ' Regular', 'psName': 'JournalHand-Regular', 'uniqueFontIdentifier': 'JournalHand-Regular-0.4', 'version': 'Version 0.4 (from journal photos, joined)'})
fb.setupOS2(sTypoAscender=ASC, sTypoDescender=DESC, usWinAscent=ASC + 150, usWinDescent=-DESC + 100, sxHeight=XH, sCapHeight=650)
fb.setupPost(italicAngle=0)
fb.addOpenTypeFeatures(fea)
fb.save(OUT)
print('saved', OUT, len(PICKS), 'characters', len(LIGS), 'pairs', len(order), 'glyphs')
