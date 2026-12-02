# holduntil

[![CI](https://github.com/lumiocraft/holduntil/actions/workflows/ci.yml/badge.svg)](https://github.com/lumiocraft/holduntil/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-2ea44f) ![Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-555555)

Your tests start before the database is up. Your deploy script runs before the build finished writing its flag file. `wait-for-it.sh` fixes this on Linux, but it is a bash script, so it does not help in a Windows CI job or a PowerShell script.

`holduntil` waits until ports, URLs, files or DNS names are ready, then runs your command. It is one small Python tool with no dependencies, and it behaves the same on Windows, macOS and Linux.

```
holduntil db:5432 http://localhost:8080/health file:build/done.flag -t 60 -- npm test
```

![holduntil waiting on a port, a file and a DNS name, then running the command](docs/terminal.png)

![holduntil timing out on a port that never comes up, without running the command](docs/timeout.png)

Both screenshots are real runs on Linux: the first waits on a TCP port, a file and a DNS name, then runs the command; the second hits the 3 second timeout on a dead port and exits 1 without running it. Windows and macOS output is identical.

## Install

```
pip install holduntil-0.1.0-py3-none-any.whl
```

Download the wheel from the [latest release](../../releases/latest) (it also has the source archive and `SHA256SUMS` to check them). It is not on PyPI. Python 3.10 or newer.

## Targets

| Target | Ready when |
| --- | --- |
| `host:port` or `tcp://host:port` | A TCP connection succeeds. IPv6: `[::1]:80` |
| `http://...` or `https://...` | The response status matches `--status` (default any `2xx`) and, with `--contains TEXT`, the body has that text |
| `file:PATH` | The file or folder exists |
| `nofile:PATH` | It does not exist (waiting for a lock file to go away) |
| `dns:HOST` | The name resolves |

Several targets are waited for at the same time. By default all must be ready. `--any` stops at the first one.

## Options

```
-t, --timeout SECONDS   give up after this long (default 60, 0 = wait forever)
-i, --interval SECONDS  pause between tries (default 1)
    --probe-timeout S   limit for one try (default 3)
    --any               ready when any one target is ready
    --status 200,2xx    HTTP codes that count as ready, e.g. 200 or 2xx,404
    --contains TEXT     HTTP body must contain TEXT
    --follow            follow redirects (default: a 301 or 302 is its own status)
    --insecure          do not verify HTTPS certificates (local and test services only)
    --json              print one JSON object
-q, --quiet             print nothing, only set the exit code
-- COMMAND...           run this when everything is ready; its exit code is returned
```

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Everything is ready (and the command after `--` succeeded, if you gave one) |
| 1 | Timed out. The command after `--` is not run |
| 2 | Usage error: bad target, bad number, or the command could not start |

With `--` the exit code is the command's own, so `holduntil ... -- pytest` fails the job when the tests fail.

## JSON

```json
{
  "ready": true,
  "elapsed_s": 4.12,
  "timeout_s": 60.0,
  "mode": "all",
  "targets": [
    {"target": "db:5432", "kind": "tcp", "ready": true, "attempts": 3, "elapsed_s": 2.05, "detail": "connected"}
  ]
}
```

This is the shape (example values, not a capture). Errors are `{"error": "..."}` with exit code 2.

## Screenshots

SCREENSHOTS_PLACEHOLDER

## Honest limits

- It checks that something answers, not that it is healthy. A TCP port can accept connections before the app behind it is ready, so for web services prefer an HTTP health URL.
- `http` checks send a GET and read at most the first 64 KB when `--contains` is used.
- No authentication headers, no custom methods, no UDP, no Unix sockets.
- The tool polls. The first answer can come up to `--interval` seconds after a service is ready.
- It does not start or stop anything. The command after `--` is run directly, not through a shell, so shell syntax such as `&&` needs `sh -c "..."` or `cmd /c "..."`.
- Tested by unit tests (fake clock for timeouts, real local TCP and HTTP servers) and by a real demo on Windows, macOS and Linux GitHub runners. Not tested on IPv6-only networks, behind proxies, or with very long waits.

## Develop

`pip install -e .` and `python -m unittest discover -s tests -v`. See [CONTRIBUTING](CONTRIBUTING.md). MIT licensed.

---

Made by Lumiocraft - https://github.com/lumiocraft
