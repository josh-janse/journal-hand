import pickle, collections, sys, os, json, base64
import numpy as np, cv2, potrace
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen

OUT = sys.argv[1]
JOIN = float(os.environ.get('JOIN', '0.02'))
G = pickle.load(open('glyphs_all.pkl', 'rb'))
old = pickle.load(open('oldmap.pkl', 'rb'))
L = pickle.load(open('lines2_all.pkl', 'rb'))
def O(i): return old[i]

# --- picks: int = glyph id (new numbering); ('g', id, x0, x1) crop glyph; ('w', id, x0, x1) crop from whole word
PICKS = {
 'a': O(1038), 'b': O(183), 'c': O(1083), 'd': O(310), 'e': O(1307), 'f': O(882), 'g': O(1030),
 'h': 47, 'i': O(562), 'j': O(535), 'k': O(664), 'l': O(742), 'm': O(95), 'n': 1056,
 'o': O(1014), 'p': O(617), 'r': O(764), 's': 291, 't': O(1320), 'u': O(190), 'v': O(272),
 'w': O(214), 'y': O(602), 'z': O(1168),
 'A': O(182), 'B': O(0), 'E': O(144), 'F': O(604), 'G': O(434), 'H': O(1144), 'I': O(83),
 'K': ('g', O(721), 0.0, 0.55), 'L': ('g', 1006, 0.0, 0.5), 'R': O(517), 'S': O(1087), 'W': O(176),
 'J': ('g', 13, 0.0, 0.75), 'T': 1278, 'N': 5, 'Y': ('g', 288, 0.0, 0.58),
 '0': ('g', 24, 0.52, 1.0), '1': 1386, '2': 206, '3': 716, '6': 720, '7': 4, '8': ('g', 22, 0.45, 1.0), '9': 1387,
 '.': O(437), ',': O(851), ';': O(134), ':': O(976), '!': O(1186), '?': O(603), '-': O(164),
 '—': O(413), '"': O(18), "'": ('g', O(18), 0.0, 0.45),
}
# from the font paragraph pages (ids >= 1551)
PICKS.update({
 'q': 1831, 'x': 2272, 'k': 1647,
 'C': 1691, 'D': ('g', 1915, 0.0, 0.68), 'M': 1566, 'O': 1865, 'P': ('c', 1608, 0.0, 0.03), 'Q': 1996,
 'U': 1794, 'V': ('g', 1622, 0.0, 0.55), 'X': 1799, 'Z': 1754,
 '4': 2026, '5': 1588, '(': 1838, ')': 1596, '&': 2344, "'": 2044, '/': 2135,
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
    sub = sub[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    K = g['K']
    return dict(g, img=sub, ox=ox + xs.min() / K, oy=oy + ys.min() / K)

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

UPM = 1000; XH = 400; ASC = 800; DESC = -250
SNAP = set('abcdehiklmnorstuvwxz') | set('ABCDEFGHIKLMNOPRSTUVWXYZ0123456789')

def clean(img, K, X):
    n, lab, st, _ = cv2.connectedComponentsWithStats(img, 8)
    keep = np.zeros_like(img)
    big = st[1:, 4].max() if n > 1 else 0
    for i in range(1, n):
        if st[i, 4] >= max(0.02 * (X * K) ** 2, 0.03 * big):
            keep[lab == i] = 1
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    return keep

def outline(g):
    K = g['K']; X = XP[g['page']]; sc = XH / X
    s = L[g['page']]['slant']
    img = clean(g['img'], K, X)
    oy = g['oy'] - CORR.get((g['page'], g['line']), 0.0)
    bottom = oy + img.shape[0] / K
    ch = g['ch']
    if ch in SNAP and (abs(bottom) < 0.25 * X or ch.isupper() or ch.isdigit()):
        oy -= bottom
    paths = potrace.Bitmap(~img.astype(bool)).trace(turdsize=30, alphamax=1.15, opticurve=True, opttolerance=0.6)
    hgt = img.shape[0] / K
    if ch.isdigit():
        sc = 620 / hgt
    elif ch.isupper() and ch != 'J' and sc * hgt < 540:
        sc = 640 / hgt
    def tf(p):
        x1 = p.x / K; y1 = p.y / K + oy
        return (x1 * sc, -y1 * sc)
    contours = []
    for c in paths:
        seg = [('M', tf(c.start_point))]
        for sgm in c.segments:
            if sgm.is_corner:
                seg.append(('L', tf(sgm.c))); seg.append(('L', tf(sgm.end_point)))
            else:
                seg.append(('C', tf(sgm.c1), tf(sgm.c2), tf(sgm.end_point)))
        contours.append(seg)
    xs = [p[0] for c in contours for s_ in c for p in s_[1:]]
    return contours, min(xs), max(xs), s

NAMES = {'.': 'period', ',': 'comma', ';': 'semicolon', ':': 'colon', '!': 'exclam', '?': 'question',
         '-': 'hyphen', '(': 'parenleft', ')': 'parenright', '&': 'ampersand', '/': 'slash', '—': 'emdash', '"': 'quotedbl', "'": 'quotesingle',
         **{d: n for d, n in zip('0123456789', ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'])}}
def gname(ch): return NAMES.get(ch, ch)

order = ['.notdef', 'space']; cmap = {32: 'space'}; charstrings = {}; metrics = {}
pen = T2CharStringPen(500, None); charstrings['.notdef'] = pen.getCharString(); metrics['.notdef'] = (500, 0)
pen = T2CharStringPen(int(XH * 0.9), None); charstrings['space'] = pen.getCharString(); metrics['space'] = (int(XH * 0.9), 0)
for ch, spec in PICKS.items():
    g = get(spec)
    contours, xmin, xmax, s = outline(g)
    sb = XH * (0.10 if ch in '.,;:!?"\'()/' else 0.05)
    sbl = sbr = sb
    if JOIN and isinstance(spec, int) and ch.isalpha():
        a, b = g['slot']; K = g['K']; ww = g['img'].shape[1] / K
        wend = max(h['slot'][1] for h in word_glyphs(G[spec]))
        if a > 0 and g['ox'] <= a + 1.5: sbl = -JOIN * XH
        if b < wend and g['ox'] + ww >= b - 1.5: sbr = -JOIN * XH
    dx = sbl - xmin
    adv = int(round(xmax - xmin + sbl + sbr))
    pen = T2CharStringPen(adv, None)
    def P(p): return (round(p[0] + dx + s * p[1]), round(p[1]))
    for c in contours:
        for op in c:
            if op[0] == 'M': pen.moveTo(P(op[1]))
            elif op[0] == 'L': pen.lineTo(P(op[1]))
            else: pen.curveTo(P(op[1]), P(op[2]), P(op[3]))
        pen.closePath()
    n = gname(ch); order.append(n); cmap[ord(ch)] = n
    charstrings[n] = pen.getCharString()
    lsb = min([P(p)[0] for c in contours for op in c for p in op[1:]])
    metrics[n] = (adv, lsb)

fb = FontBuilder(UPM, isTTF=False)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(cmap)
fam = 'Journal Hand'
fb.setupCFF(psName='JournalHand-Regular', fontInfo={'FullName': fam + ' Regular'}, charStringsDict=charstrings, privateDict={})
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=ASC, descent=DESC)
fb.setupNameTable({'familyName': fam, 'styleName': 'Regular', 'fullName': fam + ' Regular', 'psName': 'JournalHand-Regular', 'uniqueFontIdentifier': 'JournalHand-Regular-0.1', 'version': 'Version 0.1 (from journal photos)'})
fb.setupOS2(sTypoAscender=ASC, sTypoDescender=DESC, usWinAscent=ASC + 150, usWinDescent=-DESC + 100, sxHeight=XH, sCapHeight=650)
fb.setupPost(italicAngle=0)
fb.save(OUT)
print('saved', OUT, len(PICKS), 'glyphs')
