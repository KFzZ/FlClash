"""A second build can discard glyph hinting, not glyphs or routing data."""
from pathlib import Path
from fontTools.ttLib import TTFont

from patch import check

path = Path('assets/fonts/JetBrainsMono-Regular.ttf')
font = TTFont(path, recalcTimestamp=False)
before = path.stat().st_size
original = font.getBestCmap()
for g in font['glyf'].glyphs.values():
    g.expand(font['glyf'])
    g.removeHinting()
for table in ('fpgm', 'cvt ', 'prep', 'hdmx', 'VDMX', 'LTSH'):
    if table in font:
        del font[table]
font.save(path)
check(TTFont(path).getBestCmap() == original, 'Unexpected font coverage loss')
print('Font byte change (no hinting):', path.stat().st_size - before)
