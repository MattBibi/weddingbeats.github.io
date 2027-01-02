"""Regenerate the static WinAnsi metrics after replacing the licensed TTFs (fontTools)."""
import json
from pathlib import Path
from fontTools.ttLib import TTFont

assets = Path(__file__).resolve().parent / 'backend' / 'print'
metrics = {}
for key, name in {'R': 'BodoniModa-Regular', 'I': 'BodoniModa-Italic',
                  'H': 'DMSans-Regular', 'Q': 'Lora-Italic'}.items():
    with TTFont(assets / (name+'.ttf')) as font:
        head, hhea, info = font['head'], font['hhea'], font['OS/2']
        cmap = font.getBestCmap()
        def units(v):
            return round(v * 1000 / head.unitsPerEm)
        widths = []
        for c in bytes(range(32,256)).decode('cp1252','replace'):
            glyph = cmap.get(ord(c),cmap[32])
            widths.append(units(font['hmtx'][glyph][0]))
        metrics[key] = dict(name=font['name'].getDebugName(6),widths=widths,
            ascent=units(hhea.ascent),descent=units(hhea.descent),
            cap=units(info.sCapHeight),angle=font['post'].italicAngle,
            box=[units(x) for x in (head.xMin,head.yMin,head.xMax,head.yMax)])
(assets/'metrics.json').write_text(json.dumps(metrics,indent=1)+'\n')
