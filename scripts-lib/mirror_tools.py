# -*- coding: utf-8 -*-
"""
Code of Mirror Half. d is the direction that gets mirrored: 0 = left/right, 1 = top/bottom.
"""
from GlyphsApp import Glyphs, GSNode, GSPath
from Foundation import NSPoint
import math
from master_tools import show_log

SOURCE_MASTER = "Regular" # reference master to pair the nodes; in fonts without it, the first master
PAIR_TOL = 10             # units: how far a node may be from the mirror of its partner in that master
TALL = 0.765              # of the cap height, on-curve nodes only: from here up a glyph counts as full-height


def node_list(layer):
    out = []
    for pi, p in enumerate(layer.paths):
        for ni, nd in enumerate(p.nodes):
            out.append((pi, ni, nd.position.x, nd.position.y, nd.type == "offcurve"))
    return out


def find_pairs(pts, tol, d):
    on = [q for q in pts if not q[4]]
    if not on:
        return None, None
    axis = (min(q[2+d] for q in on) + max(q[2+d] for q in on)) / 2.0
    pairs = {}
    for (pi, ni, x, y, off) in pts:
        mx, my = (x, 2 * axis - y) if d else (2 * axis - x, y)
        cands = [(abs(x2 - mx) + abs(y2 - my), (pj, nj)) for (pj, nj, x2, y2, off2) in pts
                 if off2 == off and abs(x2 - mx) <= tol and abs(y2 - my) <= tol]
        if not cands:
            return None, axis
        pairs[(pi, ni)] = min(cands)[1]
    if any(pairs.get(v) != k for k, v in pairs.items()):
        return None, axis          # not one-to-one
    return pairs, axis


def find_pairs_by_order(pts, tol, d):
    """Fallback: follows each contour in the opposite direction and compares it with its mirror.
    Single nodes may be off by more than tol, the average may not."""
    on = [q[2+d] for q in pts if not q[4]]
    axis = (min(on) + max(on)) / 2.0
    paths = {}
    for (pi, ni, x, y, off) in pts:
        paths.setdefault(pi, []).append((x, y, off))

    def compare(a, b):
        n, best = len(a), (1e9, None)
        for shift in range(n if n == len(b) else 0):
            total = 0.0
            for i, (x, y, off) in enumerate(a):
                u, w, off2 = b[(shift - i) % n]
                if off != off2:
                    break
                mx, my = (x, 2 * axis - y) if d else (2 * axis - x, y)
                total += math.hypot(mx - u, my - w)
            else:
                best = min(best, (total / n, shift))
        return best

    pairs = {}
    for pi, a in paths.items():
        cost, pj = min((compare(a, b)[0], pj) for pj, b in paths.items())
        if cost > tol or min((compare(paths[pj], b)[0], k) for k, b in paths.items())[1] != pi:
            return None
        shift = compare(a, paths[pj])[1]
        for i in range(len(a)):
            pairs[(pi, i)] = (pj, (shift - i) % len(a))
    return pairs if all(pairs[v] == k for k, v in pairs.items()) else None


def median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def is_bent(path, i, tol=3.0):
    """True when the two sides of node i are not collinear (degrees)."""
    p = path.nodes
    n = len(p)
    a, b, c = p[(i - 1) % n].position, p[i].position, p[(i + 1) % n].position
    d = math.atan2(c.y - b.y, c.x - b.x) - math.atan2(b.y - a.y, b.x - a.x)
    return abs(math.degrees((d + math.pi) % (2 * math.pi) - math.pi)) > tol


SNAP = 15.0   # units: a node this close to the axis is moved onto it instead of adding a new one


def curve_point(P, t):
    u = 1 - t
    return tuple(u*u*u*P[0][d] + 3*u*u*t*P[1][d] + 3*u*t*t*P[2][d] + t*t*t*P[3][d] for d in (0, 1))


def cut_curve(P, t0, t1):
    """Part of a curve between t0 and t1, exactly the same shape."""
    def mix(a, b, t):
        return (a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t)

    def left(Q, t):
        a, b, c = mix(Q[0], Q[1], t), mix(Q[1], Q[2], t), mix(Q[2], Q[3], t)
        d, e = mix(a, b, t), mix(b, c, t)
        return [Q[0], a, d, mix(d, e, t)]
    P = left(P, t1)[::-1]
    return left(P, 1 - t0 / t1)[::-1] if t0 > 0 else P[::-1]


def outline(pts, off):
    """Contour as a list of segments: 2 points = line, 4 points = curve."""
    n = len(pts)
    on = [i for i in range(n) if not off[i]]
    return on, [[pts[i], pts[(i+1) % n], pts[(i+2) % n], pts[on[(k+1) % len(on)]]] if off[(i+1) % n]
                else [pts[i], pts[on[(k+1) % len(on)]]] for k, i in enumerate(on)]


def extent(pts, off, d):
    v = []
    for P in outline(pts, off)[1]:
        v += [curve_point(P, k / 24.0)[d] for k in range(25)] if len(P) == 4 else [P[0][d], P[1][d]]
    return min(v), max(v)


UNTOUCHED = "does not cross the axis"


def mirror_path(pts, off, smooth, d, axis):
    """The whole contour on the other side of the axis, same drawing direction."""
    on, segs = outline(pts, off)

    def flip(p):
        return (p[0], 2 * axis - p[1]) if d else (2 * axis - p[0], p[1])
    n = len(segs)
    order = range(n - 1, -1, -1)
    return [[flip(p) for p in segs[k][::-1]] for k in order], [smooth[on[(k + 1) % n]] for k in order]


def path_distance(segments, pts):
    xs, ys = [p[0] for P in segments for p in P], [p[1] for P in segments for p in P]
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    return math.hypot(min(xs) + max(xs) - min(us) - max(us), min(ys) + max(ys) - min(vs) - max(vs))


def extent_of(layer, chosen, d):
    boxes = [extent([(nd.position.x, nd.position.y) for nd in layer.paths[pi].nodes],
                    [nd.type == "offcurve" for nd in layer.paths[pi].nodes], d) for pi in chosen]
    return min(b[0] for b in boxes), max(b[1] for b in boxes)


def mirror_half(pts, off, smooth, d, axis, keep_high):
    """Cuts a contour on the axis, keeps one half and mirrors it. d = 0: vertical axis, 1: horizontal.
    Returns (segments, smooth flag of each segment's start) or a text saying why it cannot."""
    sign = 1.0 if keep_high else -1.0

    def fold(p):      # -> (position along the axis, distance from it), kept half positive
        return (p[1-d], (p[d] - axis) * sign)

    def unfold(p):
        v = p[1] * sign + axis
        return (v, p[0]) if d == 0 else (p[0], v)

    def upright(h, node):   # handle at right angles to the axis, or None when it leans too much
        u, v = h[0] - node[0], h[1] - node[1]
        return (node[0], node[1] + math.copysign(math.hypot(u, v), v)) if abs(u) < 0.6 * abs(v) else None

    q = [fold(p) for p in pts]
    n = len(q)
    smooth = list(smooth)
    for i in range(n):
        if off[i] or abs(q[i][1]) > SNAP:
            continue
        node, move = (q[i][0], 0.0), -q[i][1]
        q[i] = node
        sides = [j for j in ((i-1) % n, (i+1) % n) if off[j]]
        for j in sides:
            q[j] = (q[j][0], q[j][1] + move)
        if smooth[i]:
            new = [upright(q[j], node) for j in sides]
            if all(new):
                for j, h in zip(sides, new):
                    q[j] = h
            else:
                smooth[i] = False
    on, segs = outline(q, off)

    pieces = []       # (points, smooth flag of the start, start is a cut)
    for i, P in zip(on, segs):
        roots = []
        if len(P) == 2:
            a, b = P[0][1], P[1][1]
            if a * b < 0:
                roots = [a / (a - b)]
        else:
            steps = [curve_point(P, k / 200.0)[1] for k in range(201)]
            for k in range(200):
                a, b = steps[k], steps[k+1]
                if a * b < 0:
                    lo, hi = k / 200.0, (k+1) / 200.0
                    for _ in range(40):
                        m = (lo + hi) / 2
                        if (curve_point(P, m)[1] > 0) == (a > 0):
                            lo = m
                        else:
                            hi = m
                    roots.append((lo + hi) / 2)
        cuts = [0.0] + [t for t in roots if 0.002 < t < 0.998] + [1.0]
        for t0, t1 in zip(cuts, cuts[1:]):
            if len(P) == 2:
                part = [tuple(P[0][e] + (P[1][e]-P[0][e]) * t for e in (0, 1)) for t in (t0, t1)]
                middle = (part[0][1] + part[1][1]) / 2
            else:
                part = cut_curve(P, t0, t1)
                middle = curve_point(part, 0.5)[1]
            pieces.append([part, smooth[i] if t0 == 0 else True, t0 > 0, middle > 0])
    changes = [k for k in range(len(pieces)) if pieces[k][3] != pieces[k-1][3]]
    if len(changes) != 2:
        return UNTOUCHED if not changes else "crosses the axis %d times" % len(changes)
    first = next(k for k in changes if pieces[k][3])
    half = []
    for k in range(len(pieces)):
        piece = pieces[(first + k) % len(pieces)]
        if not piece[3]:
            break
        half.append(piece)
    after = pieces[(first + len(half)) % len(pieces)]

    # the two points on the axis
    joints = []       # start, end: "drop" = straight stem, no node needed there
    for end, new_cut, was_smooth in ((0, half[0][2], half[0][1]), (1, after[2], after[1])):
        part = half[-1 if end else 0][0]
        node = part[-1 if end else 0] = (part[-1 if end else 0][0], 0.0)
        if len(part) == 2:
            other = part[0 if end else 1]
            if new_cut and abs(other[0]-node[0]) < 0.06 * abs(other[1]):
                part[-1 if end else 0] = (other[0], 0.0)
                joints.append("drop")
            else:
                joints.append(False)
        else:
            h = upright(part[2 if end else 1], node) if was_smooth else None
            if h:
                part[2 if end else 1] = h
            joints.append(bool(h))
    kept = [[list(p[0]), p[1]] for p in half]
    kept[0][1] = joints[0]
    flags = [p[1] for p in kept]
    copy = []
    for k in range(len(kept) - 1, -1, -1):
        points = [(u, -v) for u, v in kept[k][0]][::-1]
        copy.append([points, joints[1] if k == len(kept) - 1 else flags[k+1]])
    if joints[1] == "drop":
        kept[-1][0] = [kept[-1][0][0], copy[0][0][1]]
        copy.pop(0)
    whole = kept + copy
    if joints[0] == "drop":
        whole[-1][0] = [whole[-1][0][0], whole[0][0][1]]
        whole.pop(0)
    return [[unfold(p) for p in P] for P, _ in whole], [bool(s) for _, s in whole]


def new_path(segments, smooth):
    path = GSPath()
    for k, P in enumerate(segments):
        for x, y in P[1:-1]:
            path.nodes.append(GSNode((x, y), "offcurve"))
        node = GSNode(P[-1], "curve" if len(P) == 4 else "line")
        path.nodes.append(node)
        node.smooth = smooth[(k+1) % len(segments)]
    path.closed = True
    return path


def object_axis(src, dst, chosen, d, tall):
    """One axis for all the chosen paths: the center of their box or, top/bottom at full height,
    the center of the matching reference, because heights are shared by the masters."""
    low, high = extent_of(dst, chosen, d)
    if d and src.paths:
        boxes = [extent_of(src, [pi], 1) for pi in range(len(src.paths))] + [extent_of(src, range(len(src.paths)), 1)]
        a, b = min(boxes, key=lambda box: abs(box[0] - low) + abs(box[1] - high))
        if b - a >= tall and abs(a - low) + abs(b - high) < 150:
            return (a + b) / 2.0
    return (low + high) / 2.0


def rebuild_selected(src, dst, chosen, d, keep_high, tall, fixed):
    """Mirrors the selected paths without using the node structure of SOURCE_MASTER."""
    def data(path):
        return ([(nd.position.x, nd.position.y) for nd in path.nodes],
                [nd.type == "offcurve" for nd in path.nodes], [bool(nd.smooth) for nd in path.nodes])
    result, notes = {}, []
    axis = fixed
    if axis is None:
        axis = object_axis(src, dst, chosen, d, tall)
    alone, replaced = [], []       # paths that lie on one side of the axis: the good half, the other one
    for pi in chosen:
        pts, off, smooth = data(dst.paths[pi])
        done = mirror_half(pts, off, smooth, d, axis, keep_high)
        if not isinstance(done, str):
            result[pi] = done
        elif done != UNTOUCHED:
            notes.append("path %d %s" % (pi + 1, done))
        elif (sum(extent(pts, off, d)) / 2.0 > axis) == keep_high:
            alone.append(pi)
        else:
            replaced.append(pi)
    if not result and not alone:
        notes += ["path %d %s" % (pi + 1, UNTOUCHED) for pi in replaced]
        return 0, notes
    # a counter of the good half takes the place of its counterpart, or is added
    extra = []
    for pi in alone:
        twin = mirror_path(*data(dst.paths[pi]), d=d, axis=axis)
        if replaced:
            near = min(replaced, key=lambda k: path_distance(twin[0], data(dst.paths[k])[0]))
            replaced.remove(near)
            result[near] = twin
        else:
            extra.append(twin)
    shapes, pi = [], -1
    for shape in list(dst.shapes):
        if hasattr(shape, "nodes"):
            pi += 1
            if pi in replaced:
                continue
            if pi in result:
                shape = new_path(*result[pi])
        shapes.append(shape)
    shapes += [new_path(*twin) for twin in extra]
    dst.shapes = [s.copy() for s in shapes]
    return len(chosen), notes


def run(side, axis_at="auto", cut=False):
    """side: the half to keep, "left", "right", "top" or "bottom".
    axis_at: "auto", "center" (of the object as it is now) or a coordinate.
    cut: also cut and mirror whole glyphs whose nodes do not pair, not only selected paths."""
    d = 1 if side in ("top", "bottom") else 0
    keep_high = side in ("right", "top")
    print("Mirror Half: %s half kept, axis %s" % (side, axis_at if isinstance(axis_at, str) else "at %g" % axis_at))
    font = Glyphs.font
    target = font.selectedFontMaster
    source = next((m for m in font.masters if m.name == SOURCE_MASTER), font.masters[0])
    tall = TALL * target.capHeight
    done, skipped, rebuilt, differs = [], [], [], []
    font.disableUpdateInterface()
    try:
        for glyph in {l.parent for l in font.selectedLayers}:
            src = glyph.layers[source.id]
            dst = glyph.layers[target.id]
            if not dst.paths:
                continue
            selected = chosen = [pi for pi, p in enumerate(dst.paths) if any(nd.selected for nd in p.nodes)]
            label = glyph.name + (" (%d of %d paths)" % (len(chosen), len(dst.paths)) if chosen else "")
            if chosen:
                def types(layer, pi):
                    return [nd.type for nd in layer.paths[pi].nodes]
                compatible = len(src.paths) == len(dst.paths) and all(types(src, pi) == types(dst, pi) for pi in chosen)
            else:
                chosen = range(len(dst.paths))
                compatible = src.compareString() == dst.compareString()
            fixed = None if axis_at == "auto" else axis_at
            if fixed == "center":
                fixed = sum(extent_of(dst, chosen, d)) / 2.0
            if cut and not selected:
                selected = list(chosen)

            def pair(layer):
                pts = [q for q in node_list(layer) if q[0] in chosen]
                found, center = find_pairs(pts, PAIR_TOL, d)
                return pts, found or find_pairs_by_order(pts, PAIR_TOL, d), center
            pairs = None
            if compatible:         # the reference is the better guide: this half may have been edited
                spts, pairs, src_axis = pair(src)
            if pairs is None:      # other nodes than the reference, but symmetric on its own
                spts, pairs, src_axis = pair(dst)
                if pairs and d:
                    src_axis = object_axis(src, dst, chosen, d, tall)
            if pairs and not compatible:
                differs.append(glyph.name)
            if pairs is None:
                count, notes = rebuild_selected(src, dst, selected, d, keep_high, tall, fixed) if selected else (0, [])
                if count:
                    rebuilt.append(label)
                if notes or not count:
                    why = ", ".join(notes) or ("nodes differ from %s: select its paths, or run Match Nodes to Regular" % source.name
                                               if not compatible else "")
                    skipped.append(label + (": " + why if why else ""))
                continue
            nodes = {(pi, ni): nd for pi, p in enumerate(dst.paths) if pi in chosen for ni, nd in enumerate(p.nodes)}
            pos = {k: (nd.position.x, nd.position.y) for k, nd in nodes.items()}
            along = [q[2+d] for q in spts if not q[4]]
            if fixed is not None:
                axis = fixed
            elif d and max(along) - min(along) >= tall:
                axis = src_axis    # heights are shared by the masters: a half edited by hand must not move it
            else:
                axis = median([(pos[a][d] + pos[b][d]) / 2.0 for a, b in pairs.items()])
            before = {(q[0], q[1]): q[2+d] for q in spts}
            for a, b in pairs.items():
                if a == b:  # node on the axis
                    nodes[a].position = NSPoint(pos[a][0], axis) if d else NSPoint(axis, pos[a][1])
                    continue
                if a > b:   # each pair once
                    continue
                high, low = (a, b) if (before[a] >= before[b] if d else before[a] > before[b]) else (b, a)
                keep, copy = (high, low) if keep_high else (low, high)
                kx, ky = pos[keep]
                nodes[copy].position = NSPoint(kx, 2 * axis - ky) if d else NSPoint(2 * axis - kx, ky)
                if nodes[keep].type != "offcurve" and nodes[copy].smooth != nodes[keep].smooth:
                    nodes[copy].smooth = nodes[keep].smooth
            for a, b in pairs.items():
                if a == b and nodes[a].type != "offcurve" and nodes[a].smooth and is_bent(dst.paths[a[0]], a[1]):
                    nodes[a].smooth = False
            done.append(label)
    finally:
        font.enableUpdateInterface()
    if done:
        print("Mirrored, nodes kept (%d): %s" % (len(done), " ".join(sorted(done))))
    if rebuilt:
        print("Mirrored by cutting, nodes changed (%d): %s" % (len(rebuilt), " ".join(sorted(rebuilt))))
    if rebuilt or differs:
        print("Run Match Nodes to Regular on: %s" % " ".join(sorted(set(n.split(" (")[0] for n in rebuilt + differs))))
    if skipped:
        print("NOT mirrored, the two halves do not correspond (%d): %s" % (len(skipped), "; ".join(sorted(skipped))))
    show_log(skipped or not (done or rebuilt))
