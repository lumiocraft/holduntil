# Changelog

## 0.1.0

- Wait for `host:port`, `tcp://host:port`, `http(s)://` URLs (status codes or classes, optional body text), `file:PATH`, `nofile:PATH` and `dns:HOST`.
- Several targets at once, all (default) or `--any`.
- `--timeout`, `--interval`, `--probe-timeout`, `--json`, `-q`.
- Run a command after `--` once everything is ready. Its exit code is returned. It does not run on timeout.
- Exit codes: 0 ready, 1 timed out, 2 usage error.
