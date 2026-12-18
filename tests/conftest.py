"""An in-process Chat Completions endpoint. Model tests use only synthetic inputs."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent


@pytest.fixture(autouse=True)
def settle_closed_panels(request):
    # pytest-qt schedules deleteLater after a test. Drain those events before
    # the next test borrows QScreen wrappers, including live desktop tests.
    if "qapp" in request.fixturenames:
        request.getfixturevalue("qapp").sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture
def server():
    state = SimpleNamespace(
        requests=[], wire=[], status=200, headers={}, parts=[], release=threading.Event()
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.respond(None)

        def do_POST(self):
            self.respond(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

        def respond(self, request):
            state.wire.append((self.command, self.headers))
            state.requests.append((self.path, self.headers.get("Authorization"), request))
            parts = state.parts
            self.send_response(state.status)
            for name, value in state.headers.items():
                self.send_header(name, value)
            self.end_headers()
            try:
                for part in parts:
                    if part is None:
                        state.release.wait(5)
                    else:
                        self.wfile.write(part)
                        self.wfile.flush()
            except OSError:
                pass  # Deliberate client-side cancellation.

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        state.address = f"http://127.0.0.1:{http.server_port}"
        thread = threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield state
        finally:
            state.release.set()
            http.shutdown()
            thread.join()
