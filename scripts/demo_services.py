"""Fake services that come up one by one, so the demo has something real to wait for.
TCP listener after 2s, HTTP health endpoint after 3s (503 until 6s, then 200), ready.flag after 4s. Lives 90s."""
import http.server
import socket
import threading
import time

T0 = time.time()


def tcp():
    time.sleep(2)
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", 18765)); s.listen(5)
    while True:
        c, _ = s.accept(); c.close()


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        up = time.time() - T0 >= 6
        body = b'{"status":"ok"}' if up else b"starting"
        self.send_response(200 if up else 503)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


def http_srv():
    time.sleep(3)
    http.server.ThreadingHTTPServer(("127.0.0.1", 18766), H).serve_forever()


def flag():
    time.sleep(4)
    open("ready.flag", "w").close()


for f in (tcp, http_srv, flag):
    threading.Thread(target=f, daemon=True).start()
time.sleep(90)
