#MenuTitle: Scale Keeping Stroke
# -*- coding: utf-8 -*-
"""
Scales the selected glyphs in the active master in height and/or width while the strokes keep their
thickness, curves, diagonals and round caps included. Nodes are not added or removed.
- Origin: the point of the object that stays where it is, one of 9.
- Stroke: empty = keep, or a new thickness in units (e.g. 90 for superiors).
- With nodes selected in an Edit tab only those paths are scaled, as one object.
- Keep sidebearings (whole glyphs only): LSB and RSB stay the same and the width follows, so
  left/center/right of the origin has no effect. Off: the advance width does not change.
- Glyphs whose strokes would not fit in the new size are left untouched and listed.
"""
import glob, importlib, os, sys

# scripts/ is symlinked into Glyphs; the shared code is next to the real folder, in scripts-lib/
folders = [os.path.dirname(os.path.realpath(globals().get("__file__") or "."))]
folders += [os.path.realpath(p) for p in glob.glob(os.path.expanduser("~/Library/Application Support/Glyphs*/Scripts/*"))]
for folder in folders:
    lib = os.path.join(os.path.dirname(folder), "scripts-lib")
    if os.path.isfile(os.path.join(lib, "master_tools.py")) and lib not in sys.path:
        sys.path.insert(0, lib)
import master_tools
import scale_tools
import dialog_tools
importlib.reload(master_tools)
importlib.reload(scale_tools)
importlib.reload(dialog_tools)

box = dialog_tools.Dialog("scaleKeepingStroke", "Scale Keeping Stroke",
                          "Height and width in percent. Leave Stroke empty to keep the thickness.", "Scale", (250, 120))
for name, default, y in (("Height", "100", 92), ("Width", "100", 62), ("Stroke", "", 32)):
    box.label(name, 0, y, 50)
    box.field(name, default, 54, y, 70)
box.label("Origin", 155, 98, 80)
box.nine_points("Origin", 155, 30)
box.checkbox("Keep", "Keep sidebearings (whole glyphs)", "0", 0, 0, 250)

if box.ask():
    try:
        height, width = float(box["Height"]), float(box["Width"])
        stroke = float(box["Stroke"]) if box["Stroke"] else None
        valid = min(height, width, 1 if stroke is None else stroke) > 0
    except ValueError:
        valid = False
    if valid:
        box.remember()
        row, column = (int(v) for v in box["Origin"].split())
        scale_tools.run(height, width, stroke, (column / 2.0, 1 - row / 2.0), box["Keep"] == "1")
    else:
        print("Scale Keeping Stroke: height and width must be numbers above 0, stroke a number or empty.")
        master_tools.show_log()
