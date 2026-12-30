#MenuTitle: Match Nodes to Regular
# -*- coding: utf-8 -*-
"""
Gives the selected glyphs the node structure of Regular WITHOUT changing their shape.
Contours that already match are left alone. With Regular active it works on the other master.
- Missing nodes are added by splitting your own curves (identical shape), missing anchors too.
- Extra nodes are merged away only if the outline moves less than 3 units, otherwise the
  contour is left untouched and listed.
- A different start node, contour order or drawing direction is fixed.
- Glyphs that stay incompatible are tagged offset-incompatible, with the reason printed;
  inverted or self-intersecting contours are tagged offset-check.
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
importlib.reload(master_tools)

master_tools.repair()
