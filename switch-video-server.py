#!/usr/bin/env python3
"""Small LAN video server for NXMP/Switch media playback."""

from __future__ import annotations

import argparse
import html
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit


CHUNK_SIZE = 1024 * 1024


class VideoHandler(BaseHTTPRequestHandler):
    root: Path

    server_version = "SwitchVideoHTTP/1.0"

    def do_HEAD(self) -> None:
        self._serve(send_body=False)

    def do_GET(self) -> None:
        self._serve(send_body=True)

    def log_message(self, fmt: str, *args: object) -> None:
        print("%s - - [%s] %s" % (self.client_address[0], self.log_date_time_string(), fmt % args))

    def _serve(self, send_body: bool) -> None:
        target = self._target_path()
        if target is None or not target.exists():
            self.send_error(404, "Not found")
            return
        if target.is_dir():
            self._serve_directory(target, send_body)
            return
        if target.is_file():
            self._serve_file(target, send_body)
            return
        self.send_error(403, "Unsupported path")

    def _target_path(self) -> Path | None:
        raw_path = unquote(urlsplit(self.path).path)
        parts = PurePosixPath(raw_path).parts
        clean_parts: list[str] = []
        for part in parts:
            if part in ("", "/"):
                continue
            if part in (".", ".."):
                return None
            clean_parts.append(part)
        return self.root.joinpath(*clean_parts)

    def _serve_directory(self, directory: Path, send_body: bool) -> None:
        rel_title = "/" + directory.relative_to(self.root).as_posix() if directory != self.root else "/"
        rows: list[str] = []
        if directory != self.root:
            rows.append('<li><a href="../">../</a></li>')

        for child in sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            suffix = "/" if child.is_dir() else ""
            href = quote(child.name) + suffix
            label = html.escape(child.name) + suffix
            rows.append(f'<li><a href="{href}">{label}</a></li>')

        body = (
            "<!doctype html><html><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>Switch videos {html.escape(rel_title)}</title>"
            "<style>body{font-family:sans-serif;line-height:1.5;margin:24px}"
            "a{font-size:20px}.hint{color:#666}</style></head><body>"
            f"<h1>Switch videos {html.escape(rel_title)}</h1>"
            "<p class=\"hint\">Open a direct .mkv/.mp4 link in NXMP for best results.</p>"
            f"<ul>{''.join(rows)}</ul></body></html>"
        ).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def _serve_file(self, path: Path, send_body: bool) -> None:
        size = path.stat().st_size
        start, end = self._parse_range(size)
        status = 206 if start is not None else 200
        if start is None:
            start, end = 0, size - 1

        if start >= size or end < start:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        length = end - start + 1
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() == ".mkv":
            content_type = "video/x-matroska"

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        if not send_body:
            return

        with path.open("rb") as file_obj:
            file_obj.seek(start)
            remaining = length
            while remaining > 0:
                chunk = file_obj.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _parse_range(self, size: int) -> tuple[int | None, int | None]:
        header = self.headers.get("Range")
        if not header or not header.startswith("bytes="):
            return None, None
        spec = header.removeprefix("bytes=").split(",", 1)[0].strip()
        if "-" not in spec:
            return None, None
        start_s, end_s = spec.split("-", 1)
        try:
            if start_s == "":
                suffix = int(end_s)
                if suffix <= 0:
                    return None, None
                return max(0, size - suffix), size - 1
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
            return start, min(end, size - 1)
        except ValueError:
            return None, None


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve videos over HTTP with Range support.")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--directory", required=True)
    args = parser.parse_args()

    root = Path(args.directory).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")

    mimetypes.add_type("video/x-matroska", ".mkv")
    VideoHandler.root = root
    server = ThreadingHTTPServer((args.bind, args.port), VideoHandler)
    print(f"Serving {root} on http://{args.bind}:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
