#MenuTitle: Flatten Tagged
# -*- coding: utf-8 -*-
"""
Run on the BUILD COPY only (e.g. Lavasciuga-polished-flat.glyphs), never on the editable source.
- Glyphs tagged "to-flat": decompose, remove overlap, round, remove overlap again,
  clean up paths, remove near-colinear line nodes, correct path direction.
- Glyphs tagged "to-decompose": decompose only.
Original single-master version restored from the repo's .build notes; ALL_MASTERS added
for the variable font, plus a compatibility report across masters.
"""
from GlyphsApp import Glyphs, LINE
import math

ALL_MASTERS = True    # False = only the selected master (original behaviour)
COLINEAR_EPS = 1.5    # perp distance under which a line-line node counts as redundant
FLAT_TAG = "to-flat"
DECOMPOSE_TAG = "to-decompose"

print("Flatten Tagged")

def show_log():
    try:
        Glyphs.showMacroWindow()
    except Exception:
        pass


font = Glyphs.font
masters = list(font.masters) if ALL_MASTERS else [font.selectedFontMaster]


def perp_dist(p, a, c):
    dx, dy = c.x - a.x, c.y - a.y
    L = math.hypot(dx, dy)
    if L == 0:
        return math.hypot(p.x - a.x, p.y - a.y)
    return abs((p.x - a.x) * dy - (p.y - a.y) * dx) / L


def remove_near_colinear(layer, eps=COLINEAR_EPS):
    # remove line-line corner nodes within eps of the straight line between
    # their neighbours: catches fontbakery near-colinear cases that
    # cleanUpPaths leaves (above its own tolerance)
    for path in layer.paths:
        changed = True
        while changed:
            changed = False
            nodes = path.nodes
            n = len(nodes)
            if n < 3:
                break
            for i in range(n):
                b = nodes[i]
                nxt = nodes[(i + 1) % n]
                if b.type != LINE or nxt.type != LINE:
                    continue  # need a line into b and a line out of b
                prv = nodes[(i - 1) % n]
                if perp_dist(b.position, prv.position, nxt.position) < eps:
                    path.removeNodeCheckKeepShape_(b)
                    changed = True
                    break


def has_closed_gap(glyph):
    """One already flat contour with nodes stacked on purpose in some master (see Match Nodes to Regular):
    cleaning it up would delete them and break the interpolation."""
    layers = [glyph.layers[m.id] for m in masters]
    if len({l.compareString() for l in layers}) != 1 or any(len(l.shapes) != 1 or len(l.paths) != 1 for l in layers):
        return False
    for l in layers:
        pts = [(n.position.x, n.position.y) for n in l.paths[0].nodes if n.type != "offcurve"]
        if any(math.hypot(a[0] - b[0], a[1] - b[1]) < 0.5 for a, b in zip(pts, pts[1:] + pts[:1])):
            return True
    return False


flat_glyphs = [g for g in font.glyphs if FLAT_TAG in g.tags]
closed = [g.name for g in flat_glyphs if len(masters) > 1 and has_closed_gap(g)]
if closed:
    flat_glyphs = [g for g in flat_glyphs if g.name not in closed]
    print("Left as they are, already flat with a closed gap (%d): %s" % (len(closed), " ".join(sorted(closed))))
decomp_glyphs = [g for g in font.glyphs if DECOMPOSE_TAG in g.tags]

if not flat_glyphs and not decomp_glyphs:
    print("No glyphs tagged %s or %s." % (FLAT_TAG, DECOMPOSE_TAG))
    show_log()
else:
    font.disableUpdateInterface()
    try:
        for m in masters:
            for g in flat_glyphs:
                layer = g.layers[m.id]
                layer.decomposeComponents()
                layer.removeOverlap()
                layer.roundCoordinates()
                layer.removeOverlap()        # second pass merges duplicates after rounding
                layer.cleanUpPaths()         # native tidy: coincident + redundant nodes
                remove_near_colinear(layer)  # residual sub-tolerance colinear nodes
                layer.correctPathDirection()
            for g in decomp_glyphs:
                g.layers[m.id].decomposeComponents()
            print("%s: %d flattened, %d decomposed." % (m.name, len(flat_glyphs), len(decomp_glyphs)))
    finally:
        font.enableUpdateInterface()

    if len(font.masters) > 1:
        bad = []
        for g in flat_glyphs + decomp_glyphs:
            sigs = {g.layers[m.id].compareString() for m in font.masters}
            if len(sigs) > 1:
                bad.append(g.name)
        print("INCOMPATIBLE after flattening (%d): %s" % (len(bad), " ".join(sorted(bad))))
        if bad:
            show_log()
