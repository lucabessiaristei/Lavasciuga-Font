"""Last step of the build, after fontmake: STAT table and named instances (variable font only), smart dropout and gasp.
Usage: python scripts-lib/finish_build.py font.ttf [font.ttf ...]"""
import sys

from axisregistry import build_fvar_instances, build_stat
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import ttProgram

for path in sys.argv[1:]:
    font = TTFont(path)
    if "fvar" in font:
        build_stat(font)
        build_fvar_instances(font)
    prep = newTable("prep")
    prep.program = ttProgram.Program()
    prep.program.fromAssembly(["PUSHW[]", "511", "SCANCTRL[]", "PUSHB[]", "4", "SCANTYPE[]"])
    font["prep"] = prep
    gasp = newTable("gasp")
    gasp.gaspRange = {0xFFFF: 0x000F}
    font["gasp"] = gasp
    font["head"].flags |= 1 << 3
    font.save(path)
    print("finished", path)
