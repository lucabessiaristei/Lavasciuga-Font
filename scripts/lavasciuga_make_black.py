#MenuTitle: Lavasciuga - Make Black
# -*- coding: utf-8 -*-
"""
Builds the Black of the selected glyphs: copies their outlines from Regular and thickens them,
without adding or removing nodes. It always writes to Black, whichever master is active.
- On-curve nodes move along the outward normal; handles keep their direction, their lengths
  are fitted to the true offset. Filled contours grow and counters shrink.
- If some selected glyphs already have a Black made by this script, it asks whether to skip
  them (your edits stay) or to redo them from Regular (your edits are lost).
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

D = 30                    # offset for regular glyphs (units, same on X and Y)
SMALL_FACTOR = 0.6        # offset multiplier for superiors/inferiors/numr/dnom and marks
RESET = True              # copy the outlines from Regular before offsetting
MATCH_SIDEBEARINGS = True # give each glyph the same LSB/RSB it has in Regular

from AppKit import NSAlert, NSAlertFirstButtonReturn, NSAlertSecondButtonReturn
from GlyphsApp import Glyphs


def ask_skip():
    """True = skip the glyphs already done, False = redo them, None = cancel."""
    font = Glyphs.font
    master = master_tools.masters(font)[1]
    if master is None:
        return True
    ready = sorted({l.parent.name for l in font.selectedLayers
                    if l.parent.layers[master.id].userData[master_tools.MARK] is not None})
    if not ready:
        return True
    alert = NSAlert.alloc().init()
    alert.setMessageText_("%d selected glyphs already have a Black" % len(ready))
    alert.setInformativeText_("%s\n\nRedo replaces them with a fresh offset of Regular: manual edits are lost."
                              % (" ".join(ready[:20]) + (" ..." if len(ready) > 20 else "")))
    alert.addButtonWithTitle_("Skip them")
    alert.addButtonWithTitle_("Redo from Regular")
    alert.addButtonWithTitle_("Cancel")
    answer = alert.runModal()
    if answer == NSAlertFirstButtonReturn:
        return True
    return False if answer == NSAlertSecondButtonReturn else None


skip_done = ask_skip()
if skip_done is not None:
    master_tools.offset(D, SMALL_FACTOR, RESET, MATCH_SIDEBEARINGS, skip_done)
