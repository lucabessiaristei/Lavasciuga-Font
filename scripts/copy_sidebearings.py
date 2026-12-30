#MenuTitle: Copy Sidebearings
# -*- coding: utf-8 -*-
"""
Gives the selected glyphs the LSB and RSB they have in Regular. Outlines keep their shape.
Works on one glyph or on the whole font. With Regular active it works on the other master.
- Accented glyphs aligned automatically follow their base by themselves.
- Components with automatic alignment off are put back where they were, in the whole font.
- Combining marks are left alone when mixed with other glyphs: they are placed by anchors, their
  spacing does not matter. Select only marks to do them too.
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

master_tools.spacing(skip_marks=True)
