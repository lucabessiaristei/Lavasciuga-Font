# -*- coding: utf-8 -*-
"""
Code of Scale Keeping Stroke: scaling that keeps the stroke thickness.
Every outline point is taken back to the center of its stroke, the center line is scaled, and
the point is put back at half a stroke from it. Curves, diagonals and round caps keep their
thickness; nodes are never added or removed.
"""
import math
from master_tools import (show_log, _isect, _line_line, _polygon, _self_intersects, _segments, _inside,
                                    bez, seg_point, seg_tangent, signed_area, unit)


def black_side(paths):
    """+1 / -1 per contour: which side of the drawing direction is outside the black."""
    polys = [_polygon(c, t) for c, t in paths]
    out = []
    for k, poly in enumerate(polys):
        depth = sum(1 for m in range(len(polys)) if m != k and all(_inside(p, polys[m]) for p in poly[::4]))
        ccw = signed_area(poly, ["line"] * len(poly)) > 0
        out.append(1 if ccw != (depth % 2 == 1) else -1)
    return out


def measure_stroke(paths):
    """Most common thickness, measured from the outline straight into the black."""
    sides = black_side(paths)
    walls = []
    for c, t in paths:
        poly = _polygon(c, t, 10)
        walls += list(zip(poly, poly[1:] + poly[:1]))
    polys = [_polygon(c, t, 10) for c, t in paths]

    def black(p):        # overlapping contours count as one shape
        depth = 0
        for poly, side, (c, t) in zip(polys, sides, paths):
            if _inside(p, poly):
                filled = (signed_area(poly, ["line"] * len(poly)) > 0) == (side > 0)
                depth += 1 if filled else -1
        return depth > 0

    def leaves_black(start, hits, dx, dy):
        for h in sorted(hits):
            d = h * 1498 + 1
            if not black((start[0] + dx * d, start[1] + dy * d)):
                return h * 1498 + 2
        return None

    found = []
    for (c, t), side in zip(paths, sides):
        for seg in _segments(c, t)[1]:
            length = math.hypot(seg[1][-1][0] - seg[1][0][0], seg[1][-1][1] - seg[1][0][1])
            for u in (0.2, 0.35, 0.5, 0.65, 0.8):
                x, y = seg_point(seg, u)
                tx, ty = seg_tangent(seg, u)
                dx, dy = -ty * side, tx * side          # into the black
                start, end = (x + dx * 2, y + dy * 2), (x + dx * 1500, y + dy * 1500)
                hits = [r[0] for r in (_isect(start, end, a, b) for a, b in walls) if r and 0 < r[0] < 1 and 0 <= r[1] <= 1]
                if black((x - dx * 2, y - dy * 2)):
                    continue                        # this edge lies inside another contour
                thick = leaves_black(start, hits, dx, dy)
                if thick:
                    found.append((thick, length))
    if not found:
        return 0.0
    best = max(found, key=lambda f: sum(w for v, w in found if abs(v - f[0]) <= 5))
    near = [(v, w) for v, w in found if abs(v - best[0]) <= 5]
    return sum(v * w for v, w in near) / max(sum(w for v, w in near), 1e-6)


def fit_curve(pts, t1, t2):
    """Cubic through the ends of pts with the given end tangents (both pointing inwards)."""
    acc = [0.0]
    for p, q in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.hypot(q[0]-p[0], q[1]-p[1]))
    Q0, Q3 = pts[0], pts[-1]
    if acc[-1] < 1e-6:
        return Q0, Q3
    u = [v / acc[-1] for v in acc]
    a = b = acc[-1] / 3.0
    for _ in range(15):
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
            if na > 0 and nb > 0 and max(na, nb) < 2 * acc[-1]:
                a, b = na, nb
        C = [Q0, (Q0[0]+t1[0]*a, Q0[1]+t1[1]*a), (Q3[0]+t2[0]*b, Q3[1]+t2[1]*b), Q3]
        fine = [bez(C, k / 128.0) for k in range(129)]
        u = [min(range(129), key=lambda k: (fine[k][0]-p[0])**2 + (fine[k][1]-p[1])**2) / 128.0 for p in pts]
        u[0], u[-1] = 0.0, 1.0
    return C[1], C[2]


def scale_contour(old, types, side, sx, sy, center, moved, half, new_half):
    """center -> moved: fixed point of the center line before and after."""
    on, segs = _segments(old, types)

    def tangent(seg, t):
        x, y = seg_tangent(seg, t)
        return unit(x * sx, y * sy)

    def point(seg, t):
        x, y = seg_point(seg, t)
        tx, ty = seg_tangent(seg, t)
        nx, ny = ty * side, -tx * side
        mx, my = unit(nx / sx, ny / sy)
        return (moved[0] + (x - nx * half - center[0]) * sx + mx * new_half,
                moved[1] + (y - ny * half - center[1]) * sy + my * new_half)

    def trace(seg):
        steps = 1 if seg[0] == "l" else 64
        return [(k / float(steps), point(seg, k / float(steps))) for k in range(steps + 1)]

    m = len(segs)
    start, end, corner = [0.0] * m, [1.0] * m, [None] * m      # corner k: between segment k-1 and k
    traces = [trace(s) for s in segs]
    for k in range(m):
        a, b = segs[k-1], segs[k]
        ta, tb = tangent(a, 1.0), tangent(b, 0.0)
        pa, pb = traces[k-1][-1][1], traces[k][0][1]
        if ta[0]*tb[0] + ta[1]*tb[1] > 0.9995 or math.hypot(pa[0]-pb[0], pa[1]-pb[1]) < 0.01:
            corner[k] = ((pa[0]+pb[0]) / 2, (pa[1]+pb[1]) / 2)
            continue
        best = None
        for (u0, p0), (u1, p1) in zip(traces[k-1], traces[k-1][1:]):
            for (v0, q0), (v1, q1) in zip(traces[k], traces[k][1:]):
                r = _isect(p0, p1, q0, q1)
                if r and 0 <= r[0] <= 1 and 0 <= r[1] <= 1:
                    u, v = u0 + (u1-u0)*r[0], v0 + (v1-v0)*r[1]
                    if best is None or (1-u) + v < best[0]:
                        best = ((1-u) + v, u, v, (p0[0] + (p1[0]-p0[0])*r[0], p0[1] + (p1[1]-p0[1])*r[0]))
        if best and best[1] > 0.05 and best[2] < 0.95:
            end[k-1], start[k], corner[k] = best[1], best[2], best[3]
            continue
        miter = _line_line(pa, ta, pb, tb)
        mid = ((pa[0]+pb[0]) / 2, (pa[1]+pb[1]) / 2)
        corner[k] = miter if miter and math.hypot(miter[0]-mid[0], miter[1]-mid[1]) < 3 * max(half, new_half) else mid
    new = list(old)
    n = len(old)
    for k, (i, seg) in enumerate(zip(on, segs)):
        new[i] = corner[k]
        if seg[0] == "c":
            t0, t1 = start[k], end[k]
            pts = [corner[k]] + [point(seg, t0 + (t1-t0) * j / 32.0) for j in range(1, 32)] + [corner[(k+1) % m]]
            ta, tb = tangent(seg, t0), tangent(seg, t1)
            new[(i+1) % n], new[(i+2) % n] = fit_curve(pts, ta, (-tb[0], -tb[1]))
    return new


def scale_paths(paths, box, new_box, stroke, new_stroke):
    """box / new_box: (left, bottom, right, top) of the outline before and after."""
    half, new_half = stroke / 2.0, new_stroke / 2.0

    def ratio(lo, hi, new_lo, new_hi):
        before, after = hi - lo - stroke, new_hi - new_lo - new_stroke
        if before < 0.25 * stroke:            # nothing but one stroke in this direction, e.g. the width of I
            return 1.0
        return after / before
    sx, sy = ratio(box[0], box[2], new_box[0], new_box[2]), ratio(box[1], box[3], new_box[1], new_box[3])
    if sx < 0.05 or sy < 0.05:
        return None
    sides = black_side(paths)
    center, moved = (box[0] + half, box[1] + half), (new_box[0] + new_half, new_box[1] + new_half)
    return [scale_contour(c, t, s, sx, sy, center, moved, half, new_half) for (c, t), s in zip(paths, sides)]


def bounds(paths):
    pts = [p for c, t in paths for p in _polygon(c, t, 24)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def damaged(paths, new):
    for (c, t), d in zip(paths, new):
        a, b = _polygon(c, t, 8), _polygon(d, t, 8)
        line = ["line"] * len(a)
        if (signed_area(a, line) > 0) != (signed_area(b, line) > 0) or (_self_intersects(b) and not _self_intersects(a)):
            return True
    return False


def run(height, width, stroke, origin, keep_sidebearings):
    """height, width: percent. stroke: new thickness in units, None = keep the current one.
    origin: fixed point of the selected object, (0..1 from the left, 0..1 from the bottom)."""
    from GlyphsApp import Glyphs
    from Foundation import NSPoint
    where = "%s %s" % ({0: "bottom", 0.5: "middle", 1: "top"}[origin[1]], {0: "left", 0.5: "center", 1: "right"}[origin[0]])
    print("Scale Keeping Stroke: height %g%%, width %g%%, stroke %s, from %s"
          % (height, width, "kept" if stroke is None else "%g" % stroke, where))
    font = Glyphs.font
    master = font.selectedFontMaster
    h, w = height / 100.0, width / 100.0
    done, tight, empty = [], [], []
    glyphs = {l.parent for l in font.selectedLayers}
    for glyph in glyphs:
        layer = glyph.layers[master.id]
        chosen = [p for p in layer.paths if any(nd.selected for nd in p.nodes)] or list(layer.paths)
        if not chosen:
            empty.append(glyph.name)
            continue
        whole = len(chosen) == len(layer.paths) and not layer.components
        paths = [([(nd.position.x, nd.position.y) for nd in p.nodes], [nd.type for nd in p.nodes]) for p in chosen]
        box = bounds(paths)
        now = measure_stroke(paths)
        new_box = (box[0], box[1], box[0] + (box[2] - box[0]) * w, box[1] + (box[3] - box[1]) * h)
        new = scale_paths(paths, box, new_box, now, now if stroke is None else stroke)
        if new is None or damaged(paths, new):
            tight.append(glyph.name)
            continue
        # measured on the result: a single stroke (I, hyphen) does not reach the size asked for
        got = bounds([(c, t) for c, (_, t) in zip(new, paths)])
        fixed = (box[0] + (box[2] - box[0]) * origin[0], box[1] + (box[3] - box[1]) * origin[1])
        dx = fixed[0] - (got[0] + (got[2] - got[0]) * origin[0])
        dy = fixed[1] - (got[1] + (got[3] - got[1]) * origin[1])
        if whole and keep_sidebearings:
            dx = box[0] - got[0]
        rx, ry = (got[2] - got[0]) / max(box[2] - box[0], 1e-6), (got[3] - got[1]) / max(box[3] - box[1], 1e-6)
        glyph.beginUndo()
        try:
            for p, pts in zip(chosen, new):
                for nd, (x, y) in zip(p.nodes, pts):
                    nd.position = NSPoint(round(x + dx, 1), round(y + dy, 1))
            if whole:
                for a in layer.anchors:
                    a.position = NSPoint(got[0] + dx + (a.position.x - box[0]) * rx, got[1] + dy + (a.position.y - box[1]) * ry)
                if keep_sidebearings:
                    layer.width += (got[2] - got[0]) - (box[2] - box[0])
        finally:
            glyph.endUndo()
        done.append("%s (stroke %.0f%s)" % (glyph.name, now, "" if stroke is None else " to %g" % stroke))
    print("Scaled %d: %s" % (len(done), " ".join(sorted(done)) or "none"))
    if tight:
        print("LEFT AS THEY WERE, strokes do not fit in that size, use a thinner stroke (%d): %s" % (len(tight), " ".join(sorted(tight))))
    if empty:
        print("Skipped, made of components only (%d): %s" % (len(empty), " ".join(sorted(empty))))
    changed = {n.split(" (")[0] for n in done}
    users = sorted(g.name for g in font.glyphs if g not in glyphs and any(c.componentName in changed for c in g.layers[master.id].components))
    if users:
        print("These use a scaled glyph as component and change with it (%d): %s" % (len(users), " ".join(users)))
    show_log(tight or not done)
