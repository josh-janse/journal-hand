"""Joins and stroke finishes, drawn into a bitmap before tracing.

Every glyph is rasterised onto a canvas in deslanted font units (R units per pixel). There:
  * cut stubs (ink that ran on into a neighbouring letter in the source word) are found by walking
    columns in from a cut edge while the column holds one thin run;
  * joined sides get a new pen stroke from the letter to a shared join point;
  * unjoined cut sides get a short tapered, round-ended finish instead of a flat cut.
Join points are defined once in final (slanted) space, so letters from pages with different slants
still meet on one centreline. Each side overshoots its join point along the shared tangent, so
neighbours overlap instead of butting.
"""
import numpy as np, cv2, potrace

R = 2.0            # font units per canvas pixel
S0 = 0.3           # reference slant for join x positions
XH = 400
# join centreline in final space: height (units above baseline) and slope dy/dx
JOINS = {'l': (118.0, 0.32), 'h': (292.0, -0.04)}
TJ = 100.0         # connector stroke width at the join (perpendicular), units
GAP = 70.0         # deslanted distance from the letter body to the join point, each side
SB = 20.0          # sidebearing beyond ink on unjoined sides
KEEP = 36.0        # how much of a cut stub to keep next to the body
HMAX = 170.0       # thickest column run that still counts as a connector stub
SUB = 16           # sub-pixel factor for cv2 drawing (shift=4)
FILL_REACH = 55.0  # how far from a drawn connector smooth_joins rounds off concave corners (units)
OVERSHOOT = 0.9    # each connector runs on past its join point by this many pen radii (the neighbours overlap)


def runs(col):
    d = np.diff(np.r_[0, col.astype(np.int8), 0])
    s = np.where(d == 1)[0]; e = np.where(d == -1)[0]
    return list(zip(s, e))


class Canvas:
    """ink bitmap in deslanted units; helper conversions between units (y up) and pixels (y down)"""

    def __init__(self, img, K, sc, oy, slant, margin=260):
        h, w = img.shape
        self.s = slant
        self.xa = -margin; self.yt = -oy * sc + margin
        yb = -(h / K + oy) * sc - margin
        W = int((w / K * sc + 2 * margin) / R) + 2; H = int((self.yt - yb) / R) + 2
        f = sc / K / R
        M = np.float32([[f, 0, -self.xa / R], [0, f, (self.yt + oy * sc) / R]])
        warped = cv2.warpAffine(img.astype(np.float32), M, (W, H), flags=cv2.INTER_LINEAR)
        # each source pixel covers f canvas pixels: blur by about half a source pixel before thresholding, so the
        # outline follows the stroke instead of the source pixel staircase
        if f > 1.2:
            warped = cv2.GaussianBlur(warped, (0, 0), 0.5 * f)
        self.ink = (warped >= 0.5).astype(np.uint8)

    def copy(self):
        c = Canvas.__new__(Canvas); c.__dict__.update(self.__dict__); c.ink = self.ink.copy()
        c.jm = None if getattr(self, 'jm', None) is None else self.jm.copy()
        return c

    def px(self, x, y): return ((x - self.xa) / R, (self.yt - y) / R)
    def ux(self, cx): return self.xa + cx * R
    def uy(self, cy): return self.yt - cy * R

    def disk(self, x, y, r, mark=False):
        cx, cy = self.px(x, y)
        c, rr = (int(round(cx * SUB)), int(round(cy * SUB))), max(1, int(round(r / R * SUB)))
        cv2.circle(self.ink, c, rr, 1, -1, lineType=cv2.LINE_8, shift=4)
        if mark:   # remember where a connector was drawn, for smooth_joins
            if getattr(self, 'jm', None) is None or self.jm.shape != self.ink.shape:
                self.jm = np.zeros_like(self.ink)
            cv2.circle(self.jm, c, rr, 1, -1, lineType=cv2.LINE_8, shift=4)

    def stroke(self, pts, radii):
        for (x, y), r in zip(pts, radii):
            self.disk(x, y, r)

    def cols(self):
        c = np.nonzero(self.ink.any(0))[0]; return c[0], c[-1]

    def ink_xrange(self):
        a, b = self.cols(); return self.ux(a), self.ux(b + 1)

    def fdir(self, m):
        """final-space tangent (1, m) -> unit deslanted direction"""
        v = np.array([1 - self.s * m, m]); return v / np.hypot(*v)


def bezier(p0, p1, p2, p3, n):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3), t[:, 0]


def find_stub(cv, side, ylo=-45.0, yhi=1e9):
    """walk columns in from the left (side=-1) or right (side=+1) ink edge while each holds one thin run.
    Only ink between ylo and yhi counts, so descenders are not mistaken for joining strokes.
    returns list of (col, top, bottom) from the edge inwards"""
    ink = cv.ink.copy()
    r0 = max(0, int(cv.px(0, ylo)[1]) + 1)
    ink[r0:] = 0
    r1 = max(0, int(cv.px(0, yhi)[1])) if yhi < 1e8 else 0
    ink[:r1] = 0
    c = np.nonzero(ink.any(0))[0]
    if len(c) == 0:
        return []
    j, step = (c[0], 1) if side < 0 else (c[-1], -1)
    out = []; prev = None
    while 0 <= j < ink.shape[1] and len(out) * R < 260:
        rr = runs(ink[:, j])
        if len(rr) != 1 or (rr[0][1] - rr[0][0]) * R > HMAX:
            break
        if (r1 > 0 and rr[0][0] <= r1) or rr[0][1] >= r0:   # stroke runs on past the band: not a stub
            break
        c = (rr[0][0] + rr[0][1]) / 2
        if prev is not None and abs(c - prev) > 8 / R * 2:
            break
        out.append((j, rr[0][0], rr[0][1])); prev = c; j += step
    return out


def bulge(cv, j, t_, b_, side):
    """shallow half-ellipse on a flat face at column j spanning rows t_..b_, bulging towards `side`"""
    h = (b_ - t_) * R
    if h < 36:
        return
    cx = j + (0.5 if side > 0 else 0.5); cy = (t_ + b_) / 2
    ax = min(0.3 * h, 28.0) / R; ay = (h / 2 + 2 * R) / R
    cv2.ellipse(cv.ink, (int(cx * SUB), int(cy * SUB)), (int(ax * SUB), int(ay * SUB)), 0, 0, 360, 1, -1,
                lineType=cv2.LINE_8, shift=4)


def clear_stub(cv, cols, face=False):
    """erase stub columns [(col, top, bottom)] without leaving slivers: clear a slightly dilated mask,
    then drop thin leftovers (an opening) in the neighbourhood of what was cleared"""
    if not cols:
        return
    m = np.zeros_like(cv.ink)
    for j, a_, b_ in cols:
        m[max(0, a_ - 2):b_ + 2, j] = 1
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    cv.ink[m > 0] = 0
    if face:   # the stub is gone completely: give the face it leaves on the body a convex end
        side = -1 if cols[0][0] < cols[-1][0] else 1
        cs = np.nonzero(m.any(0))[0]
        jin = cs[-1] + 1 if side < 0 else cs[0] - 1
        tb = (cols[-1][1], cols[-1][2])
        for t_, b_ in runs(cv.ink[:, jin]):
            if b_ > tb[0] - 4 and t_ < tb[1] + 4:
                bulge(cv, jin, t_, b_, side)
    round_near(cv, m)
    near = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))) > 0
    # drop tiny islands the clearing cut off
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv.ink, 8)
    for i in range(1, n):
        if st[i, 4] * R * R < 4000 and near[lab == i].any():
            cv.ink[lab == i] = 0


def stub_end(cv, stub, keep):
    """trim a stub so `keep` units remain next to the body; return attach point, radius and outward dir"""
    n = len(stub); k = min(n, int(round(keep / R)))
    edge = stub[n - k] if k > 0 else stub[-1]          # outermost column we keep (or the last stub column)
    clear_stub(cv, stub[:n - k])
    j, t, b = edge
    x = cv.ux(j + 0.5); y = cv.uy((t + b) / 2); r = (b - t) * R / 2
    # direction from a few columns of stub centreline around the trim point
    span = stub[max(0, n - k - 6): n - k + 6] if n > 1 else stub
    if len(span) >= 3:
        xs = np.array([cv.ux(c[0]) for c in span]); ys = np.array([cv.uy((c[1] + c[2]) / 2) for c in span])
        m = np.polyfit(xs, ys, 1)[0]
    else:
        m = 0.0
    side = -1 if stub[0][0] < stub[-1][0] else 1       # stub listed from the edge inwards
    d = np.array([side, side * m]); d /= np.hypot(*d)
    r = r / np.hypot(1.0, m)                           # the column run is the vertical cut; the pen width is across it
    return np.array([x, y]), r, d


def band_attach(cv, side, ylo, yhi, corner=False):
    """attach to the outermost ink in a height band. With corner=True take the top-outer corner instead
    (the start of the letter's top stroke), approached sloping down into the letter"""
    rows = slice(max(0, int(cv.px(0, yhi)[1])), int(cv.px(0, ylo)[1]) + 1)
    band = cv.ink[rows]
    ys, xs = np.nonzero(band)
    if len(xs) == 0:
        return None
    if corner:
        # top-outer extremum: highest y, outermost x, weighted equally (units)
        score = -(ys * R) + side * xs * R
        i = int(np.argmax(score))
        j, yy = xs[i], ys[i]
        r = TJ / 2 * 0.85
        x = cv.ux(j + 0.5) - side * r * 0.75; y = cv.uy(rows.start + yy + 0.5) - r * 0.75
        d = np.array([float(side), 0.55]); d /= np.hypot(*d)
        return np.array([x, y]), r, d
    cs = np.unique(xs)
    j = cs[0] if side < 0 else cs[-1]
    rr = runs(band[:, j]); t_, b_ = max(rr, key=lambda r: r[1] - r[0])
    r = min(TJ / 2, max(18.0, (b_ - t_) * R / 2))
    y = cv.uy(rows.start + (t_ + b_) / 2)
    x = cv.ux(j + 0.5) - side * r * 0.9
    return np.array([x, y]), r, np.array([float(side), 0.0])


def connect(cv, A, rA, dA, J, dJ, rJ, entering):
    """pen stroke between attach point A (outward dir dA) and join point J (tangent dJ, left to right),
    plus an overshoot past J along dJ so neighbouring glyphs overlap"""
    L = np.hypot(*(J - A))
    if entering:   # J -> A
        p0, p1, p2, p3 = J, J + dJ * L * 0.42, A + dA * L * 0.42, A
        r0, r1 = rJ, rA
    else:          # A -> J
        p0, p1, p2, p3 = A, A + dA * L * 0.42, J - dJ * L * 0.42, J
        r0, r1 = rA, rJ
    n = int(L / R * 4) + 8
    pts, t = bezier(p0, p1, p2, p3, n)
    sm = t * t * (3 - 2 * t)
    for (x, y), r in zip(pts, r0 + (r1 - r0) * sm):
        cv.disk(x, y, r, mark=True)
    ov = rJ * OVERSHOOT
    for u in np.linspace(0, ov, int(ov / R) * 2 + 2):
        q = J - dJ * u if entering else J + dJ * u
        cv.disk(q[0], q[1], rJ)


def finish(cv, A, rA, dA):
    """short tapered pen-lift at a cut end: continue outward, narrowing, round tip"""
    Lf = max(10.0, 0.8 * rA)
    for u in np.linspace(0, Lf, int(Lf / R) + 2):
        q = A + dA * u
        cv.disk(q[0], q[1], rA * (1 - 0.45 * u / Lf))


def round_cut(cv, stub):
    """remove a stub entirely and round the body where it was. A stub only a few pixels long is left alone:
    clearing it would only carve a flat face into the body"""
    if len(stub) < 5:
        return
    clear_stub(cv, stub, face=True)


def trace(ink):
    paths = potrace.Bitmap(~ink.astype(bool)).trace(turdsize=120, alphamax=1.1, opticurve=True, opttolerance=1.0)
    return paths


def round_near(cv, mask, depth=60.0, rad=26.0):
    """round corners left where `mask` was cleared: opening blended in by distance from the mask,
    through a slight blur, so the rounding fades out with no cliff"""
    k = int(rad / R) * 2 + 1
    ink = cv.ink.astype(np.float32)
    op = cv2.morphologyEx(cv.ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(np.float32)
    dist = cv2.distanceTransform((mask == 0).astype(np.uint8), cv2.DIST_L2, 5) * R
    w = np.clip(1 - dist / depth, 0, 1)
    g = lambda a: cv2.GaussianBlur(a, (0, 0), 2.5)
    cv.ink = ((w * g(op) + (1 - w) * g(ink)) >= 0.5).astype(np.uint8)


def round_edge(cv, side, depth=70.0, rad=24.0):
    """finish a flat cut. Tall flat faces first get a shallow convex bulge (half an ellipse), as if the
    stroke curved away there; then a morphological opening is blended in with a weight that fades from 1
    at the cut to 0 at `depth`, through a slight blur, so no cliff appears where it stops"""
    a, b = cv.cols()
    j = a if side < 0 else b
    for t_, b_ in runs(cv.ink[:, j]):
        h = (b_ - t_) * R
        if h >= 36:
            cx, cy = j + 0.5, (t_ + b_) / 2
            ax = min(0.3 * h, 28.0) / R; ay = (h / 2 + 2 * R) / R
            cv2.ellipse(cv.ink, (int(cx * SUB), int(cy * SUB)), (int(ax * SUB), int(ay * SUB)), 0, 0, 360, 1, -1,
                        lineType=cv2.LINE_8, shift=4)
    a, b = cv.cols()
    k = int(rad / R) * 2 + 1
    ink = cv.ink.astype(np.float32)
    op = cv2.morphologyEx(cv.ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(np.float32)
    g = lambda m: cv2.GaussianBlur(m, (0, 0), 2.5)
    x = np.arange(cv.ink.shape[1], dtype=np.float32)
    d = (x - a) if side < 0 else (b - x)
    w = np.clip(1 - d * R / depth, 0, 1)[None, :]
    f = w * g(op) + (1 - w) * g(ink)
    cv.ink = (f >= 0.5).astype(np.uint8)


# descenders: this hand writes them about 1.6 x-heights deep. Below the baseline the canvas is remapped by
# y -> k*y + (1-k)*Y1*sqrt(pi)/2*erf(y/Y1): slope 1 at the baseline (no kink), easing to k further down
DESC_K = 0.5
DESC_Y1 = 200.0


def desc_map(y):
    from scipy.special import erf
    y = np.minimum(np.asarray(y, float), 0.0)
    return DESC_K * y + (1 - DESC_K) * DESC_Y1 * np.sqrt(np.pi) / 2 * erf(y / DESC_Y1)


def compress_desc(cv):
    H, W = cv.ink.shape
    yo = cv.uy(np.arange(H) + 0.5)                       # output row centres, units
    grid = np.linspace(-3000, 0, 6001)
    yi = np.where(yo < 0, np.interp(yo, desc_map(grid), grid), yo)
    rows = (cv.yt - yi) / R - 0.5
    mx = np.tile(np.arange(W, dtype=np.float32), (H, 1))
    my = np.tile(rows.astype(np.float32)[:, None], (1, W))
    out = cv2.remap(cv.ink.astype(np.float32), mx, my, cv2.INTER_LINEAR, borderValue=0)
    cv.ink = (out >= 0.5).astype(np.uint8)


def smooth_joins(cv, sigma=9.0, reach=55.0, fillet=30.0, hole=1200.0, fill_reach=FILL_REACH):
    """smooth the outline where connectors were drawn and where they meet the letter: a Gaussian blur and
    re-threshold (curvature smoothing: notches, spurs and stamped lumps under ~2 sigma go, straight strokes keep
    their width and centreline), blended in with a weight that is 1 on the connector and fades to 0 at `reach`"""
    jm = getattr(cv, 'jm', None)
    if jm is None or not jm.any():
        return
    d = cv2.distanceTransform((jm == 0).astype(np.uint8), cv2.DIST_L2, 5) * R
    w = np.clip(1 - d / reach, 0, 1)
    # a small closing first, so the corner where a connector meets a stem becomes a fillet, not a notch
    k = int(2 * fillet / R) | 1
    closed = cv2.morphologyEx(np.pad(cv.ink, k), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))[k:-k, k:-k]
    # the closing must not shrink or fill a counter (the eye of an e, the bowl of an a): keep every enclosed hole
    n, lab, st, _ = cv2.connectedComponentsWithStats((cv.ink == 0).astype(np.uint8), 4)
    H_, W_ = cv.ink.shape
    for i in range(1, n):
        x, y, ww, hh, a = st[i]
        if x > 0 and y > 0 and x + ww < W_ and y + hh < H_ and a * R * R >= hole:
            closed[lab == i] = 0
    # the fillets apply in full within `fill_reach` of the connector (that covers where it meets the letter, and
    # a terminal of the letter hanging over it) and fade out over the next 40 units
    wf = np.clip(1 - (d - fill_reach) / 40.0, 0, 1)
    ink = wf * closed + (1 - wf) * cv.ink.astype(np.float32)
    b = cv2.GaussianBlur(ink, (0, 0), sigma / R)
    cv.ink = ((w * b + (1 - w) * ink) >= 0.5).astype(np.uint8)
    # slivers of paper trapped between a connector and the letter
    n, lab, st, _ = cv2.connectedComponentsWithStats((cv.ink == 0).astype(np.uint8), 4)
    near = w > 0.2
    for i in range(1, n):
        x, y, ww, hh, a = st[i]
        if x == 0 or y == 0 or x + ww >= cv.ink.shape[1] or y + hh >= cv.ink.shape[0]:
            continue
        if a * R * R < hole and near[lab == i].mean() > 0.5:
            cv.ink[lab == i] = 1
