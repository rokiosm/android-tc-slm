"""Serve the local design-to-test-case workbench."""
import argparse
import csv
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import threading
from urllib.parse import urlsplit

from design import FIELDS, csv_rows, library, new_run, save, setup
from evidence import CODE


STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "application/javascript"),
    "/app.css": ("app.css", "text/css"),
}
POST_LIMITS = {"/api/design": 72 * 1024 * 1024, "/api/save": 20_000}
DEFAULT_DATA = Path.home() / ".local/share/android-tc-workbench"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port, data, base):
        self.data = data
        self.base = base
        self.analysis = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, body, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_body(status, body, "application/json; charset=utf-8")

    def error_response(self, status, message):
        self.json_response(status, {"error": message})

    def send_csv(self):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(FIELDS)
        for row in csv_rows(library(self.server.data)):
            writer.writerow(["'" + cell if cell.lstrip().startswith(("=", "+", "-", "@")) else cell for cell in row])
        self.send_body(HTTPStatus.OK, output.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8")

    def do_GET(self):
        if self.headers.get("Host") not in self.server.hosts:
            self.error_response(HTTPStatus.FORBIDDEN, "localhost에서만 열 수 있습니다.")
            return
        path = urlsplit(self.path).path
        if path in STATIC:
            filename, mime = STATIC[path]
            self.send_body(HTTPStatus.OK, (CODE / filename).read_bytes(), mime + "; charset=utf-8")
        elif path == "/api/cases":
            self.json_response(HTTPStatus.OK, {"cases": library(self.server.data)})
        elif path == "/api/cases.csv":
            self.send_csv()
        else:
            self.error_response(HTTPStatus.NOT_FOUND, "요청 경로를 찾을 수 없습니다.")

    def read_payload(self, limit):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("JSON 요청만 지원합니다.")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= limit:
            raise ValueError("요청 크기를 확인하세요.")
        self.connection.settimeout(25)
        data = self.rfile.read(size)
        if len(data) != size:
            raise ValueError("요청 데이터를 끝까지 받지 못했습니다.")
        try:
            payload = json.loads(data)
        except ValueError as error:
            raise ValueError("요청의 JSON 형식을 확인하세요.") from error
        if not isinstance(payload, dict):
            raise ValueError("요청 내용을 확인하세요.")
        return payload

    def do_POST(self):
        host = self.headers.get("Host")
        if host not in self.server.hosts or self.headers.get("Origin") != f"http://{host}":
            self.error_response(HTTPStatus.FORBIDDEN, "이 Mac에서 열린 페이지에서 다시 시도하세요.")
            return
        path = urlsplit(self.path).path
        if path not in POST_LIMITS:
            self.error_response(HTTPStatus.NOT_FOUND, "요청 경로를 찾을 수 없습니다.")
            return
        try:
            payload = self.read_payload(POST_LIMITS[path])
            if path == "/api/design":
                if not self.server.analysis.acquire(blocking=False):
                    self.error_response(HTTPStatus.CONFLICT, "다른 설계 자료를 분석 중입니다.")
                    return
                try:
                    result = new_run(self.server.data, payload, self.server.base)
                finally:
                    self.server.analysis.release()
            else:
                result = save(self.server.data, payload)
            self.json_response(HTTPStatus.OK, result)
        except ValueError as error:
            self.error_response(HTTPStatus.UNPROCESSABLE_ENTITY, str(error))
        except TimeoutError:
            self.error_response(HTTPStatus.REQUEST_TIMEOUT, "자료 전송 시간이 초과됐습니다.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8878)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--base", type=Path, help="Local Qwen3.5-2B model folder")
    args = parser.parse_args()
    if args.base and not (args.base / "config.json").is_file():
        parser.error("로컬 모델 경로에 config.json이 있어야 합니다.")
    os.umask(0o077)
    setup(args.data)
    with Server(args.port, args.data, args.base) as server:
        print(f"TC 워크벤치 http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
