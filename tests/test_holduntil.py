import http.server
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

from holduntil import cli
from holduntil.checks import TargetError, parse_status, parse_target, status_ok


class Clock:
    """Fake time so timeouts are instant and exact."""
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def run(argv, clock=None):
    clock = clock or Clock()
    out = io.StringIO()
    code = cli.main(argv, out=out, sleep=clock.sleep, now=clock.now)
    return code, out.getvalue()


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ok":
            body = b"service is READY now"
            self.send_response(200)
        elif self.path == "/redir":
            self.send_response(302); self.send_header("Location", "/ok"); body = b""
        elif self.path == "/starting":
            self.send_response(503); body = b"starting"
        else:
            self.send_response(404); body = b""
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Parse(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(parse_target("localhost:5432").kind, "tcp")
        self.assertEqual(parse_target("tcp://db:3306").port, 3306)
        self.assertEqual(parse_target("[::1]:80").host, "::1")
        self.assertEqual(parse_target("https://x.test/health").kind, "http")
        self.assertEqual(parse_target("file:out/done.flag").path, "out/done.flag")
        self.assertTrue(parse_target("nofile:lock").gone)
        self.assertEqual(parse_target("dns:example.test").kind, "dns")

    def test_windows_path_in_file_target(self):
        self.assertEqual(parse_target(r"file:C:\build\done.flag").path, r"C:\build\done.flag")

    def test_bad(self):
        for bad in ["localhost", "host:", ":80", "host:0", "host:70000", "host:abc", "file:", "nofile:", "dns:", "http://"]:
            with self.assertRaises(TargetError, msg=bad):
                parse_target(bad)

    def test_status(self):
        w = parse_status("200,2xx,404")
        self.assertTrue(status_ok(204, w) and status_ok(404, w) and not status_ok(503, w))
        for bad in ["", "abc", "99", "600", "6xx"]:
            with self.assertRaises(TargetError, msg=bad):
                parse_status(bad)


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_tcp_ready(self):
        code, out = run([f"127.0.0.1:{self.port}"])
        self.assertEqual(code, 0)
        self.assertIn("ready", out)

    def test_tcp_timeout_exact_with_fake_clock(self):
        clock = Clock()
        code, out = run([f"127.0.0.1:{free_port()}", "-t", "5", "-i", "1", "--probe-timeout", "0.5"], clock)
        self.assertEqual(code, 1)
        self.assertEqual(clock.t, 5)
        self.assertIn("Timed out after 5", out)

    def test_http_ok_and_text(self):
        self.assertEqual(run([self.base + "/ok", "--contains", "READY"])[0], 0)
        self.assertEqual(run([self.base + "/ok", "--contains", "NOPE", "-t", "2"])[0], 1)

    def test_http_503_not_ready_but_status_override(self):
        self.assertEqual(run([self.base + "/starting", "-t", "2"])[0], 1)
        self.assertEqual(run([self.base + "/starting", "--status", "503"])[0], 0)

    def test_http_404_not_ready(self):
        self.assertEqual(run([self.base + "/nope", "-t", "2"])[0], 1)

    def test_redirect_is_its_own_status_unless_follow(self):
        self.assertEqual(run([self.base + "/redir", "-t", "2"])[0], 1)
        self.assertEqual(run([self.base + "/redir", "--status", "302"])[0], 0)
        self.assertEqual(run([self.base + "/redir", "--follow"])[0], 0)

    def test_all_vs_any(self):
        dead = f"127.0.0.1:{free_port()}"
        live = f"127.0.0.1:{self.port}"
        self.assertEqual(run([live, dead, "-t", "2", "--probe-timeout", "0.5"])[0], 1)
        self.assertEqual(run([live, dead, "--any", "-t", "2", "--probe-timeout", "0.5"])[0], 0)

    def test_json_shape(self):
        dead = f"127.0.0.1:{free_port()}"
        code, out = run([f"127.0.0.1:{self.port}", dead, "--json", "-t", "2", "--probe-timeout", "0.5"])
        d = json.loads(out)
        self.assertEqual(code, 1)
        self.assertFalse(d["ready"])
        self.assertEqual(d["mode"], "all")
        self.assertTrue(d["targets"][0]["ready"])
        self.assertIsNotNone(d["targets"][0]["elapsed_s"])
        self.assertFalse(d["targets"][1]["ready"])
        self.assertGreaterEqual(d["targets"][1]["attempts"], 2)

    def test_quiet(self):
        code, out = run([f"127.0.0.1:{self.port}", "-q"])
        self.assertEqual((code, out), (0, ""))


class Files(unittest.TestCase):
    def test_file_appears_later(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "done.flag")
        clock = Clock()
        orig = clock.sleep
        def sleep(s):
            orig(s)
            if clock.t >= 3:
                open(p, "w").close()
        out = io.StringIO()
        code = cli.main([f"file:{p}", "-t", "10"], out=out, sleep=sleep, now=clock.now)
        self.assertEqual(code, 0)
        self.assertIn("ready", out.getvalue())

    def test_file_never_appears(self):
        d = tempfile.mkdtemp()
        self.assertEqual(run([f"file:{os.path.join(d, 'x')}", "-t", "3"])[0], 1)

    def test_nofile(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "lock")
        self.assertEqual(run([f"nofile:{p}"])[0], 0)
        open(p, "w").close()
        self.assertEqual(run([f"nofile:{p}", "-t", "2"])[0], 1)

    def test_dns(self):
        self.assertEqual(run(["dns:localhost"])[0], 0)


class Then(unittest.TestCase):
    def test_runs_command_and_returns_its_code(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, "f")
        open(f, "w").close()
        self.assertEqual(run([f"file:{f}", "--", sys.executable, "-c", "raise SystemExit(7)"])[0], 7)
        self.assertEqual(run([f"file:{f}", "--", sys.executable, "-c", "pass"])[0], 0)

    def test_command_not_run_on_timeout(self):
        d = tempfile.mkdtemp(); marker = os.path.join(d, "ran")
        code, _ = run([f"file:{os.path.join(d, 'never')}", "-t", "2", "--", sys.executable, "-c",
                       f"open({marker!r}, 'w').close()"])
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(marker))

    def test_missing_command(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, "f"); open(f, "w").close()
        self.assertEqual(run([f"file:{f}", "--", "definitely-not-a-program-xyz"])[0], 2)

    def test_empty_after_dashes(self):
        self.assertEqual(run(["localhost:1", "--"])[0], 2)


class Usage(unittest.TestCase):
    def test_bad_target_exit_2(self):
        self.assertEqual(run(["nonsense"])[0], 2)

    def test_bad_target_json(self):
        code, out = run(["nonsense", "--json"])
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out))

    def test_bad_numbers(self):
        self.assertEqual(run(["a:1", "-i", "0"])[0], 2)
        self.assertEqual(run(["a:1", "-t", "-1"])[0], 2)

    def test_no_args_is_usage_error(self):
        import contextlib
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run([])[0], 2)


if __name__ == "__main__":
    unittest.main()
