#!/usr/bin/env python3
"""Compare the running desktop, mobile and game assets to the staged release."""
import json
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError

root = Path('build/cloudrun/public')
origin = sys.argv[1].rstrip('/')
meta = json.loads((root / 'build.json').read_text())
game = meta['gamePath'].rsplit('/', 1)[0]

def verify(route, expected, wasm=False):
    request = Request(origin + route, headers={'Accept-Encoding': 'gzip' if wasm else 'identity'})
    with urlopen(request, timeout=35) as response:
        if response.status != 200 or response.read() != expected:
            raise ValueError('Unexpected response for ' + route)
        if wasm and (response.headers.get_content_type() != 'application/wasm'
                     or response.headers.get('Content-Encoding') != 'gzip'):
            raise ValueError('WebAssembly headers are incorrect')

for attempt in range(6):
    try:
        verify('/health', b'ok\n')
        verify('/build.json', (root / 'build.json').read_bytes())
        break
    except (URLError, TimeoutError, ValueError):
        if attempt == 5:
            raise
        time.sleep(5)
for route, path in [('/', 'index.html'), ('/mobile', 'mobile/index.html'),
                    ('/mobile/mobile.js', 'mobile/mobile.js'), ('/site.js', 'site.js'),
                    ('/mobile/steering.js', 'mobile/steering.js'), ('/mobile/mobile.css', 'mobile/mobile.css')]:
    verify(route, (root / path).read_bytes())
for asset in ('index.html', 'index.js', 'index.pck', 'mobile-engine.js'):
    path = game + '/' + asset
    verify(path, (root / path.lstrip('/')).read_bytes())
wasm = game + '/index.wasm'
verify(wasm, (root / (wasm.lstrip('/') + '.gz')).read_bytes(), True)
print('Verified', origin, meta['version'])
