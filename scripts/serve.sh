#!/usr/bin/env bash
# Serve the static web/ demo locally with SPA fallback for /docs and /docs/components/*.
set -eu

root="$(cd "$(dirname "$0")/.." && pwd)"
port="${1:-8080}"

exec python3 - "$root/web" "$root/public" "$port" <<'PY'
import functools
import http.server
import os
import sys

directory, public_dir, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
registry_dir = os.path.realpath(os.path.join(public_dir, 'r'))

class SpaHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        '.wasm': 'application/wasm',
        '.js': 'application/javascript',
        '.json': 'application/json; charset=utf-8',
        '.wgsl': 'text/plain; charset=utf-8',
    }

    def translate_path(self, path):
        clean = path.split('?', 1)[0].split('#', 1)[0]
        if clean == '/og.png':
            return os.path.join(public_dir, 'og.png')
        if clean.startswith('/r/'):
            rel = clean[len('/r/'):]
            target = os.path.realpath(os.path.join(registry_dir, rel))
            if target == registry_dir or target.startswith(registry_dir + os.sep):
                return target
            return os.path.join(registry_dir, '__forbidden__')
        return super().translate_path(path)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def do_GET(self):
        raw = self.path
        path = raw.split('?', 1)[0].split('#', 1)[0]
        query = ('?' + raw.split('?', 1)[1]) if '?' in raw else ''
        if not path.startswith('/r/'):
            rel = path.strip('/')
            full = os.path.join(self.directory, rel)
            nested = os.path.join(full, 'index.html') if rel else ''
            if path != '/' and rel and os.path.isfile(nested):
                self.path = '/' + rel + '/index.html' + query
            elif path != '/' and not os.path.exists(full) and '.' not in os.path.basename(path):
                self.path = '/index.html' + query
        return super().do_GET()

handler = functools.partial(SpaHandler, directory=directory)
http.server.ThreadingHTTPServer(('0.0.0.0', port), handler).serve_forever()
PY
