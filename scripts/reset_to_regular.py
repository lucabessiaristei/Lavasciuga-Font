#MenuTitle: Reset to Regular
# -*- coding: utf-8 -*-
"""
Replaces outlines, anchors and width of the selected glyphs with those of Regular.
Manual edits are lost, so it asks first. With Regular active it works on the other master.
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
from AppKit import NSAlert, NSAlertFirstButtonReturn
from GlyphsApp import Glyphs

source, target = master_tools.masters(Glyphs.font)
count = len({l.parent.name for l in Glyphs.font.selectedLayers})
alert = NSAlert.alloc().init()
alert.setMessageText_("Reset %d glyphs of %s to %s?" % (count, target.name if target else "?", source.name))
alert.setInformativeText_("Outlines, anchors and widths will be replaced. Manual edits are lost.")
alert.addButtonWithTitle_("Cancel")
alert.addButtonWithTitle_("Reset")
if alert.runModal() != NSAlertFirstButtonReturn:
    master_tools.reset()
