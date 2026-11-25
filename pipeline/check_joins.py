"""check_joins.py font.otf [failures.png]: shape every lowercase pair (and every letter next to each real-ink
pair) with HarfBuzz and test each junction: one connected stroke, no thin neck, no thickness step. Then scan
every glyph for long straight edges along the cut direction (a sign of a blunt, square-cut end).
Needs uharfbuzz."""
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
S0 = 0.3; JY = {'l': 118, 'h': 292}; HIGH = set('bhovwrt')
sc = 0.25  # px per unit
LC = 'abcdefghijklmnopqrstuvwxyz'
def shape(t):
    b = hb.Buffer(); b.add_str(t); b.guess_segment_properties(); hb.shape(font, b, {})
    return [(order[i.codepoint], p.x_advance) for i, p in zip(b.glyph_infos, b.glyph_positions)]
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
for txt in tests:
    gl = shape(txt)
    for k in range(len(gl) - 1):
        (g1, a1), (g2, a2) = gl[k], gl[k + 1]
        if not (is_lc(g1) and is_lc(g2)): continue
        c1 = g1.split('.')[0][-1]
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
