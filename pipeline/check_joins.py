"""check_joins.py font.otf [failures.png]: shape every lowercase pair (and every letter next to each real-ink
pair) with HarfBuzz and test each junction: one connected stroke, no thin neck, no thickness step. Then scan
every glyph for long straight edges along the cut direction (a sign of a blunt, square-cut end), and look for
valleys at every junction: a dip or notch in the outline where a join meets a letter (see `valleys`).
Writes failures.png and, beside it, failures_valleys.png. Needs uharfbuzz."""
import sys, numpy as np, cv2
from fontTools.pens.basePen import BasePen
class Poly(BasePen):
    def __init__(s, gs): super().__init__(gs); s.polys=[]; s.cur=[]
    def _moveTo(s,p): s.cur=[p]
    def _lineTo(s,p): s.cur.append(p)
    def _curveToOne(s,a,b,c):
        p0=s.cur[-1]
        for t in np.linspace(0,1,16)[1:]:
            mt=1-t; s.cur.append((mt**3*p0[0]+3*mt*mt*t*a[0]+3*mt*t*t*b[0]+t**3*c[0], mt**3*p0[1]+3*mt*mt*t*a[1]+3*mt*t*t*b[1]+t**3*c[1]))
    def _closePath(s): s.polys.append(s.cur); s.cur=[]
def draw(img, gs, name, x0, base, sc, val=0):
    pen=Poly(gs); gs[name].draw(pen)
    m=np.zeros(img.shape[:2],np.uint8)
    for p in pen.polys:
        if len(p)<3: continue
        q=np.array([[(x0+px*sc)*16,(base-py*sc)*16] for px,py in p],np.int32)
        t=np.zeros_like(m); cv2.fillPoly(t,[q],1,lineType=cv2.LINE_8,shift=4); m^=t
    img[m>0]=val
    return m
import sys, numpy as np, cv2, uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen

fp = sys.argv[1]; outp = sys.argv[2] if len(sys.argv) > 2 else None
data = open(fp, 'rb').read(); font = hb.Font(hb.Face(data))
tt = TTFont(fp); gs = tt.getGlyphSet(); order = tt.getGlyphOrder()
S0 = 0.3; JY = {'l': 118, 'h': 292}; HIGH = set('bhovwrts')
sc = 0.25  # px per unit
LC = 'abcdefghijklmnopqrstuvwxyz'
def shape(t):
    b = hb.Buffer(); b.add_str(t); b.guess_segment_properties(); hb.shape(font, b, {})
    return [(order[i.codepoint], p.x_advance) for i, p in zip(b.glyph_infos, b.glyph_positions)]
# --- valleys. Along each junction (VW units either side of the join point) follow the stroke that carries the
# join line, column by column (each run overlapping the last), out to the letters on both sides and VIN units
# into them. In that band (the stroke plus VPAD units above and below) close the outline with a disk of radius
# VR: what the closing adds outside the ink is a concave corner sharper than the pen could make (a notch, a dip
# where the join meets the letter). Its depth into the closed shape over VD units is a valley.
VS = 0.5; VD = 8.0; VR = 15.0; VW = 130.0; VIN = 30.0; VPAD = 30.0
_k = int(VR * VS) * 2 + 1; _K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (_k, _k))
def runs1(col):
    d = np.diff(np.r_[0, col.astype(np.int8), 0]); return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))
def valley(gs, g1, g2, a1, c1):
    a2 = gs[g2].width
    W = int((a1 + a2 + 800) * VS); H = int(1400 * VS); base = int(950 * VS); x0 = 100 * VS
    ink = (draw(np.zeros((H, W), np.uint8), gs, g1, x0, base, VS, 1) | draw(np.zeros((H, W), np.uint8), gs, g2, x0 + a1 * VS, base, VS, 1)).astype(np.uint8)
    yJ = JY['h' if c1 in HIGH else 'l']
    jx = x0 + (a1 + S0 * yJ) * VS
    x_c = int(round(jx)); yl = base - yJ * VS
    rr = runs1(ink[:, x_c]) if 0 <= x_c < W else []
    hit = [r for r in rr if r[0] <= yl < r[1]]
    band = np.zeros_like(ink, bool); pad = int(VPAD * VS)
    if hit:
        th0 = hit[0][1] - hit[0][0]
        for step in (-1, 1):
            cur = hit[0]; inside = 0; x = x_c
            while abs(x - jx) <= VW * VS and 0 <= x < W:
                band[max(0, cur[0] - pad):cur[1] + pad, x] = True
                if cur[1] - cur[0] > 2.2 * th0: inside += 1
                if inside / VS >= VIN: break
                x += step
                if not (0 <= x < W): break
                nxt = [r for r in runs1(ink[:, x]) if r[0] < cur[1] and r[1] > cur[0]]
                if not nxt: break
                cur = (min(r[0] for r in nxt), max(r[1] for r in nxt))
    closed = cv2.morphologyEx(np.pad(ink, _k), cv2.MORPH_CLOSE, _K)[_k:-_k, _k:-_k]
    n, lab, st, _ = cv2.connectedComponentsWithStats((ink == 0).astype(np.uint8), 4)
    outside = np.isin(lab, [i for i in range(1, n) if st[i, 0] == 0 or st[i, 1] == 0 or st[i, 0] + st[i, 2] >= W or st[i, 1] + st[i, 3] >= H])
    v = (closed > 0) & outside & band
    if not v.any():
        return 0.0, None, ink, base, jx, yJ
    dist = cv2.distanceTransform(closed, cv2.DIST_L2, 5) / VS
    dv = np.where(v, dist, 0); i = int(np.argmax(dv)); yy, xx = divmod(i, W)
    return float(dv.max()), (xx, (base - yy) / VS, 0), ink, base, jx, yJ
def valley_tile(ink, base, jx, yJ, where, label, size=(260, 220)):
    img = cv2.cvtColor((1 - ink) * 255, cv2.COLOR_GRAY2BGR)
    if where: cv2.circle(img, (int(where[0]), int(base - where[1] * VS)), 4, (0, 0, 255), -1)
    yc = int(base - yJ * VS); img = img[max(0, yc - 110):yc + 110, max(0, int(jx) - 130):int(jx) + 130]
    img = cv2.resize(img, size); cv2.putText(img, label, (3, 14), 0, 0.4, (200, 0, 0), 1); return img

bad = []; tiles = []
LIGS = sorted({n.split('.')[0] for n in order if '_' in n.split('.')[0] and n.split('.')[0].replace('_', '').isalpha()})
# each pair is tested bare and inside low (n) and high (o) neighbours, so the mid-word forms (.lx, .hx) are covered
tests = []
for a, z in (('', ''), ('n', 'n'), ('o', 'o')):
    tests += [a + c1 + c2 + z for c1 in LC for c2 in LC]
    for lg in LIGS:
        s = lg.replace('_', '')
        tests += [a + c + s + z for c in LC] + [a + s + c + z for c in LC]
def is_lc(n): b = n.split('.')[0]; return b.replace('_', '').isalpha() and b.replace('_', '').islower() and len(b.replace('_', '')) <= 2 and (len(b) == 1 or '_' in b)
junctions = {}
for txt in tests:
    gl = shape(txt)
    for k in range(len(gl) - 1):
        (g1, a1), (g2, a2) = gl[k], gl[k + 1]
        if not (is_lc(g1) and is_lc(g2)): continue
        c1 = g1.split('.')[0][-1]
        junctions.setdefault((g1, g2), (txt, a1, c1))
        W = int((a1 + a2 + 800) * sc); H = int(1400 * sc); base = int(950 * sc); x0 = 100 * sc
        m1 = draw(np.zeros((H, W), np.uint8), gs, g1, x0, base, sc, 1)
        m2 = draw(np.zeros((H, W), np.uint8), gs, g2, x0 + a1 * sc, base, sc, 1)
        ink = (m1 | m2).astype(np.uint8)
        yJ = JY['h' if c1 in HIGH else 'l']
        jx = x0 + (a1 + S0 * yJ) * sc; jy = base - yJ * sc
        n, lab = cv2.connectedComponents(ink, connectivity=8)
        l = lab[int(jy), int(jx)]
        why = []
        if l == 0: why.append('no ink at join')
        else:
            comp = lab == l
            f1 = (comp & (m1 > 0)).sum() / max(1, m1.sum()); f2 = (comp & (m2 > 0)).sum() / max(1, m2.sum())
            if f1 < 0.6 or f2 < 0.6: why.append(f'split {f1:.2f}/{f2:.2f}')
            m = 0.32 if yJ == 118 else -0.04
            th = []
            for u in np.linspace(-35, 35, 8):
                xx = int(jx + u * sc); yy = jy - m * u * sc
                col = ink[:, xx]; y = int(round(yy))
                if not col[y]: th.append(0); continue
                t = y; b = y
                while t > 0 and col[t - 1] and (y - t) < 100 * sc: t -= 1
                while b < H - 1 and col[b + 1] and (b - y) < 100 * sc: b += 1
                th.append((b - t + 1) / sc)
            th = np.array(th)
            if th.min() < 60: why.append(f'thin {th.min():.0f}')
            if np.abs(np.diff(th)).max() > 40: why.append(f'step {np.abs(np.diff(th)).max():.0f}')
        if why:
            bad.append((txt, g1, g2, why))
            if outp and len(tiles) < 60:
                v = cv2.cvtColor((1 - ink) * 255, cv2.COLOR_GRAY2BGR); cv2.circle(v, (int(jx), int(jy)), 3, (0, 0, 255), -1)
                cv2.putText(v, txt, (4, 14), 0, 0.5, (0, 0, 200), 1); tiles.append(cv2.resize(v, (240, 120)))
NJ = len(tests)
print(f'junctions failing: {len(bad)} (from {NJ} test strings)')
for b in bad[:40]: print(' ', b)
import collections; print(collections.Counter(w.split()[0] for b in bad for w in b[3]))
# blunt ends: straight outline segments running along the cut direction (slanted vertical), longer than 0.6 T
T = 100; blunt = []
for gname in order:
    rp = RecordingPen(); gs[gname].draw(rp); cur = None
    for op, args in rp.value:
        if op == 'moveTo': cur = args[0]; start = cur
        elif op == 'lineTo':
            p = args[0]; dx, dy = p[0] - cur[0], p[1] - cur[1]; L = np.hypot(dx, dy)
            if L > 0.6 * T and abs(dy) > 0.8 * L * 0.95 and abs(dx - 0.3 * dy) < 0.25 * L: blunt.append((gname, round(L)))
            cur = p
        elif op in ('curveTo', 'qCurveTo'): cur = args[-1]
print('blunt straight edges:', len(blunt), blunt[:30])
if outp and tiles:
    rows = [np.hstack(tiles[i:i + 6] + [np.full((120, 240, 3), 255, np.uint8)] * (6 - len(tiles[i:i + 6]))) for i in range(0, len(tiles), 6)]
    cv2.imwrite(outp, np.vstack(rows))

# valleys: a pen join flows on without a dip where the connector meets the letter (see valley() below)
valleys = []; vt = []
for (g1, g2), (txt, a1, c1) in sorted(junctions.items()):
    worst, where, ink, base, jx, yJ = valley(gs, g1, g2, a1, c1)
    if worst > VD:
        valleys.append((txt, g1, g2, round(float(worst), 1)))
        if outp and len(vt) < 72:
            vt.append(valley_tile(ink, base, jx, yJ, where, f'{g1} {g2} {worst:.0f}'))
print(f'valleys deeper than {VD:.0f} units: {len(valleys)} (of {len(junctions)} distinct junctions); deeper than 12: {sum(v_[3] > 12 for v_ in valleys)}, than 16: {sum(v_[3] > 16 for v_ in valleys)}')
for v_ in sorted(valleys, key=lambda t: -t[3])[:25]: print(' ', v_)
import collections as _c
print('valleys by glyph:', _c.Counter([v_[1] for v_ in valleys] + [v_[2] for v_ in valleys]).most_common(40))
if outp and vt:
    rows = [np.hstack(vt[i:i + 6] + [np.full((220, 260, 3), 255, np.uint8)] * (6 - len(vt[i:i + 6]))) for i in range(0, len(vt), 6)]
    cv2.imwrite(outp.rsplit('.', 1)[0] + '_valleys.png', np.vstack(rows))
