# -*- coding: utf-8 -*-
"""
Shared code of the scripts that compare two masters: Make Black, Match Nodes to Regular, Copy Sidebearings,
Reset to Regular. Not a script: it lives outside scripts/ so that Glyphs does not list it.
"""
from GlyphsApp import Glyphs, GSComponent
from Foundation import NSPoint
import math

SOURCE_MASTER = "Regular"            # reference master; in fonts without it, the first master
MARK = "lavasciugaOffset"            # layer userData key: offset applied to the layer
CHECK_TAG = "offset-check"           # glyph tag for inverted / self-intersecting contours
INCOMPATIBLE_TAG = "offset-incompatible"
MAX_DEVIATION = 3.0                  # units: repair refuses to merge extra nodes if the outline would move more

def unit(vx, vy):
    L = math.hypot(vx, vy)
    return (vx / L, vy / L) if L > 1e-12 else (0.0, 0.0)

def bez(p, u):
    m = 1 - u
    return (m*m*m*p[0][0] + 3*m*m*u*p[1][0] + 3*m*u*u*p[2][0] + u*u*u*p[3][0],
            m*m*m*p[0][1] + 3*m*m*u*p[1][1] + 3*m*u*u*p[2][1] + u*u*u*p[3][1])

def der(p, u):
    m = 1 - u
    return (3*m*m*(p[1][0]-p[0][0]) + 6*m*u*(p[2][0]-p[1][0]) + 3*u*u*(p[3][0]-p[2][0]),
            3*m*m*(p[1][1]-p[0][1]) + 6*m*u*(p[2][1]-p[1][1]) + 3*u*u*(p[3][1]-p[2][1]))

def seg_tangent(seg, t):
    kind, P = seg
    if kind == "l":
        return unit(P[1][0]-P[0][0], P[1][1]-P[0][1])
    for eps in (0.0, 1e-4, 1e-3, 1e-2):
        tt = min(max(t if t < 0.5 else t, 0.0), 1.0)
        tt = tt + eps if t < 0.5 else tt - eps
        v = unit(*der(P, tt))
        if v != (0.0, 0.0):
            return v
    return unit(P[3][0]-P[0][0], P[3][1]-P[0][1])

def seg_point(seg, t):
    kind, P = seg
    if kind == "l":
        return (P[0][0] + (P[1][0]-P[0][0])*t, P[0][1] + (P[1][1]-P[0][1])*t)
    return bez(P, t)

def off_point(seg, t, d):
    x, y = seg_point(seg, t)
    tx, ty = seg_tangent(seg, t)
    return (x + ty*d, y - tx*d)   # right-hand normal = outward for correctly oriented paths

def off_polyline(seg, d, ts, te, n=96):
    if seg[0] == "l":
        n = 1
    return [(ts + (te-ts)*k/n, off_point(seg, ts + (te-ts)*k/n, d)) for k in range(n+1)]

def _isect(p, p2, q, q2):
    rx, ry = p2[0]-p[0], p2[1]-p[1]
    sx, sy = q2[0]-q[0], q2[1]-q[1]
    den = rx*sy - ry*sx
    if abs(den) < 1e-12:
        return None
    qpx, qpy = q[0]-p[0], q[1]-p[1]
    t = (qpx*sy - qpy*sx) / den
    u = (qpx*ry - qpy*rx) / den
    return t, u

def _line_line(p, dp, q, dq):
    den = dp[0]*dq[1] - dp[1]*dq[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0]-p[0])*dq[1] - (q[1]-p[1])*dq[0]) / den
    return (p[0] + dp[0]*t, p[1] + dp[1]*t)

def offset_contour(old, types, d, samples=32):
    """old: [(x,y)], types: 'line'/'curve'/'offcurve' (Glyphs order, closed path).
    Returns new coordinates with identical structure."""
    n = len(old)
    on = [i for i in range(n) if types[i] != "offcurve"]
    if len(on) < 2:
        return list(old)
    # segments keyed by their start on-curve index
    segs = {}
    for k, i in enumerate(on):
        j = on[(k+1) % len(on)]
        if types[(i+1) % n] == "offcurve":
            segs[i] = ("c", [old[i], old[(i+1) % n], old[(i+2) % n], old[j]]), j
        else:
            segs[i] = ("l", [old[i], old[j]]), j
    prev_of = {segs[i][1]: i for i in on}
    t_start = {i: 0.0 for i in on}
    t_end = {i: 1.0 for i in on}
    new = list(old)

    for v in on:
        s_in, s_out = segs[prev_of[v]][0], segs[v][0]
        ti, to = seg_tangent(s_in, 1.0), seg_tangent(s_out, 0.0)
        cross = ti[0]*to[1] - ti[1]*to[0]
        dot = ti[0]*to[0] + ti[1]*to[1]
        smooth = dot > 0.9995
        a_end = off_point(s_in, 1.0, d)
        b_start = off_point(s_out, 0.0, d)
        if smooth:
            new[v] = ((a_end[0]+b_start[0])/2, (a_end[1]+b_start[1])/2)
            continue
        # concave corner (turns left for outward-right normals): offsets overlap -> true intersection
        if cross < 0 or dot < -0.95:
            A = off_polyline(s_in, d, 0.0, 1.0)
            B = off_polyline(s_out, d, 0.0, 1.0)
            best = None
            for ka in range(len(A)-1, 0, -1):
                for kb in range(0, len(B)-1):
                    r = _isect(A[ka-1][1], A[ka][1], B[kb][1], B[kb+1][1])
                    if r and 0 <= r[0] <= 1 and 0 <= r[1] <= 1:
                        ta = A[ka-1][0] + (A[ka][0]-A[ka-1][0])*r[0]
                        tb = B[kb][0] + (B[kb+1][0]-B[kb][0])*r[1]
                        score = (1-ta) + tb
                        if best is None or score < best[0]:
                            best = (score, ta, tb)
                if best and best[0] < 0.02:
                    break
            if best and best[1] > 0.05 and best[2] < 0.95:
                _, ta, tb = best
                t_end[prev_of[v]] = ta
                t_start[v] = tb
                new[v] = off_point(s_out, tb, d)
                continue
        # convex corner (or no intersection found): miter = intersection of offset tangent lines
        m = _line_line(a_end, ti, b_start, to)
        if m is None or math.hypot(m[0]-old[v][0], m[1]-old[v][1]) > 4*d:
            m = ((a_end[0]+b_start[0])/2, (a_end[1]+b_start[1])/2)
        new[v] = m

    # fit handles of every curve segment to the true offset of its (trimmed) range
    for i in on:
        seg, j = segs[i]
        if seg[0] != "c":
            continue
        ts, te = t_start[i], t_end[i]
        Q0, Q3 = new[i], new[j]
        u1 = seg_tangent(seg, ts)
        u2 = seg_tangent(seg, te)
        u2 = (-u2[0], -u2[1])
        A11 = A12 = A22 = r1 = r2 = 0.0
        for s in range(1, samples):
            w = s / samples
            tgt = off_point(seg, ts + (te-ts)*w, d)
            m = 1 - w
            b0, b1, b2, b3 = m*m*m, 3*m*m*w, 3*m*w*w, w*w*w
            bx = (b0+b1)*Q0[0] + (b2+b3)*Q3[0]
            by = (b0+b1)*Q0[1] + (b2+b3)*Q3[1]
            c1 = (b1*u1[0], b1*u1[1])
            c2 = (b2*u2[0], b2*u2[1])
            rx, ry = tgt[0]-bx, tgt[1]-by
            A11 += c1[0]*c1[0] + c1[1]*c1[1]
            A12 += c1[0]*c2[0] + c1[1]*c2[1]
            A22 += c2[0]*c2[0] + c2[1]*c2[1]
            r1 += c1[0]*rx + c1[1]*ry
            r2 += c2[0]*rx + c2[1]*ry
        det = A11*A22 - A12*A12
        h1, h2 = (i+1) % n, (i+2) % n
        a = b = None
        if abs(det) > 1e-9:
            a = (r1*A22 - r2*A12) / det
            b = (A11*r2 - A12*r1) / det
        chord = math.hypot(Q3[0]-Q0[0], Q3[1]-Q0[1])
        if a is None or a < 0 or b < 0 or a > 2*chord or b > 2*chord:
            # fall back: scale original handle lengths by chord ratio
            P = seg[1]
            oc = math.hypot(P[3][0]-P[0][0], P[3][1]-P[0][1]) or 1.0
            a = math.hypot(P[1][0]-P[0][0], P[1][1]-P[0][1]) * chord / oc
            b = math.hypot(P[2][0]-P[3][0], P[2][1]-P[3][1]) * chord / oc
        new[h1] = (Q0[0] + a*u1[0], Q0[1] + a*u1[1])
        new[h2] = (Q3[0] + b*u2[0], Q3[1] + b*u2[1])
    return new

def signed_area(coords, types):
    pts = [c for c, t in zip(coords, types)]
    return 0.5 * sum(pts[k][0]*pts[(k+1) % len(pts)][1] - pts[(k+1) % len(pts)][0]*pts[k][1] for k in range(len(pts)))

def _polygon(coords, types, steps=16):
    n = len(coords); on = [i for i in range(n) if types[i] != "offcurve"]; P = []
    for k, i in enumerate(on):
        j = on[(k+1) % len(on)]
        if types[(i+1) % n] == "offcurve":
            seg = [coords[i], coords[(i+1) % n], coords[(i+2) % n], coords[j]]
            P += [bez(seg, s/steps) for s in range(steps)]
        else:
            P.append(coords[i])
    return P

def _inside(pt, poly):
    x, y = pt; c = False; m = len(poly)
    for k in range(m):
        x1, y1 = poly[k]; x2, y2 = poly[(k+1) % m]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c

def offset_layer(paths, d):
    """paths: list of (coords, types). Filled shapes grow, counters shrink, whatever their drawing direction."""
    polys = [_polygon(c, t) for c, t in paths]
    areas = [signed_area(p, ["line"]*len(p)) for p in polys]
    out = []
    for k, (c, t) in enumerate(paths):
        # depth = how many other contours fully contain this one
        depth = sum(1 for m in range(len(paths)) if m != k and all(_inside(p, polys[m]) for p in polys[k][::4]))
        is_hole = depth % 2 == 1
        ccw = areas[k] > 0
        # right-hand normal is outward-from-black for: filled+CCW, hole+CW
        sign = 1 if (ccw != is_hole) else -1
        out.append(offset_contour(c, t, d * sign))
    return out


def _self_intersects(poly):
    m = len(poly)
    segs = [(poly[k], poly[(k + 1) % m]) for k in range(m)]
    for a in range(m):
        for b in range(a + 2, m):
            if a == 0 and b == m - 1:
                continue
            r = _isect(segs[a][0], segs[a][1], segs[b][0], segs[b][1])
            if r and 0 < r[0] < 1 and 0 < r[1] < 1:
                return True
    return False


def set_tag(glyph, tag, on):
    tags = list(glyph.tags or [])
    if on and tag not in tags:
        glyph.tags = tags + [tag]
    elif not on and tag in tags:
        glyph.tags = [t for t in tags if t != tag]


def contour_problem(src_layer, dst_layer):
    sp = [p for p in src_layer.paths if p.closed]
    dp = [p for p in dst_layer.paths if p.closed]
    for a, b in zip(sp, dp):
        ca = [(n.position.x, n.position.y) for n in a.nodes]
        cb = [(n.position.x, n.position.y) for n in b.nodes]
        ty = [n.type for n in b.nodes]
        if (signed_area(ca, ty) > 0) != (signed_area(cb, ty) > 0) or _self_intersects(_polygon(cb, ty, 8)):
            return True
    return False



def _split(seg, t0, t1):
    """Part of a segment between t0 and t1, exactly the same shape."""
    kind, P = seg
    if t0 <= 0.0 and t1 >= 1.0:
        return (kind, list(P))
    if kind == "l":
        return ("l", [seg_point(seg, t0), seg_point(seg, t1)])
    h = (t1 - t0) / 3.0
    a, b, da, db = bez(P, t0), bez(P, t1), der(P, t0), der(P, t1)
    return ("c", [a, (a[0] + da[0]*h, a[1] + da[1]*h), (b[0] - db[0]*h, b[1] - db[1]*h), b])

def _merge(parts):
    """One curve replacing several consecutive parts: same ends and end tangents, handles
    fitted to the shape. Returns (curve, largest distance from the original)."""
    pts = [seg_point(s, k / 24.0) for s in parts for k in range(24)] + [seg_point(parts[-1], 1.0)]
    acc = [0.0]
    for p, q in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.hypot(q[0]-p[0], q[1]-p[1]))
    if acc[-1] < 1e-6:
        return ("c", [pts[0], pts[0], pts[-1], pts[-1]]), 0.0
    u = [a / acc[-1] for a in acc]
    Q0, Q3 = pts[0], pts[-1]
    t1 = seg_tangent(parts[0], 0.0)
    t2 = seg_tangent(parts[-1], 1.0)
    t2 = (-t2[0], -t2[1])
    chord = math.hypot(Q3[0]-Q0[0], Q3[1]-Q0[1])
    a = b = acc[-1] / 3.0
    for _ in range(12):
        A11 = A12 = A22 = r1 = r2 = 0.0
        for w, p in zip(u, pts):
            m = 1 - w
            b0, b1, b2, b3 = m*m*m, 3*m*m*w, 3*m*w*w, w*w*w
            rx = p[0] - (b0+b1)*Q0[0] - (b2+b3)*Q3[0]
            ry = p[1] - (b0+b1)*Q0[1] - (b2+b3)*Q3[1]
            A11 += b1*b1; A22 += b2*b2
            A12 += b1*b2*(t1[0]*t2[0] + t1[1]*t2[1])
            r1 += b1*(t1[0]*rx + t1[1]*ry)
            r2 += b2*(t2[0]*rx + t2[1]*ry)
        det = A11*A22 - A12*A12
        if abs(det) > 1e-9:
            na, nb = (r1*A22 - r2*A12) / det, (A11*r2 - A12*r1) / det
            if na > 0 and nb > 0 and max(na, nb) < 3*max(chord, acc[-1]):
                a, b = na, nb
        C = [Q0, (Q0[0]+t1[0]*a, Q0[1]+t1[1]*a), (Q3[0]+t2[0]*b, Q3[1]+t2[1]*b), Q3]
        fine = [bez(C, k / 96.0) for k in range(97)]
        near = [min(range(97), key=lambda k: (fine[k][0]-p[0])**2 + (fine[k][1]-p[1])**2) for p in pts]
        u = [k / 96.0 for k in near]
        u[0], u[-1] = 0.0, 1.0
    return ("c", C), max(math.hypot(fine[k][0]-p[0], fine[k][1]-p[1]) for k, p in zip(near, pts))

def _segments(pos, types):
    n = len(pos)
    on = [i for i in range(n) if types[i] != "offcurve"]
    segs = []
    for k, i in enumerate(on):
        j = on[(k+1) % len(on)]
        if types[(i+1) % n] == "offcurve":
            segs.append(("c", [pos[i], pos[(i+1) % n], pos[(i+2) % n], pos[j]]))
        else:
            segs.append(("l", [pos[i], pos[j]]))
    return on, segs

def _is_straight(P, tol=0.5):
    """True for a curve that only looks like a line: both handles lie on the segment."""
    dx, dy = P[3][0]-P[0][0], P[3][1]-P[0][1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return False
    for x, y in P[1:3]:
        along = ((x-P[0][0])*dx + (y-P[0][1])*dy) / L
        if abs((x-P[0][0])*dy - (y-P[0][1])*dx) / L > tol or not -tol <= along <= L + tol:
            return False
    return True

def restructure(o_pos, o_types, b_pos, b_types, b_smooth, steps=12):
    """Give the contour B the node structure of O WITHOUT changing B's shape. O is only used
    to decide which node corresponds to which, never for coordinates:
    - a node missing in B is added by splitting B's own curve (shape identical);
    - a line that must be a curve gets handles on the line (shape identical);
    - a gap of O that is closed in B (bars grown into each other) keeps its nodes, stacked on
      the corner of B where it closed;
    - a curve of B that is actually straight counts as a line;
    - an extra node in B is removed by merging its two segments (deviation is reported).
    Returns (positions, smooth flags, info) or None."""
    if (signed_area(_polygon(o_pos, o_types), ["line"] * len(_polygon(o_pos, o_types))) > 0) != \
       (signed_area(_polygon(b_pos, b_types), ["line"] * len(_polygon(b_pos, b_types))) > 0):
        types = b_types[::-1]              # drawn the other way round
        b_pos, b_smooth = b_pos[::-1], b_smooth[::-1]
        # a node's type describes the segment that ENDS on it, so rebuild it after reversing
        m = len(types)
        b_types = ["offcurve" if types[i] == "offcurve" else
                   ("curve" if types[i-1] == "offcurve" else "line") for i in range(m)]
    o_on, o_segs = _segments(o_pos, o_types)
    b_on, b_segs = _segments(b_pos, b_types)
    b_segs = [("l", [P[0], P[3]]) if kind == "c" and _is_straight(P) else (kind, P) for kind, P in b_segs]
    n, m = len(o_on), len(b_on)
    if n < 2 or m < 2:
        return None

    # compare inside each contour's own bounding box: size and position edits do not matter
    def frame(poly):
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        return min(xs), min(ys), max(max(xs)-min(xs), 1e-6), max(max(ys)-min(ys), 1e-6)
    fo, fb = frame(_polygon(o_pos, o_types)), frame(_polygon(b_pos, b_types))
    scale = math.sqrt(fb[2]*fb[2] + fb[3]*fb[3]) / 1.4142

    def norm(p, f):
        return (p[0]-f[0]) / f[2], (p[1]-f[1]) / f[3]
    O = [(norm(o_pos[i], fo), seg_tangent(o_segs[k-1], 1.0), seg_tangent(o_segs[k], 0.0))
         for k, i in enumerate(o_on)]
    # candidate places on B: its nodes (t = 0 of each segment) and points along its segments
    S = [(k, t / float(steps)) for k in range(m) for t in range(steps) if t == 0 or 2 <= t <= steps - 2]
    where = []
    for k, t in S:
        tb = seg_tangent(b_segs[k], t)
        where.append((norm(seg_point(b_segs[k], t), fb), seg_tangent(b_segs[k-1], 1.0) if t == 0 else tb, tb))
    N = len(S)
    is_node = [t == 0 for k, t in S]

    def bend(a, b):
        return 1.0 - max(-1.0, min(1.0, a[0]*b[0] + a[1]*b[1]))

    def place_cost(i, s):
        p, q = O[i][0], where[s][0]
        return math.hypot(p[0]-q[0], p[1]-q[1]) + (0.0 if is_node[s] else 0.02)
    PC = [[place_cost(i, s) for s in range(N)] for i in range(n)]
    IN = [[0.35 * bend(O[i][1], where[s][1]) for s in range(N)] for i in range(n)]
    OUT = [[0.35 * bend(O[i][2], where[s][2]) for s in range(N)] for i in range(n)]
    # O segment i reduced to a point: only on a corner of B, cheap for lines and tiny curves
    corner = [is_node[s] and not b_smooth[b_on[S[s][0]]] for s in range(N)]
    CLOSE = []
    for i in range(n):
        a, b = O[i][0], O[(i+1) % n][0]
        CLOSE.append(0.15 + (0.0 if o_segs[i][0] == "l" else 3.0 * math.hypot(a[0]-b[0], a[1]-b[1])))
    DROP, INF = 3.0, 1e18
    drops = [0]
    for s in range(2 * N):
        drops.append(drops[-1] + (1 if is_node[s % N] else 0))

    def kind_cost(i, s, e):
        """O segment i laid on B from place s to place e (s < e, unrolled)."""
        want = o_segs[i][0]
        ks = [q for q in range(s, e) if q == s or is_node[q % N]]
        got = "l" if len(ks) == 1 and b_segs[S[s % N][0]][0] == "l" else "c"
        return 0.0 if want == got else (6.0 if want == "l" else 0.3)

    best = None
    # one of the first nodes of B surely survives, so it is enough to start from those
    starts = [s for s in range(N) if is_node[s]][:max(0, m - n) + 2]
    max_drop = max(0, m - n) + 1
    KC = {}
    for s0 in starts:
        for i0 in range(n):                # O node i0 sits on B node s0, then walk once around
            cost, back = {s0: PC[i0][s0]}, []
            for step in range(1, n + 1):
                i = (i0 + step) % n
                new, link = {}, {}
                ends = [s0 + N] if step == n else range(s0, s0 + N + 1)
                for e in ends:
                    b = (INF, None)
                    j = (i - 1) % n
                    for s, c in cost.items():
                        if s > e:
                            continue
                        if s == e:
                            if corner[s % N] and c + CLOSE[j] < b[0]:
                                b = (c + CLOSE[j], s)
                            continue
                        skipped_nodes = drops[e] - drops[s + 1]
                        if skipped_nodes > max_drop or c + DROP * skipped_nodes >= b[0]:
                            continue
                        key = ((i - 1) % n, s, e)
                        if key not in KC:
                            KC[key] = kind_cost(*key)
                        v = c + DROP * skipped_nodes + KC[key] + OUT[j][s % N] + IN[i][e % N]
                        if v < b[0]:
                            b = (v, s)
                    if b[1] is not None:
                        new[e] = b[0] + (0.0 if step == n else PC[i][e % N])
                        link[e] = b[1]
                cost = new
                back.append(link)
                if not cost or (best and min(cost.values()) >= best[0]):
                    break
            else:
                e = s0 + N
                if e in cost and (best is None or cost[e] < best[0]):
                    chain = [e]
                    for link in reversed(back):
                        chain.append(link[chain[-1]])
                    best = (cost[e], i0, chain[::-1])
    if best is None:
        return None
    _, i0, chain = best

    pos, smooth = [None] * len(o_pos), [False] * len(o_pos)
    info = {"kept": 0, "added": 0, "merged": 0, "deviation": 0.0, "unresolved": 0, "closed": 0}
    for step in range(n):
        i = (i0 + step) % n
        s, e = chain[step], chain[step + 1]
        k, t = S[s % N]
        idx = o_on[i]
        if s == e:                         # closed gap: this segment becomes a point
            pos[idx] = seg_point(b_segs[k], t)
            if o_segs[i][0] == "c":
                pos[(idx + 1) % len(pos)] = pos[(idx + 2) % len(pos)] = pos[idx]
            info["closed"] += 1
            continue
        smooth[idx] = b_smooth[b_on[k]] if t == 0 else True
        info["kept" if t == 0 else "added"] += 1
        parts, q = [], s
        while q < e:
            k, t0 = S[q % N]
            nxt = q + 1
            while nxt < e and not is_node[nxt % N]:
                nxt += 1
            t1 = 1.0 if is_node[nxt % N] else S[nxt % N][1]
            parts.append(_split(b_segs[k], t0, t1))
            q = nxt
        info["merged"] += len(parts) - 1
        if len(parts) == 1:
            piece = parts[0]
        else:
            piece, dev = _merge(parts)
            info["deviation"] = max(info["deviation"], dev)
        P = piece[1]
        pos[idx] = P[0]
        if o_segs[i][0] == "c":
            if piece[0] == "l":
                a, b = P
                P = [a, (a[0]+(b[0]-a[0])/3.0, a[1]+(b[1]-a[1])/3.0), (b[0]-(b[0]-a[0])/3.0, b[1]-(b[1]-a[1])/3.0), b]
            pos[(idx + 1) % len(pos)], pos[(idx + 2) % len(pos)] = P[1], P[2]
        elif piece[0] == "c":
            info["unresolved"] += 1        # SOURCE has a straight line where B is curved
    return pos, smooth, info

def glyph_offset(glyph, d, small_factor):
    name = glyph.name
    small = (glyph.category == "Mark" or "superior" in name or "inferior" in name
             or name.endswith(".numr") or name.endswith(".dnom"))
    return d * small_factor if small else d


def start_mismatch(src_path, dst_path):
    """True when both contours have the same node sequence but start from a different node:
    Glyphs calls them compatible, yet the interpolation would twist."""
    def normalized(path):
        pts = [(nd.position.x, nd.position.y) for nd in path.nodes]
        poly = _polygon(pts, [nd.type for nd in path.nodes])
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        w, h = max(max(xs)-min(xs), 1e-6), max(max(ys)-min(ys), 1e-6)
        return [((x-min(xs)) / w, (y-min(ys)) / h) for x, y in pts]
    a, b = normalized(src_path), normalized(dst_path)
    off = [nd.type == "offcurve" for nd in dst_path.nodes]
    n = len(a)
    if n != len(b) or n < 2:
        return False

    def cost(r):
        return sum(math.hypot(a[i][0]-b[(i+r) % n][0], a[i][1]-b[(i+r) % n][1]) for i in range(n)) / n
    here = cost(0)
    others = [cost(r) for r in range(1, n) if all(off[i] == off[(i+r) % n] for i in range(n))]
    return bool(others) and here > 0.2 and min(others) < 0.4 * here


def layers_mismatch(src, dst):
    if src.compareString() != dst.compareString():
        return True
    return any(start_mismatch(a, b) for a, b in zip(src.paths, dst.paths))


def show_log(needed=True):
    """Opens the Macro Panel, only when there is something to read or do."""
    if needed:
        try:
            Glyphs.showMacroWindow()
        except Exception:
            pass


def fitted_anchors(src, dst, wanted=None):
    """Copies of the anchors of src (all, or the wanted names), at the same relative place across
    the outline of dst; heights stay as they are."""
    a, b = src.bounds, dst.bounds
    ratio = b.size.width / a.size.width if a.size.width else 1.0
    out = []
    for anchor in src.anchors:
        if wanted is None or anchor.name in wanted:
            new = anchor.copy()
            new.position = NSPoint(b.origin.x + (anchor.position.x - a.origin.x) * ratio, anchor.position.y)
            out.append(new)
    return out


def differences(src, dst):
    """Plain words for why Glyphs finds the two layers incompatible."""
    out = []
    a, b = list(src.paths), list(dst.paths)
    if len(a) != len(b):
        out.append("%d contours, %s has %d" % (len(b), SOURCE_MASTER, len(a)))
    else:
        for k, (x, y) in enumerate(zip(a, b)):
            m, n = [nd.type for nd in x.nodes], [nd.type for nd in y.nodes]
            if len(m) != len(n):
                out.append("contour %d: %d points, %s has %d" % (k + 1, len(n), SOURCE_MASTER, len(m)))
            elif m != n:
                out.append("contour %d: lines and curves do not match" % (k + 1))
            elif start_mismatch(x, y):
                out.append("contour %d: different start node" % (k + 1))
    c, d = [x.componentName for x in src.components], [x.componentName for x in dst.components]
    if c != d:
        out.append("components %s, %s has %s" % (" ".join(d) or "none", SOURCE_MASTER, " ".join(c) or "none"))
    c, d = {x.name for x in src.anchors}, {x.name for x in dst.anchors}
    if c - d:
        out.append("missing anchors: " + " ".join(sorted(c - d)))
    if d - c:
        out.append("anchors not in %s: %s" % (SOURCE_MASTER, " ".join(sorted(d - c))))
    return "; ".join(out) or "order of shapes, or something this script does not compare"


def print_reasons(reasons):
    for name in sorted(reasons):
        print("  %s: %s" % (name, reasons[name]))


def masters(font):
    """(source, master to work on): the active master or, when that is the source, the only other one."""
    global SOURCE_MASTER
    source = next((m for m in font.masters if m.name == SOURCE_MASTER), font.masters[0])
    SOURCE_MASTER = source.name          # for the messages
    target = font.selectedFontMaster
    if target.id == source.id:
        others = [m for m in font.masters if m.id != source.id]
        target = others[0] if len(others) == 1 else None
    return source, target


def run(title, action):
    """Calls action(glyph, source layer, target layer) on every selected glyph with outlines."""
    print(title)
    font = Glyphs.font
    source, target = masters(font)
    if target is None:
        print("Activate the master to work on (not %s)." % SOURCE_MASTER)
        show_log()
        return 0
    print("Working on %s." % target.name)
    done = 0
    font.disableUpdateInterface()
    try:
        for glyph in {l.parent for l in font.selectedLayers}:
            src, dst = glyph.layers[source.id], glyph.layers[target.id]
            if src.paths:
                action(glyph, src, dst)
                done += 1
    finally:
        font.enableUpdateInterface()
    return done


def names(items):
    return " ".join(sorted(items)) or "none"


def offset(d, small_factor, reset, match_sidebearings, skip_done):
    skipped, checks, fails, reasons = [], [], [], {}

    def action(glyph, src, dst):
        if skip_done and dst.userData[MARK] is not None:
            skipped.append(glyph.name)
            return
        if reset:
            dst.shapes = [s.copy() for s in src.shapes]
            dst.width = src.width
        paths = [p for p in dst.paths if p.closed]
        data = [([(nd.position.x, nd.position.y) for nd in p.nodes], [nd.type for nd in p.nodes]) for p in paths]
        amount = glyph_offset(glyph, d, small_factor)
        flagged = False
        for p, (old, types), new in zip(paths, data, offset_layer(data, amount)):
            for nd, (x, y) in zip(p.nodes, new):
                nd.position = NSPoint(x, y)
            if (signed_area(old, types) > 0) != (signed_area(new, types) > 0) or _self_intersects(_polygon(new, types, 8)):
                flagged = True
        if match_sidebearings:
            dst.LSB = src.LSB
            dst.RSB = src.RSB
        if reset:
            dst.anchors = fitted_anchors(src, dst)
        bad = src.compareString() != dst.compareString()
        set_tag(glyph, INCOMPATIBLE_TAG, bad)
        set_tag(glyph, CHECK_TAG, (not bad) and flagged)
        if bad:
            fails.append(glyph.name)
            reasons[glyph.name] = differences(src, dst)
        else:
            dst.userData[MARK] = amount
            if flagged:
                checks.append(glyph.name)

    done = run("Make Black", action)
    print("Offset %d glyphs. Skipped, already offset (%d): %s" % (done - len(skipped), len(skipped), names(skipped)))
    print("INCOMPATIBLE (%d): %s" % (len(fails), names(fails)))
    print_reasons(reasons)
    print("CHECK by eye, contour inverted or self-intersecting (%d): %s" % (len(checks), names(checks)))
    show_log(fails or checks)


def repair():
    checks, fails, notes, reasons = [], [], [], {}

    def action(glyph, src, dst):
        D_ = dst.userData[MARK] or glyph_offset(glyph, 30, 0.6)
        s_shapes = list(src.shapes)
        s_paths = [sh for sh in s_shapes if not isinstance(sh, GSComponent)]
        sdata = [([(n.position.x, n.position.y) for n in p.nodes], [n.type for n in p.nodes]) for p in s_paths]
        off = offset_layer(sdata, D_)
        # horizontal shift of the current glyph vs a plain offset of the source (sidebearing match, edits)
        dx = dst.LSB - (src.LSB - D_)
        d_shapes = list(dst.shapes)
        d_paths = [sh for sh in d_shapes if not isinstance(sh, GSComponent)]
        d_comps = [sh for sh in d_shapes if isinstance(sh, GSComponent)]

        def sig(p):
            return "".join(n.type[0] for n in p.nodes)

        def center(pts):
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)

        def size(pts):
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            return (max(xs) - min(xs), max(ys) - min(ys))

        o_pts = [[(x + dx, y) for x, y in o] for o in off]
        d_pts = [[(n.position.x, n.position.y) for n in p.nodes] for p in d_paths]
        o_centers = [center(q) for q in o_pts]
        d_centers = [center(q) for q in d_pts]
        o_sizes = [size(q) for q in o_pts]
        d_sizes = [size(q) for q in d_pts]
        o_polys = [_polygon(q, t, 6) for q, (_, t) in zip(o_pts, sdata)]
        d_polys = [_polygon(q, [n.type for n in p.nodes], 6) for q, p in zip(d_pts, d_paths)]
        # filled vs counter, taken from the source (drawing direction of the copy may differ)
        o_hole = [signed_area(c, t) < 0 for c, t in sdata]
        d_hole = [signed_area(q, [n.type for n in p.nodes]) < 0 for q, p in zip(d_pts, d_paths)]

        def cost(i, j):
            c = math.hypot(o_centers[i][0] - d_centers[j][0], o_centers[i][1] - d_centers[j][1])
            c += abs(o_sizes[i][0] - d_sizes[j][0]) + abs(o_sizes[i][1] - d_sizes[j][1])
            if o_hole[i] != d_hole[j]:
                c += 10000  # never swap an outline with a counter
            # outline distance: tells apart shapes with the same box, e.g. the two bars of multiply
            c += sum(min(math.hypot(x-u, y-v) for u, v in d_polys[j]) for x, y in o_polys[i]) / len(o_polys[i])
            return c
        match, used = {}, set()
        # 1) same structure first, nearest position wins (fixes paths pasted in another order)
        cand = sorted((cost(i, j), i, j)
                      for i in range(len(s_paths)) for j in range(len(d_paths))
                      if sig(s_paths[i]) == sig(d_paths[j]))
        for c, i, j in cand:
            if i not in match and j not in used:
                match[i] = j; used.add(j)
        # 2) remaining contours: nearest position (structure fixed below by restructure)
        cand = sorted((cost(i, j), i, j)
                      for i in range(len(s_paths)) for j in range(len(d_paths))
                      if i not in match and j not in used)
        for c, i, j in cand:
            if i not in match and j not in used:
                match[i] = j; used.add(j)
        extra = [j for j in range(len(d_paths)) if j not in used]
        ordered, pool, pi = [], list(d_comps), 0
        fixed = 0
        for sh in s_shapes:
            if isinstance(sh, GSComponent):
                c = next((x for x in pool if x.componentName == sh.componentName), None)
                if c is None:
                    c = sh.copy()
                    notes.append("%s: component %s missing, copied from %s" % (glyph.name, sh.componentName, SOURCE_MASTER))
                else:
                    pool.remove(c)
                ordered.append(c)
                continue
            k = pi; pi += 1
            o_pos = [(x + dx, y) for x, y in off[k]]
            o_types = sdata[k][1]
            if k not in match:
                newp = sh.copy()
                for nd, (x, y) in zip(newp.nodes, o_pos):
                    nd.position = NSPoint(x, y)
                ordered.append(newp)
                fixed += 1
                notes.append("%s contour %d: missing, re-created from %s" % (glyph.name, k + 1, SOURCE_MASTER))
                continue
            b = d_paths[match[k]]
            if sig(b) != sig(sh) or start_mismatch(sh, b):
                res = restructure(sdata[k][0], o_types,
                                  [(n.position.x, n.position.y) for n in b.nodes], [n.type for n in b.nodes],
                                  [bool(n.smooth) for n in b.nodes])
                if res is None or res[2]["unresolved"]:
                    notes.append("%s contour %d: left untouched, %s has a straight line where yours is curved"
                                 % (glyph.name, k + 1, SOURCE_MASTER) if res else
                                 "%s contour %d: left untouched, too few nodes" % (glyph.name, k + 1))
                elif res[2]["deviation"] > MAX_DEVIATION:
                    notes.append("%s contour %d: left untouched, %d nodes too many and removing them would move the outline by %.0f units"
                                 % (glyph.name, k + 1, res[2]["merged"], res[2]["deviation"]))
                else:
                    new_pos, new_smooth, info = res
                    b = sh.copy()
                    for nd, (x, y) in zip(b.nodes, new_pos):
                        nd.position = NSPoint(x, y)
                    for nd, sm in zip(b.nodes, new_smooth):
                        if nd.type != "offcurve":
                            nd.smooth = sm
                    fixed += 1
                    notes.append("%s contour %d: kept %d nodes, added %d, merged %d (max deviation %.1f)%s"
                                 % (glyph.name, k + 1, info["kept"], info["added"], info["merged"], info["deviation"],
                                    ", %d nodes stacked where a gap closed" % info["closed"] if info["closed"] else ""))
            ordered.append(b)
        for j in extra:
            ordered.append(d_paths[j])
            notes.append("%s: extra contour not in %s kept, delete it by hand" % (glyph.name, SOURCE_MASTER))
        for c in pool:
            ordered.append(c)
            notes.append("%s: extra component %s kept, delete it by hand" % (glyph.name, c.componentName))
        if [id(x) for x in ordered] != [id(x) for x in d_shapes] or fixed:
            dst.shapes = [x.copy() for x in ordered]
            if not fixed:
                notes.append("%s: shape order matched to %s" % (glyph.name, SOURCE_MASTER))
            checks.append("%s (%d contour%s rebuilt)" % (glyph.name, fixed, "" if fixed == 1 else "s"))
        missing = {a.name for a in src.anchors} - {a.name for a in dst.anchors}
        if missing:
            dst.anchors = list(dst.anchors) + fitted_anchors(src, dst, missing)
            notes.append("%s: added missing anchors %s, check their position" % (glyph.name, " ".join(sorted(missing))))
            if not any(c.split(" ")[0] == glyph.name for c in checks):
                checks.append("%s (anchors)" % glyph.name)
        bad = layers_mismatch(src, dst)
        set_tag(glyph, INCOMPATIBLE_TAG, bad)
        set_tag(glyph, CHECK_TAG, (not bad) and contour_problem(src, dst))
        if bad:
            fails.append(glyph.name)
            reasons[glyph.name] = differences(src, dst)

    done = run("Match Nodes to Regular", action)
    print("Checked %d glyphs. Matched: %s" % (done, names(checks)))
    for line in notes:
        print("  " + line)
    print("STILL INCOMPATIBLE (%d): %s" % (len(fails), names(fails)))
    print_reasons(reasons)
    show_log(fails or any(w in line for line in notes for w in ("check their", "by hand", "re-created", "missing", "untouched")))


def is_mark(glyph):
    return glyph.category == "Mark" and glyph.subCategory != "Spacing"


def is_loose(layer):
    """True when the layer positions its components by hand."""
    return bool(layer.components) and (bool(layer.paths) or any(not c.automaticAlignment for c in layer.components))


def levels(layers):
    """Glyph name -> how deeply its components are nested (0 = drawn)."""
    depth = {}

    def level(name):
        if name not in depth:
            depth[name] = 0
            if name in layers:
                depth[name] = max([1 + level(c.componentName) for c in layers[name].components] or [0])
        return depth[name]

    for name in layers:
        level(name)
    return depth


def placed_by_glyphs(layer, layers, widths):
    """For each component of a layer with automatic alignment: True when Glyphs decides its place, by an
    anchor or right after the previous letter. The others only look automatic: nothing moves them."""
    out, targets, advance = [], {a.name for a in layer.anchors}, 0.0
    for c in layer.components:
        base = layers.get(c.componentName)
        anchors = {a.name for a in base.anchors} if base else set()
        hooked = any(n.startswith("_") and n[1:] in targets for n in anchors)
        out.append(hooked or abs(c.position.x - advance) < 1)
        targets |= {n for n in anchors if not n.startswith("_")}
        if not hooked:
            advance += widths.get(c.componentName, 0.0)
    return out


def advance_letters(layer, layers):
    """Names of the components that make the width of a composite aligned by Glyphs: all but the marks."""
    names, targets = [], set()
    for c in layer.components:
        base = layers.get(c.componentName)
        if base is None:
            return []
        anchors = {a.name for a in base.anchors}
        if not is_mark(base.parent) and not any(n.startswith("_") and n[1:] in targets for n in anchors):
            names.append(c.componentName)
        targets |= {n for n in anchors if not n.startswith("_")}
    return names


def set_sidebearings(font, target, wanted):
    """Gives each glyph of wanted {name: (LSB, RSB)} its sidebearings in the target master, without changing
    how anything looks: in every glyph of the font that uses a changed glyph, components placed by hand are
    shifted back and anchors follow the outline.
    The shifts are calculated, not measured: right after a change Glyphs still reports the old bounds of the
    composites. Returns (changed [(name, old, new)], glyphs with components put back)."""
    layers = {g.name: g.layers[target.id] for g in font.glyphs}
    depth = levels(layers)
    order = sorted(layers, key=depth.get)            # simplest first
    old = {n: (layers[n].LSB, layers[n].RSB, layers[n].width) for n in wanted}
    widths = {n: l.width for n, l in layers.items()}
    advances = {n: letters for n, letters in ((n, advance_letters(l, layers)) for n, l in layers.items() if l.components
                and not is_loose(l)) if letters and abs(sum(widths[x] for x in letters) - widths[n]) < 1}
    moved, changed, fixed = {}, [], []               # moved: name -> how far its outline went to the right
    right_change = {}                                # name -> change of its RSB

    def shift(items, dx, dy=0.0):
        if abs(dx) > 0.01 or abs(dy) > 0.01:
            for item in items:
                item.position = NSPoint(item.position.x + dx, item.position.y + dy)

    for name in order:
        layer = layers[name]
        parts = [(c, c.transform[0] * moved.get(c.componentName, 0.0), c.transform[1] * moved.get(c.componentName, 0.0))
                 for c in layer.components]
        follow = 0.0
        if any(abs(dx) > 0.01 or abs(dy) > 0.01 or c.componentName in right_change for c, dx, dy in parts):
            loose = is_loose(layer)
            auto = placed_by_glyphs(layer, layers, widths)
            # where Glyphs places the first component, everything goes along with it
            if not layer.paths and layer.components[0].automaticAlignment and (loose or auto[0]):
                first = parts[0][0]
                follow = parts[0][1]
                if first.transform[0] < -0.999:      # turned or mirrored: its right side is the left one here
                    follow = right_change.get(first.componentName, 0.0)
            if loose:
                for c, dx, dy in parts:
                    shift([c], follow - dx, -dy)
                fixed.append(name)
            else:
                for (c, dx, dy), by_glyphs in zip(parts, auto):
                    if not by_glyphs:
                        shift([c], follow - dx, -dy)
            shift(layer.anchors, follow)
        if name in wanted:
            left, right, width = old[name]
            new = wanted[name]
            if abs(left - new[0]) > 0.05 or abs(right - new[1]) > 0.05:
                rest = new[0] - left - follow
                for path in layer.paths:
                    shift(path.nodes, rest)
                shift(layer.components, rest)
                shift(layer.anchors, rest)
                follow += rest
                right_change[name] = new[1] - right
                changed.append((name, (left, right), new))
            if changed and changed[-1][0] == name or follow:
                layer.width = width + new[0] - left + new[1] - right
        if follow:
            moved[name] = follow
    for name in order:                               # composites aligned by Glyphs: recalculate them now
        layer = layers[name]
        if layer.components:
            layer.syncMetrics()
            layer.updateMetrics()
            if name in advances:                     # Glyphs keeps the old width when only the RSB changed
                width = sum(layers[n].width for n in advances[name])
                if abs(layer.width - width) > 0.01:
                    layer.width = width
    return changed, fixed


def spacing(skip_marks):
    """LSB/RSB of the selected glyphs = those of SOURCE_MASTER."""
    print("Copy Sidebearings")
    font = Glyphs.font
    source, target = masters(font)
    if target is None:
        print("Activate the master to work on (not %s)." % SOURCE_MASTER)
        show_log()
        return
    print("Working on %s." % target.name)
    wanted, marks = {}, []
    selection = {l.parent for l in font.selectedLayers}
    skip_marks = skip_marks and not all(is_mark(g) for g in selection)   # only marks selected: do them
    for glyph in selection:
        layer, src = glyph.layers[target.id], glyph.layers[source.id]
        if skip_marks and is_mark(glyph):
            marks.append(glyph.name)
        elif layer.paths or is_loose(layer):
            wanted[glyph.name] = (src.LSB, src.RSB)
    changed, fixed = set_sidebearings(font, target, wanted)
    print("Sidebearings copied from %s, %d glyphs changed (LSB RSB): %s" % (SOURCE_MASTER, len(changed), names(
        ["%s (%+.0f %+.0f)" % (n, b[0] - a[0], b[1] - a[1]) for n, a, b in changed])))
    print("Components put back in place in %d glyphs: %s" % (len(fixed), names(fixed)))
    if marks:
        print("Combining marks left alone (%d). To do them too, select only marks." % len(marks))

def reset():
    def action(glyph, src, dst):
        dst.shapes = [s.copy() for s in src.shapes]
        dst.anchors = [a.copy() for a in src.anchors]
        dst.width = src.width
        if dst.userData[MARK] is not None:
            del dst.userData[MARK]
        set_tag(glyph, CHECK_TAG, False)
        set_tag(glyph, INCOMPATIBLE_TAG, False)

    print("Reset %d glyphs from %s." % (run("Reset to %s" % SOURCE_MASTER, action), SOURCE_MASTER))
