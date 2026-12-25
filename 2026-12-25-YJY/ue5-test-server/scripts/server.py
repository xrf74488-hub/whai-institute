# 文华学院《红枫校园模拟器》UE5 全平台测试服 HTTP 服务器（支持 PC / Android / iPhone + Gzip 极速压缩）
import os, gzip, mimetypes
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get('PORT', '8787'))
_GZ_CACHE = {}

class FastHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def do_GET(self):
        path_only = self.path.split('?', 1)[0]
        if path_only in ('/', '/index.html', '/v47.html'):
            fname = 'index.html' if path_only in ('/', '/index.html') else 'v47.html'
            fp = ROOT / fname
            if fp.is_file():
                mtime = fp.stat().st_mtime
                ae = self.headers.get('Accept-Encoding', '')
                if 'gzip' in ae:
                    cached = _GZ_CACHE.get(fname)
                    if not cached or cached[0] != mtime:
                        raw = fp.read_bytes()
                        gz = gzip.compress(raw, compresslevel=5)
                        _GZ_CACHE[fname] = (mtime, gz)
                    data = _GZ_CACHE[fname][1]
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Content-Length', str(len(data)))
                    self.send_header('Cache-Control', 'no-cache')
                    self.end_headers()
                    self.wfile.write(data)
                    return
        elif path_only.endswith('.bin.gz'):
            fp = ROOT / path_only.lstrip('/')
            if fp.is_file():
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'public, max-age=600')
                self.end_headers()
                self.wfile.write(data)
                return
        return super().do_GET()

    def log_message(self, fmt, *args):
        pass

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), FastHandler)
    print(f'WHAI UE5 Test Server listening on http://0.0.0.0:{PORT}/ (gzip enabled)', flush=True)
    srv.serve_forever()
