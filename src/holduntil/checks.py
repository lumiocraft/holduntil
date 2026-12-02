"""One check per target kind. Each returns (ready, detail). Never raises for a normal failure."""
import os
import socket
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class TargetError(ValueError):
    """The target string itself is wrong (a usage error, not 'not ready yet')."""


class Target:
    def __init__(self, raw, kind, **kw):
        self.raw, self.kind = raw, kind
        self.__dict__.update(kw)


def parse_status(spec):
    """'200', '200,204', '2xx', '2xx,404' -> list of ints and 'Nxx' class digits."""
    out = []
    for part in spec.split(","):
        part = part.strip().lower()
        if len(part) == 3 and part[0] in "12345" and part[1:] == "xx":
            out.append(part[0])
        elif part.isdigit() and 100 <= int(part) <= 599:
            out.append(int(part))
        else:
            raise TargetError(f"bad --status value {part!r}. Use codes like 200 or classes like 2xx")
    return out


def status_ok(code, wanted):
    return any((w == str(code)[0]) if isinstance(w, str) else w == code for w in wanted)


def parse_target(raw):
    low = raw.lower()
    if low.startswith(("http://", "https://")):
        if not urlsplit(raw).hostname:
            raise TargetError(f"no host in {raw!r}")
        return Target(raw, "http", url=raw)
    if low.startswith("file:"):
        p = raw[5:]
        if p.startswith("//"):
            p = p[2:]
        if not p:
            raise TargetError("file: needs a path, for example file:build/done.flag")
        return Target(raw, "file", path=p, gone=False)
    if low.startswith("nofile:"):
        p = raw[7:]
        if not p:
            raise TargetError("nofile: needs a path")
        return Target(raw, "file", path=p, gone=True)
    if low.startswith("dns:"):
        h = raw[4:]
        if not h:
            raise TargetError("dns: needs a host name")
        return Target(raw, "dns", host=h)
    spec = raw[6:] if low.startswith("tcp://") else raw
    host, sep, port = spec.rpartition(":")
    if not sep or not host:
        raise TargetError(
            f"cannot read {raw!r}. Use host:port, tcp://host:port, http(s)://..., file:PATH, nofile:PATH or dns:HOST")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise TargetError(f"bad port in {raw!r}. Ports are 1 to 65535")
    return Target(raw, "tcp", host=host, port=int(port))


def check(t, opts):
    try:
        return CHECKS[t.kind](t, opts)
    except OSError as e:
        return False, f"{type(e).__name__}: {e}".strip()


def _tcp(t, opts):
    with socket.create_connection((t.host, t.port), timeout=opts["probe_timeout"]):
        return True, "connected"


def _http(t, opts):
    ctx = None
    if opts.get("insecure"):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    handlers = [urllib.request.HTTPSHandler(context=ctx)]
    if not opts.get("follow"):
        handlers.append(NoRedirect())
    op = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(t.url, method="GET", headers={"User-Agent": "holduntil"})
    try:
        with op.open(req, timeout=opts["probe_timeout"]) as r:
            code = r.status
            body = r.read(65536).decode("utf-8", "replace") if opts.get("contains") else ""
    except urllib.error.HTTPError as e:
        code, body = e.code, ""
    except urllib.error.URLError as e:
        return False, f"{e.reason}"
    if not status_ok(code, opts["status"]):
        return False, f"HTTP {code}"
    if opts.get("contains") and opts["contains"] not in body:
        return False, f"HTTP {code}, text not found yet"
    return True, f"HTTP {code}"


def _file(t, opts):
    exists = os.path.exists(t.path)
    if t.gone:
        return (not exists), ("gone" if not exists else "still exists")
    return exists, ("exists" if exists else "not there yet")


def _dns(t, opts):
    socket.getaddrinfo(t.host, None)
    return True, "resolves"


CHECKS = {"tcp": _tcp, "http": _http, "file": _file, "dns": _dns}
