#MenuTitle: Lavasciuga - HT Spacing
# -*- coding: utf-8 -*-
"""
Spaces glyphs with the engine of HT Letterspacer 2.0 and the rules below, which reproduce the spacing
of the Regular (measured on it: letters and digits within about 1 unit).
- Area, depth and overshoot come from the master: custom parameters paramArea 300, paramDepth 5,
  paramOver 0. The factors below multiply the area.
- Left alone: combining marks, symbols (spaced by hand, tabular) and the parts that only exist as
  components.
- Composites aligned automatically follow their base. Those placed by hand get the same change as their
  outer letters; where the outer part is a hook, tail or descender they are spaced like a letter.
  The distances between their components never change.
"""
import glob, importlib, os, sys

# scripts/ is symlinked into Glyphs; the shared code is next to the real folder, in scripts-lib/
folders = [os.path.dirname(os.path.realpath(globals().get("__file__") or "."))]
folders += [os.path.realpath(p) for p in glob.glob(os.path.expanduser("~/Library/Application Support/Glyphs*/Scripts/*"))]
for folder in folders:
    lib = os.path.join(os.path.dirname(folder), "scripts-lib")
    if os.path.isfile(os.path.join(lib, "master_tools.py")) and lib not in sys.path:
        sys.path.insert(0, lib)
import dialog_tools
import master_tools
importlib.reload(master_tools)
importlib.reload(dialog_tools)
from htls import config, engine, rules
from GlyphsApp import Glyphs

# category, subcategory, glyph names, factor, reference glyph for the height ("" = the glyph itself)
RULES = [
    ("Letter", "Any", [], 1.0, "H"),
    ("Number", "Decimal Digit", [], 1.2, "one"),
    ("Punctuation", "Any", [], 1.2, ""),
    ("Punctuation", "Dash", [], 1.0, ""),
    ("Symbol", "Currency", [], 1.6, ""),
    ("Any", "Any", ["period"], 1.4, ""),
    ("Any", "Any", ["wavedash"], 1.2, ""),
    ("Any", "Any", ["glottalstop"], 1.25, ""),
    ("Any", "Any", ["ampersand", "at", "percent", "paragraph", "section", "underscore", "apostrophemod",
                    "ordfeminine"], 1.0, ""),
]
SMALL = 0.8                    # superiors, inferiors, numerators and denominators
SMALL_NAMES = ("superior", "inferior", ".numr", ".dnom")
PARTS = ("tail", "tail-cy", "descender-cy", "descender-cy.alt", "descender-cy.middle", "percentage_o")


def build_rules(font):
    listed = [n for r in RULES for n in r[2]]
    out = {}
    for k, (category, sub, names, factor, reference) in enumerate(RULES):
        out["rule%d" % k] = config.make_rule(category=category, subcategory=sub, glyphlist=names, reference=reference,
                                             area={"mode": "percent", "value": factor * 100})
    small = [g.name for g in font.glyphs if any(s in g.name for s in SMALL_NAMES) and g.name not in listed]
    if small:
        out["small"] = config.make_rule(glyphlist=small, area={"mode": "percent", "value": SMALL * 100})
    return out


KEEP = ("qhooktail", "Chook")    # spaced by hand: their hook sticks out on purpose


def followed(layer, layers, change):
    """Change (LSB, RSB) of a composite placed by hand = that of its outermost letters."""
    parts = [c for c in layer.components if c.componentName in layers and not master_tools.is_mark(layers[c.componentName].parent)]
    if not parts:
        return None
    sides = []
    for right in (False, True):
        part = max(parts, key=lambda c: (c.bounds.origin.x + c.bounds.size.width) if right else -c.bounds.origin.x)
        t = part.transform
        if abs(abs(t[0]) - 1) > 0.001 or abs(t[1]) > 0.001 or part.componentName not in change:
            return None                       # scaled, rotated, or its letter was not spaced
        sides.append(change[part.componentName][right != (t[0] < 0)])
    return tuple(sides)


def run(font, master, glyphs):
    found, wanted, change, by_hand, failed = build_rules(font), {}, {}, [], []
    layers = {g.name: g.layers[master.id] for g in font.glyphs}
    depth = master_tools.levels(layers)
    chosen = {g.name for g in glyphs}
    for name in sorted(layers, key=depth.get):
        if layers[name].components:
            layers[name].updateMetrics()
    for glyph in glyphs:
        layer = layers[glyph.name]
        if not layer.paths:
            continue
        if glyph.name in PARTS or not glyph.export or glyph.category == "Mark" or not rules.find_rule(glyph, found):
            by_hand.append(glyph.name)
            continue
        used = engine.HTLSEngine(layer, font_rules=found)
        sides = used.current_layer_sidebearings()
        if sides is None:
            failed.append("%s: %s" % (glyph.name, " ".join(used.output.split()) or "no result"))
        else:
            wanted[glyph.name] = sides
            change[glyph.name] = (sides[0] - layer.LSB, sides[1] - layer.RSB)
    follow = 0
    for glyph in sorted(font.glyphs, key=lambda g: depth[g.name]):
        layer = layers[glyph.name]
        if layer.paths or not layer.components or master_tools.is_mark(glyph):
            continue
        both = followed(layer, layers, change)
        if not both and glyph.category == "Letter" and glyph.name in chosen and glyph.name not in KEEP and master_tools.is_loose(layer):
            sides = engine.HTLSEngine(layer, font_rules=found).current_layer_sidebearings()
            both = sides and (sides[0] - layer.LSB, sides[1] - layer.RSB)
        if both:
            change[glyph.name] = both
            if master_tools.is_loose(layer):
                wanted[glyph.name] = (layer.LSB + both[0], layer.RSB + both[1])
                follow += 1
    font.disableUpdateInterface()
    try:
        changed, fixed = master_tools.set_sidebearings(font, master, wanted)
    finally:
        font.enableUpdateInterface()
    changed.sort(key=lambda c: -max(abs(c[2][0] - c[1][0]), abs(c[2][1] - c[1][1])))
    print("HT Spacing on %s: area %s, depth %s, over %s" % (
        (master.name,) + tuple(master.customParameters[p] for p in ("paramArea", "paramDepth", "paramOver"))))
    print("Spaced %d glyphs and %d composites placed by hand. Changed %d (LSB/RSB, largest first): %s" % (
        len(wanted) - follow, follow, len(changed),
        ", ".join("%s %.0f/%.0f > %.0f/%.0f" % ((n,) + tuple(a) + tuple(b)) for n, a, b in changed) or "none"))
    print("Left alone, marks, symbols and parts (%d): %s" % (len(by_hand), ", ".join(by_hand) or "none"))
    if failed:
        print("NOT spaced (%d): %s" % (len(failed), "; ".join(failed)))
    return failed


def main():
    font = Glyphs.font
    names = [m.name for m in font.masters]
    active = names.index(font.selectedFontMaster.name)
    box = dialog_tools.Dialog("lavasciugaHTSpacing", "HT Spacing", "Spaces with HT Letterspacer and the parameters of the master.",
                              "Space", (260, 66))
    box.label("Glyphs", 0, 36, 50)
    box.popup("Glyphs", ["Selected", "Whole font"], 56, 36, 170)
    box.label("Master", 0, 6, 50)
    box.popup("Master", ["Active: %s" % names[active]] + [n for n in names if n != names[active]] + ["All masters"], 56, 6, 170)
    if not box.ask():
        return
    box.remember()
    chosen = box["Master"]
    if chosen == "All masters":
        masters = list(font.masters)
    else:
        masters = [font.selectedFontMaster if chosen.startswith("Active: ") else font.masters[names.index(chosen)]]
    whole = box["Glyphs"] == "Whole font"
    glyphs = list(font.glyphs) if whole else list({l.parent.name: l.parent for l in font.selectedLayers}.values())
    failed = []
    for master in masters:
        if any(master.customParameters[p] is None for p in ("paramArea", "paramDepth")):
            print("HT Spacing: %s has no paramArea and paramDepth. Add them in Font Info > Masters > Custom Parameters." % master.name)
            failed.append(master.name)
        else:
            failed += run(font, master, glyphs)
    master_tools.show_log(failed)


main()
