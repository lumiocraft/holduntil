import argparse
import json
import subprocess
import sys
import time

from . import __version__
from .checks import TargetError, check, parse_status, parse_target

DESC = """Wait until services and files are ready, then continue. Targets: host:port, tcp://host:port,
http(s)://URL, file:PATH, nofile:PATH, dns:HOST. Exit codes: 0 ready, 1 timed out, 2 usage error.
After -- you can give a command to run once everything is ready (its exit code is returned)."""


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="holduntil", description=DESC)
    ap.add_argument("targets", nargs="+", help="what to wait for")
    ap.add_argument("-t", "--timeout", type=float, default=60, help="give up after SECONDS (default 60, 0 = wait forever)")
    ap.add_argument("-i", "--interval", type=float, default=1, help="seconds between tries (default 1)")
    ap.add_argument("--any", action="store_true", help="succeed when any one target is ready")
    ap.add_argument("--status", default="2xx", help="HTTP status that counts as ready, e.g. 200 or 2xx,404 (default 2xx)")
    ap.add_argument("--contains", help="HTTP body must contain this text")
    ap.add_argument("--follow", action="store_true", help="follow HTTP redirects (default: a 3xx is its own status)")
    ap.add_argument("--insecure", action="store_true", help="do not verify HTTPS certificates")
    ap.add_argument("--probe-timeout", type=float, default=3, help="seconds for one try (default 3)")
    ap.add_argument("--json", action="store_true", help="print one JSON object")
    ap.add_argument("-q", "--quiet", action="store_true", help="print nothing, only set the exit code")
    ap.add_argument("--version", action="version", version=__version__)
    return ap.parse_args(argv)


def main(argv=None, out=None, sleep=time.sleep, now=time.monotonic):
    out = out or sys.stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = []
    if "--" in argv:
        i = argv.index("--")
        argv, cmd = argv[:i], argv[i + 1:]
        if not cmd:
            print("error: nothing after --", file=sys.stderr)
            return 2
    try:
        a = parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    try:
        targets = [parse_target(r) for r in a.targets]
        wanted = parse_status(a.status)
    except TargetError as e:
        if a.json:
            print(json.dumps({"error": str(e)}), file=out)
        else:
            print(f"error: {e}", file=sys.stderr)
        return 2
    if a.timeout < 0 or a.interval <= 0 or a.probe_timeout <= 0:
        print("error: --timeout must be 0 or more, --interval and --probe-timeout above 0", file=sys.stderr)
        return 2

    opts = {"status": wanted, "contains": a.contains, "follow": a.follow, "insecure": a.insecure,
            "probe_timeout": a.probe_timeout}
    start = now()
    state = {t.raw: {"target": t.raw, "kind": t.kind, "ready": False, "attempts": 0,
                     "elapsed_s": None, "detail": "not tried yet"} for t in targets}

    def say(msg):
        if not a.quiet and not a.json:
            print(msg, file=out, flush=True)

    ok = False
    while True:
        for t in targets:
            s = state[t.raw]
            if s["ready"]:
                continue
            s["attempts"] += 1
            ready, detail = check(t, opts)
            s["detail"] = detail
            if ready:
                s["ready"], s["elapsed_s"] = True, round(now() - start, 2)
                say(f"ready   {t.raw}  ({detail}, {s['elapsed_s']}s)")
        flags = [s["ready"] for s in state.values()]
        ok = any(flags) if a.any else all(flags)
        if ok:
            break
        if a.timeout and now() - start >= a.timeout:
            break
        sleep(a.interval)

    elapsed = round(now() - start, 2)
    if not ok:
        for s in state.values():
            if not s["ready"]:
                say(f"waiting {s['target']}  ({s['detail']}, {s['attempts']} tries)")
        say(f"Timed out after {elapsed}s.")
    elif len(targets) > 1 or a.any:
        say(f"All ready after {elapsed}s." if not a.any else f"One ready after {elapsed}s.")
    if a.json:
        print(json.dumps({"ready": ok, "elapsed_s": elapsed, "timeout_s": a.timeout, "mode": "any" if a.any else "all",
                          "targets": list(state.values())}, indent=2), file=out)
    if not ok:
        return 1
    if cmd:
        try:
            return subprocess.run(cmd).returncode
        except OSError as e:
            print(f"error: could not run {cmd[0]!r}: {e}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
