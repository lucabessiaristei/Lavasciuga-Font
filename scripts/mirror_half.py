#MenuTitle: Mirror Half
# -*- coding: utf-8 -*-
"""
Makes the selected glyphs exactly symmetric in the active master by mirroring the good half.
- Normally no node is added or removed: nodes are paired with their mirror on Regular, where the
  glyph is symmetric in structure, and only moved. Node types (smooth/corner) are copied too.
- With something selected in an Edit tab only those paths are mirrored, as one object.
- Axis. Automatic: middle of the current node pairs or, top/bottom at full height, the center in
  Regular, so a half edited by hand does not move it. Object center: middle of the object as it
  is now. Position: the coordinate typed in the field (x for left/right, y for top/bottom).
- Paths that cannot be paired are cut on the axis: always when selected, for whole glyphs only
  with the checkbox on. The nodes change, so run Match Nodes to Regular afterwards.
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
import mirror_tools
import dialog_tools
importlib.reload(master_tools)
importlib.reload(mirror_tools)
importlib.reload(dialog_tools)

SIDES = ["Left", "Right", "Top", "Bottom"]
AXES = ["Automatic", "Object center", "Position"]

box = dialog_tools.Dialog("mirrorHalf", "Mirror Half", "The half to keep is copied onto the other one.", "Mirror", (300, 92))
box.label("Keep", 0, 66, 45)
box.popup("Side", SIDES, 50, 66, 140)
box.label("Axis", 0, 36, 45)
box.popup("Axis", AXES, 50, 36, 140)
box.field("Position", "", 200, 36, 70)
box.checkbox("Cut", "Cut glyphs whose nodes do not pair", "0", 0, 2, 300)

if box.ask():
    axis = {"Automatic": "auto", "Object center": "center"}.get(box["Axis"])
    if axis is None:
        try:
            axis = float(box["Position"])
        except ValueError:
            pass
    if axis is None:
        print("Mirror Half: with Axis on Position, type a coordinate in the field next to it.")
        master_tools.show_log()
    else:
        box.remember()
        mirror_tools.run(box["Side"].lower(), axis, box["Cut"] == "1")
