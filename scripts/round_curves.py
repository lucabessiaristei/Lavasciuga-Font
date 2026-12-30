#MenuTitle: Round Curves
# -*- coding: utf-8 -*-
"""
Makes the SELECTED curve segments rounder and more even. No node is added or removed
(compatibility is kept) and the ends of the selection keep joining what comes next smoothly.
- Select segments (or their nodes) in an Edit tab. A segment counts as selected when both
  its on-curve nodes are selected, or at least one of its handles is.
- Consecutive selected segments joined by smooth nodes are solved together, minimising the
  variation of curvature: a circular arc where possible, the fairest curve elsewhere.
- Smooth nodes inside the selection may slide along their tangent (width and height do not
  change at extremes) and, away from extremes, rotate it. Where the curve runs into a straight
  line the bend starts gradually (SOFTNESS) and the node may slide along that line.
- MAX_SLIDE = 0 keeps every node where it is.
- Single-curve round caps become true semicircles.
"""
import math
try:
    from GlyphsApp import Glyphs
    from Foundation import NSPoint
except ImportError:      # outside Glyphs (tests)
    Glyphs = None

STRENGTH = 1.0       # 1.0 = full correction, 0.5 = halfway from the current shape
MAX_SLIDE = 40       # units: how far a node may slide along its own tangent (0 = only handles move)
MAX_ROTATION = 8     # degrees: how far the tangent of an inner smooth node may rotate
CORNER_ROTATION = 15 # degrees: same, for the curve's tangent at a corner that ends the selection
SOFTNESS = 1.5       # transition from a straight line into the curve: 0 = plain arc, higher = more
                     # gradual. 1.5 is about what the D and B of this font have (caps excluded)
HOLD = 5.0           # how strongly the outline stays near the drawing: lower = rounder, higher = more
                     # faithful. It grows by itself from 3 segments on, where shapes would drift
MAX_CHANGE = 12      # units: the outline never moves more than about this (caps excluded)
CAP_RATIO = 0.6667   # cap handle length / cap width: 0.6667 = semicircle, higher = squarer
SMOOTH_TOL = 8       # degrees: a node bending less than this is treated as smooth
AXIS_TOL = 4         # degrees: tangents this close to horizontal/vertical are locked on it

SAMPLES = 12         # per segment


def angle_diff(a, b):
    return (a - b + math.pi) % (2 * math.pi) - math.pi


def direction(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def distance(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def solve(M, v):
    n = len(v)
    A = [row[:] + [v[i]] for i, row in enumerate(M)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        if abs(A[p][c]) < 1e-14:
            return None
        A[c], A[p] = A[p], A[c]
        for r in range(c + 1, n):
            f = A[r][c] / A[c][c]
            if f:
                for k in range(c, n + 1):
                    A[r][k] -= f * A[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (A[r][n] - sum(A[r][k] * x[k] for k in range(r + 1, n))) / A[r][r]
    return x


def curvature_samples(p0, p1, p2, p3):
    """[(curvature, speed)] at evenly spaced t, both ends included."""
    a = (p1[0] - p0[0], p1[1] - p0[1])
    b = (p2[0] - p1[0], p2[1] - p1[1])
    c = (p3[0] - p2[0], p3[1] - p2[1])
    out = []
    for i in range(SAMPLES + 1):
        t = i / float(SAMPLES)
        u = 1 - t
        dx = 3 * (u * u * a[0] + 2 * u * t * b[0] + t * t * c[0])
        dy = 3 * (u * u * a[1] + 2 * u * t * b[1] + t * t * c[1])
        ex = 6 * (u * (b[0] - a[0]) + t * (c[0] - b[0]))
        ey = 6 * (u * (b[1] - a[1]) + t * (c[1] - b[1]))
        s = max(math.hypot(dx, dy), 1e-6)
        out.append(((dx * ey - dy * ex) / s ** 3, s))
    return out


def soft_limit(v, low, high):
    """v squeezed smoothly between -low and high, unchanged near 0."""
    if v >= 0:
        return high * math.tanh(v / high) if high > 0 else 0.0
    return -low * math.tanh(-v / low) if low > 0 else 0.0


def fair(points, closed, ends=("fixed", "fixed")):
    """points: list of [p0, p1, p2, p3], consecutive. ends: what the first / last node joins:
    "corner", "fixed", or (length, direction) of the straight line it runs into.
    Returns the new [p0, p1, p2, p3] of each segment."""
    n = len(points)
    size = sum(distance(q[0], q[3]) for q in points) / n
    P = [[(x / size, y / size) for x, y in q] for q in points]
    chords = [distance(q[0], q[3]) for q in P]
    reach = MAX_SLIDE / size
    # joint j sits before segment j; the last one closes an open chain
    joints = n if closed else n + 1
    theta, turn, slide = [], [], []          # tangent, allowed rotation, allowed slide (back, forward)
    for j in range(joints):
        inner = closed or 0 < j < n
        out_dir = direction(P[j % n][0], P[j % n][1]) if j < n else None
        in_dir = direction(P[j - 1][2], P[j - 1][3]) if (closed or j > 0) else None
        if inner:
            mid = in_dir + angle_diff(out_dir, in_dir) / 2.0
        else:
            mid = out_dir if out_dir is not None else in_dir
            if not isinstance(ends[0 if j == 0 else 1], str):
                mid = ends[0 if j == 0 else 1][1]        # exactly in line with the straight part
        quarter = round(mid / (math.pi / 2)) * math.pi / 2
        lock = abs(angle_diff(mid, quarter)) <= math.radians(AXIS_TOL)
        if inner:
            near = 0.45 * min(chords[j % n], chords[j - 1])
            theta.append(quarter if lock else mid)
            turn.append(0.0 if lock else math.radians(MAX_ROTATION))
            slide.append((min(reach, near), min(reach, near)))
            continue
        end = ends[0 if j == 0 else 1]
        theta.append(mid)
        turn.append(math.radians(CORNER_ROTATION) if end == "corner" and not lock else 0.0)
        if isinstance(end, str):
            slide.append((0.0, 0.0))
        else:                                # into the line at most its length, less a little
            room, far = min(reach, 0.95 * end[0] / size), min(reach, 0.45 * chords[0 if j == 0 else -1])
            slide.append((room, far) if j == 0 else (far, room))
    rot = [j for j in range(joints) if turn[j] > 0]
    sld = [j for j in range(joints) if max(slide[j]) > 0]
    spots = [P[j % n][0] if j < n else P[-1][3] for j in range(joints)]

    x0 = []
    for q in P:
        x0 += [math.log(max(distance(q[0], q[1]), 1e-3)), math.log(max(distance(q[2], q[3]), 1e-3))]
    x0 += [0.0] * (len(rot) + len(sld))

    def build(x):
        th, at = theta[:], spots[:]
        for k, j in enumerate(sld):          # along the original tangent, so extremes keep their value
            d = soft_limit(x[2 * n + len(rot) + k], *slide[j])
            at[j] = (at[j][0] + d * math.cos(theta[j]), at[j][1] + d * math.sin(theta[j]))
        for k, j in enumerate(rot):
            th[j] += turn[j] * math.tanh(x[2 * n + k])
        out = []
        for i in range(n):
            a, b = math.exp(x[2 * i]), math.exp(x[2 * i + 1])
            p, q, t0, t1 = at[i], at[(i + 1) % joints], th[i], th[(i + 1) % joints]
            out.append((p, (p[0] + a * math.cos(t0), p[1] + a * math.sin(t0)),
                        (q[0] - b * math.cos(t1), q[1] - b * math.sin(t1)), q))
        return out

    hold = [HOLD * max(1.0, n / 2.0) ** 2]
    marks = []                               # points of the drawing with their normals
    for q in P:
        row = []
        for t in (0.15, 0.3, 0.5, 0.7, 0.85):
            u = 1 - t
            w = (u*u*u, 3*u*u*t, 3*u*t*t, t*t*t)
            d = (-u*u, u*u - 2*u*t, 2*u*t - t*t, t*t)
            dx, dy = (sum(c * p[e] for c, p in zip(d, q)) for e in (0, 1))
            s = math.hypot(dx, dy) or 1.0
            row.append((w, sum(c * p[0] for c, p in zip(w, q)), sum(c * p[1] for c, p in zip(w, q)), -dy / s, dx / s))
        marks.append(row)

    def drift(row, seg):
        return [(sum(c * p[0] for c, p in zip(w, seg)) - px) * nx + (sum(c * p[1] for c, p in zip(w, seg)) - py) * ny
                for w, px, py, nx, ny in row]

    def residuals(x):
        r, tips = [], []
        shape = build(x)
        # curvature change is weighed by the current size, so growing is no way to look rounder
        grown = (sum(distance(q[0], q[3]) for q in shape) / n) ** 1.5
        for i, seg in enumerate(shape):
            k = curvature_samples(*seg)
            for (k0, s0), (k1, s1) in zip(k, k[1:]):
                r.append(grown * (k1 - k0) / math.sqrt((s0 + s1) / (2.0 * SAMPLES)))
            tips.append((k[0][0], k[-1][0]))
            r += [hold[0] * v for v in drift(marks[i], seg)]
            for v in (x[2 * i], x[2 * i + 1]):   # keep handles within a sane length
                e = v - math.log(chords[i])
                r.append(10.0 * max(0.0, e + 0.1, -2.5 - e))
        for j in range(joints):
            if closed or 0 < j < n:
                r.append(3.0 * (tips[j % n][0] - tips[j - 1][1]))
        for end, bend in zip(ends, (tips[0][0], tips[-1][1])):
            if not closed and not isinstance(end, str):    # a straight line has no curvature: start near it
                r.append(SOFTNESS * grown ** (2.0 / 3.0) * bend)
        for k in range(len(rot)):
            r.append(0.05 * x[2 * n + k])
        for k in range(len(sld)):
            r.append(0.1 * x[2 * n + len(rot) + k])
        return r

    # Levenberg-Marquardt with a numeric Jacobian
    def descend(x):
        r = residuals(x)
        cost, lam = sum(v * v for v in r), 1e-2
        for _ in range(60):
            cols = []
            for k in range(len(x)):
                y = x[:]
                y[k] += 1e-5
                cols.append([(p - q) / 1e-5 for p, q in zip(residuals(y), r)])
            H = [[sum(p * q for p, q in zip(a, b)) for b in cols] for a in cols]
            g = [-sum(p * q for p, q in zip(a, r)) for a in cols]
            before = cost
            while lam < 1e8:
                step = solve([[v + (lam * (H[i][i] + 1e-9) if i == j else 0.0) for j, v in enumerate(row)]
                              for i, row in enumerate(H)], g)
                if step:
                    step = [max(-0.5, min(0.5, s)) for s in step]
                    y = [p + q for p, q in zip(x, step)]
                    ry = residuals(y)
                    cy = sum(v * v for v in ry)
                    if cy < cost:
                        x, r, cost, lam = y, ry, cy, lam / 5.0
                        break
                lam *= 4.0
            if before - cost < 1e-7 * (before + 1e-9):
                break
        return cost, x

    # second start from neutral handles, in case the current ones are a bad local minimum
    neutral = []
    for c in chords:
        neutral += [math.log(0.37 * c)] * 2
    for _ in range(8):
        best = min(descend(x0), descend(neutral + [0.0] * (len(rot) + len(sld))), key=lambda q: q[0])[1]
        if max(abs(v) for row, seg in zip(marks, build(best)) for v in drift(row, seg)) * size <= MAX_CHANGE:
            break
        hold[0] *= 2.0                       # moved too far from the drawing: hold it tighter
    x = [a + STRENGTH * (b - a) for a, b in zip(x0, best)]
    return [[(px * size, py * size) for px, py in seg] for seg in build(x)]


def cap(q, ends):
    """The round cap q made a semicircle, or None when q is not a cap."""
    d0, d1 = direction(q[0], q[1]), direction(q[2], q[3])
    if abs(angle_diff(d0, d1)) < math.radians(150):
        return None
    chord, w = direction(q[0], q[3]), distance(q[0], q[3])
    if w < 1:
        return None
    turned = angle_diff(d0, chord)
    square = chord + math.copysign(math.pi / 2, turned)
    if abs(angle_diff(d0, square)) > math.radians(20) or abs(angle_diff(d1, square + math.pi)) > math.radians(20):
        return None
    if ends[0] != "fixed":        # in line with the stem, or square on the chord at a corner
        d0 += STRENGTH * angle_diff(square if ends[0] == "corner" else ends[0][1], d0)
    if ends[1] != "fixed":
        d1 += STRENGTH * angle_diff(square + math.pi if ends[1] == "corner" else ends[1][1], d1)
    a = distance(q[0], q[1]) + STRENGTH * (CAP_RATIO * w - distance(q[0], q[1]))
    b = distance(q[2], q[3]) + STRENGTH * (CAP_RATIO * w - distance(q[2], q[3]))
    shift = 0.0
    if not isinstance(ends[0], str) and not isinstance(ends[1], str):
        # slide along the stem so that the tip of the cap stays where it is
        shift = 0.375 * (distance(q[0], q[1]) + distance(q[2], q[3]) - a - b)
        shift = max(-min(MAX_SLIDE, 0.95 * ends[0][0], 0.95 * ends[1][0]), min(MAX_SLIDE, shift))
    p0 = (q[0][0] + shift * math.cos(d0), q[0][1] + shift * math.sin(d0))
    p3 = (q[3][0] - shift * math.cos(d1), q[3][1] - shift * math.sin(d1))
    return [p0, (p0[0] + a * math.cos(d0), p0[1] + a * math.sin(d0)),
            (p3[0] - b * math.cos(d1), p3[1] - b * math.sin(d1)), p3]


def round_path(pts, off, selected):
    """pts: [(x, y)], off / selected: [bool]. Returns {node index: (x, y)} for the moved points."""
    n = len(pts)
    segs = []            # indices of (p0, p1, p2, p3), in path order
    for i in range(n):
        if not off[i] and off[i - 1] and off[i - 2] and not off[i - 3]:
            segs.append(((i - 3) % n, (i - 2) % n, (i - 1) % n, i))
    segs = [s for s in segs if (selected[s[0]] and selected[s[3]]) or selected[s[1]] or selected[s[2]]]
    segs = [s for s in segs if distance(pts[s[0]], pts[s[1]]) > 0.5 and distance(pts[s[2]], pts[s[3]]) > 0.5]

    def joined(s, t):
        return s[3] == t[0] and abs(angle_diff(direction(pts[s[2]], pts[s[3]]),
                                               direction(pts[t[0]], pts[t[1]]))) <= math.radians(SMOOTH_TOL)

    chains = []
    for s in segs:
        if chains and joined(chains[-1][-1], s):
            chains[-1].append(s)
        else:
            chains.append([s])
    closed = False
    if chains and joined(chains[-1][-1], chains[0][0]):
        if len(chains) == 1:
            closed = len(chains[0]) > 1
        else:
            chains[0] = chains.pop() + chains[0]

    def beyond(node, inner_dir, step):
        """What the end node of a chain joins on the other side."""
        k = (node + step) % n
        while distance(pts[node], pts[k]) < 0.01 and k != node:
            k = (k + step) % n
        d = direction(pts[k], pts[node]) if step < 0 else direction(pts[node], pts[k])
        if abs(angle_diff(d, inner_dir)) > math.radians(SMOOTH_TOL):
            return "corner"
        return "fixed" if off[k] or off[(node + step) % n] else (distance(pts[node], pts[k]), d)

    moved = {}
    for chain in chains:
        q = [[pts[k] for k in s] for s in chain]
        first, last = chain[0], chain[-1]
        ends = (beyond(first[0], direction(pts[first[0]], pts[first[1]]), -1),
                beyond(last[3], direction(pts[last[2]], pts[last[3]]), 1))
        single = cap(q[0], ends) if len(chain) == 1 else None
        new = [single] if single else fair(q, closed, ends)
        for s, seg in zip(chain, new):
            for k, p in zip(s, seg):
                moved[k] = p
    return moved


def show_log():
    try:
        Glyphs.showMacroWindow()
    except Exception:
        pass


def main():
    print("Round Curves")
    font = Glyphs.font
    layers = font.selectedLayers if font else None
    if not layers or len(layers) != 1:
        print("Open one glyph in an Edit tab and select the segments to round.")
        show_log()
        return
    layer = layers[0]
    count, handles, slid = 0, 0.0, 0.0
    layer.parent.beginUndo()
    try:
        for path in layer.paths:
            nodes = list(path.nodes)
            pts = [(nd.position.x, nd.position.y) for nd in nodes]
            moved = round_path(pts, [nd.type == "offcurve" for nd in nodes], [bool(nd.selected) for nd in nodes])
            for k, (x, y) in moved.items():
                nodes[k].position = NSPoint(round(x, 1), round(y, 1))
                d = distance(pts[k], (x, y))
                if nodes[k].type == "offcurve":
                    handles = max(handles, d)
                    count += 1
                else:
                    slid = max(slid, d)
    finally:
        layer.parent.endUndo()
    if count:
        print("%s: rounded %d segments. Largest move: handles %.1f, nodes %.1f units" % (layer.parent.name, count // 2, handles, slid))
    else:
        print("No curve segment selected.")
        show_log()


if Glyphs is not None:
    main()
