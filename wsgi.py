"""Run the ERP on a web host (PythonAnywhere or any WSGI host).
PythonAnywhere WSGI file needs only:
    import sys; sys.path.insert(0, '/home/YOUR_USERNAME/erp')
    from wsgi import application
"""
import io, os
from http import HTTPStatus
os.environ.setdefault("ERP_SECURE_COOKIE", "1")       # hosted sites use https
os.environ.setdefault("ERP_WAL", "0")                 # network disks on web hosts: plain journal is safer
import server

class _Headers:
    def __init__(self, d): self._d = {k.lower(): v for k, v in d.items()}
    def get(self, k, default=None): return self._d.get(k.lower(), default)
    def __getitem__(self, k): return self._d.get(k.lower())

class _Req(server.H):
    def __init__(self, environ):
        q = environ.get("QUERY_STRING", "")
        self.path = (environ.get("PATH_INFO") or "/") + ("?" + q if q else "")
        h = {k[5:].replace("_", "-"): v for k, v in environ.items() if k.startswith("HTTP_")}
        if environ.get("CONTENT_TYPE"): h["Content-Type"] = environ["CONTENT_TYPE"]
        if environ.get("CONTENT_LENGTH"): h["Content-Length"] = environ["CONTENT_LENGTH"]
        self.headers = _Headers(h)
        n = int(h.get("Content-Length") or 0)
        self.rfile = io.BytesIO(environ["wsgi.input"].read(n) if n else b"")
        self.wfile = io.BytesIO(); self.status = 500; self.out_headers = []
    def send_response(self, code, message=None): self.status = code
    def send_header(self, k, v): self.out_headers.append((k, str(v)))
    def end_headers(self): pass

def application(environ, start_response):
    r = _Req(environ)
    r.handle_any(environ.get("REQUEST_METHOD", "GET").upper())
    try: phrase = HTTPStatus(r.status).phrase
    except ValueError: phrase = "OK"
    start_response(f"{r.status} {phrase}", r.out_headers)
    return [r.wfile.getvalue()]
