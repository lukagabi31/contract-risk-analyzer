"""A small local web page: upload a contract, get the report. Standard library only.

    cra serve            # http://127.0.0.1:8765

It listens on localhost by default. Uploaded files are processed in memory and never written to disk.
"""

from __future__ import annotations

import html
from email import policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .engine import analyze
from .ingest import IngestError, read_bytes
from .report import to_html
from .segment import segment

MAX_UPLOAD = 10 * 1024 * 1024

FORM = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Contract risk analyzer</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:640px;margin:3rem auto;padding:0 1rem;color:#1d2330}
label{display:block;margin:1rem 0 .3rem;font-weight:600}input,select,button{font:inherit;padding:.45rem}
button{background:#1d4ed8;color:#fff;border:0;border-radius:6px;padding:.6rem 1.2rem;margin-top:1.2rem;cursor:pointer}
.note{background:#fff7e6;border-left:4px solid #e0a106;padding:.6rem .9rem;border-radius:4px;font-size:.92rem}
.err{background:#fdecea;border-left:4px solid #c0392b;padding:.6rem .9rem}</style></head><body>
<h1>Contract risk analyzer</h1>
<p>Upload a contract (PDF or text). The rules find risky clauses, rate them and explain them in plain language.</p>
<p class="note">Automated review, not legal advice. Runs on this computer; the file is not stored.</p>
{error}
<form method="post" action="/analyze" enctype="multipart/form-data">
<label for="f">Contract file (.pdf, .txt, .md)</label><input id="f" type="file" name="file" accept=".pdf,.txt,.md" required>
<label for="p">Your side in the contract (optional, e.g. Customer, Tenant, Contractor)</label>
<input id="p" name="party" placeholder="Customer">
<label for="l">Report language</label>
<select id="l" name="lang"><option value="en">English</option><option value="ka">ქართული</option></select>
<br><button type="submit">Analyze</button></form></body></html>"""


def parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[str | None, bytes]]:
    """Fields of a multipart/form-data body: name -> (filename, bytes)."""
    message = BytesParser(policy=policy.HTTP).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
    )
    fields: dict[str, tuple[str | None, bytes]] = {}
    if not message.is_multipart():
        return fields
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name:
            fields[name] = (part.get_filename(), part.get_payload(decode=True) or b"")
    return fields


class Handler(BaseHTTPRequestHandler):
    server_version = "cra/0.1"

    def _send(self, status: int, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _form(self, status: int = 200, error: str = "") -> None:
        box = f"<p class='err'>{html.escape(error)}</p>" if error else ""
        self._send(status, FORM.replace("{error}", box))

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path in ("/", "/index.html"):
            self._form()
        else:
            self._send(HTTPStatus.NOT_FOUND, "not found")

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        if self.path != "/analyze":
            self._send(HTTPStatus.NOT_FOUND, "not found")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_UPLOAD:
            self._form(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Upload a file up to 10 MB.")
            return
        fields = parse_multipart(self.headers.get("Content-Type", ""), self.rfile.read(length))
        filename, data = fields.get("file", (None, b""))
        if not data:
            self._form(HTTPStatus.BAD_REQUEST, "Choose a contract file first.")
            return
        party = (fields.get("party", (None, b""))[1].decode("utf-8", "replace").strip() or None)
        lang = fields.get("lang", (None, b"en"))[1].decode() if "lang" in fields else "en"
        lang = lang if lang in {"en", "ka"} else "en"
        try:
            doc = segment(read_bytes(data, filename or "upload"), filename or "upload")
        except IngestError as exc:
            self._form(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return
        self._send(HTTPStatus.OK, to_html(analyze(doc, party), lang))

    def log_message(self, fmt: str, *args) -> None:  # keep uploads' names out of the console
        pass


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = make_server(host, port)
    print(f"Contract risk analyzer on http://{host}:{server.server_port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
