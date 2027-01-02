"""Verify the app and create a deterministic Lambda bundle with no vendored SDK."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parent
subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'], cwd=root, check=True)
for js in ('qr.js','app.js'):
    subprocess.run(['node','--check',root/'web'/js], check=True)
for filename in ('index.html','app.js','app.css','qr.js'):
    source=(root/'web'/filename).read_text()
    if any(word in source for word in ('window.SAMPLEMAIL','window.SAMPLEPDF','id="wb-local-demo"')):
        raise ValueError('Only production assets may be shipped')
out = root / 'build'
out.mkdir(exist_ok=True)
target = out / 'service.zip'
with zipfile.ZipFile(target,'w') as z:
    for module in ('app.py','storage.py','keepsake.py'):
        source = (root/'backend'/module).read_bytes()
        compile(source,module,'exec')
        z.writestr(zipfile.ZipInfo(module), source, compress_type=zipfile.ZIP_DEFLATED)
    for asset in sorted((root/'backend'/'print').iterdir()):
        if asset.suffix in ('.jpg','.json','.ttf','.txt'):
            z.writestr(zipfile.ZipInfo('print/'+asset.name), asset.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
name=hashlib.sha256(target.read_bytes()).hexdigest()
print(f'Bundle at {target}, object key wedding-requests/{name}.zip')
