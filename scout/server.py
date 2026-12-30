"""RoundScope read-only HTTP service."""

import argparse
import base64
import gzip
import hashlib
import logging
import os
import secrets
import sys
import threading
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import orjson

from .prep import prepare
from .routes import evaluate, routes
from .clips import clips
from .counter import counter
from .exposure import exposure
from .sniper import sniper
from .atlas import atlas
from .coach import Coach, ERRORS, ModelFailure

ROOT = Path(__file__).resolve().parents[1]
JSON = "application/json"
LOOPBACK = ("localhost", "127.0.0.1", "::1")
COACH_BODY_LIMIT = 8192
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript",
         ".mjs": "text/javascript", ".css": "text/css", ".woff2": "font/woff2",
         ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
         ".jpeg": "image/jpeg", ".webp": "image/webp", ".ico": "image/x-icon",
         ".avif": "image/avif", ".gif": "image/gif"}
SECURITY = [
    ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
     "media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
]


def accepts_gzip(header):
    for coding in header.lower().split(","):
        name, _, quality = coding.strip().partition(";")
        if name.strip() == "gzip":
            try:
                return not quality or float(quality.strip().removeprefix("q=")) > 0
            except ValueError:
                return False
    return False


def static_file(web, path):
    name = "index.html" if path == "/" else path[1:]
    if (not path.startswith("/") or any(c in name for c in "\\:\0")
            or any(not part or part.startswith(".") for part in name.split("/"))):
        raise KeyError(path)
    file = (web / name).resolve()
    if not file.is_relative_to(web) or file.suffix not in TYPES or not file.is_file():
        raise KeyError(path)
    return file.read_bytes(), TYPES[file.suffix]


def _custom_allowed(env):
    """Only a direct connection to a loopback-bound app can supply a destination."""
    try:
        host = urlsplit("//" + env.get("HTTP_HOST", "")).hostname
    except ValueError:
        return False
    return (host in LOOPBACK and env.get("REMOTE_ADDR") in LOOPBACK
            and not any(k == "HTTP_FORWARDED" or k.startswith("HTTP_X_FORWARDED_") for k in env))


def _coach_request(coach, payload, test, custom, *, pregame=False):
    if not isinstance(payload, dict) or payload.get("lang") not in ("zh", "en"):
        raise ValueError
    provider = payload.get("provider", "local")
    fields = {"lang"} if test else {"scope", "lang"}
    if not test and not pregame:
        fields.add("rid")
    if pregame and not isinstance(payload.get("scope"), dict):
        raise ValueError
    if provider == "local":
        if test or set(payload) != fields:
            raise ValueError
        if pregame:
            return coach.counterplay(payload["scope"], payload["lang"])
        return coach.analyze(payload["rid"], payload["scope"], payload["lang"])
    if provider not in ("custom", "configured"):
        raise ValueError
    if payload.get("consent") is not True:
        raise ModelFailure("consent")
    if provider == "custom":
        if not custom:
            raise ModelFailure("address")
        fields.add("api")
    if set(payload) != fields | {"provider", "consent"}:
        raise ValueError
    if test:
        return coach.test(provider, payload.get("api"))
    if pregame:
        return coach.counterplay(payload["scope"], payload["lang"], provider=provider, api=payload.get("api"))
    return coach.analyze(payload["rid"], payload["scope"], payload["lang"],
                         provider=provider, api=payload.get("api"))


def create_app(scout, web=ROOT / "web", password="", limit=4, coach=None, *, desktop_api=False):
    web = web.resolve()
    coach = coach or Coach(scout)
    slots = threading.BoundedSemaphore(limit)
    auth = b"Basic " + base64.b64encode(("scout:" + password).encode())

    scouting = {
        "/api/prep": prepare,
        "/api/atlas": atlas,
        "/api/sniper": sniper,
        "/api/exposure": exposure,
        "/api/counter": counter,
        "/api/clips": clips,
        "/api/routes": routes,
    }

    def dispatch(path, query):
        if not path.startswith("/api/"):
            return static_file(web, path)
        if path == "/api/health":
            result = {"status": "ok"}
        elif path == "/api/catalog":
            result = scout.catalog()
        elif path in scouting:
            result = scouting[path](scout, query)
        elif path == "/api/report":
            result = scout.report(query)
        elif path == "/api/replay":
            if not query.get("rid"):
                raise ValueError("rid required")
            result = scout.replay(query["rid"])
        else:
            raise KeyError(path)
        return orjson.dumps(result, option=orjson.OPT_NON_STR_KEYS), JSON

    def app(env, start_response):
        method = env["REQUEST_METHOD"]
        path = env["PATH_INFO"]

        def respond(status, body, mime=JSON, extra=()):
            headers = [*SECURITY, *extra]
            if status == 200 and method != "POST" and path != "/api/coach/status":
                headers.append(("Vary", "Accept-Encoding"))
                if (len(body) >= 1024 and not mime.startswith(("font/", "image/"))
                        and accepts_gzip(env.get("HTTP_ACCEPT_ENCODING", ""))):
                    body = gzip.compress(body, compresslevel=4, mtime=0)
                    headers.append(("Content-Encoding", "gzip"))
                etag = '"' + hashlib.sha256(body).hexdigest() + '"'
                headers += [("ETag", etag), ("Cache-Control", "private, no-cache")]
                if env.get("HTTP_IF_NONE_MATCH") == etag:
                    status = 304
            else:
                headers.append(("Cache-Control", "no-store"))
            if status != 304:
                headers += [("Content-Type", mime), ("Content-Length", str(len(body)))]
            start_response(f"{status} {HTTPStatus(status).phrase}", headers)
            return [] if method == "HEAD" or status == 304 else [body]

        def error(status, message, extra=()):
            return respond(status, orjson.dumps({"error": message}), extra=extra)

        if password:
            if not secrets.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), auth):
                return error(401, "Authentication required",
                             [("WWW-Authenticate", 'Basic realm="RoundScope", charset="UTF-8"')])
        else:
            try:
                host = urlsplit("//" + env.get("HTTP_HOST", "")).hostname
            except ValueError:
                host = None
            if host not in LOOPBACK:
                return error(403, "Invalid host")
        navigation = path == "/" and env.get("HTTP_SEC_FETCH_MODE") == "navigate"
        if not navigation and env.get("HTTP_SEC_FETCH_SITE") in ("cross-site", "same-site"):
            return error(403, "Cross-origin request")
        route_check = path == "/api/routes/evaluate"
        if route_check or path in ("/api/coach", "/api/coach/test", "/api/coach/counter"):
            invalid = "Invalid route request" if route_check else "Invalid coach request"
            if method != "POST":
                return error(405, "POST required", [("Allow", "POST")])
            if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != JSON:
                return error(415, "JSON required")
            if env.get("HTTP_ORIGIN") and env["HTTP_ORIGIN"] not in (
                "http://" + env.get("HTTP_HOST", ""), "https://" + env.get("HTTP_HOST", "")
            ):
                return error(403, "Invalid origin")
            try:
                size = int(env.get("CONTENT_LENGTH") or 0)
                if not 0 < size <= COACH_BODY_LIMIT or env.get("QUERY_STRING"):
                    return error(400, invalid)
                payload = orjson.loads(env["wsgi.input"].read(size))
                if route_check:
                    if (not isinstance(payload, dict) or set(payload) != {"scope", "paths", "radius"}
                            or not isinstance(payload["scope"], dict)):
                        raise ValueError
                    if not slots.acquire(blocking=False):
                        return error(503, "Busy", [("Retry-After", "1")])
                    try:
                        report = evaluate(scout, payload["scope"], payload["paths"], payload["radius"])
                        return respond(200, orjson.dumps(report))
                    finally:
                        slots.release()
                report = _coach_request(coach, payload, path.endswith("/test"),
                                        desktop_api and _custom_allowed(env), pregame=path.endswith("/counter"))
                return respond(200, orjson.dumps(report))
            except ModelFailure as exc:
                code = exc.args[0]
                status, zh, en = ERRORS[code]
                message = zh if payload["lang"] == "zh" else en
                return respond(status, orjson.dumps({"error": message, "code": code}))
            except KeyError:
                return error(404, "Unknown round")
            except ValueError:
                return error(400, invalid)
            except Exception:
                logging.error("Analysis request failed")
                return error(500, "Internal server error")
        if method not in ("GET", "HEAD"):
            return error(405, "Read only", [("Allow", "GET, HEAD")])
        if path == "/api/coach/status":
            return respond(200, orjson.dumps(coach.status(desktop_api and _custom_allowed(env))))
        limited = path in ("/api/catalog", "/api/report", "/api/replay") or path in scouting
        if limited and not slots.acquire(blocking=False):
            return error(503, "Busy", [("Retry-After", "1")])
        try:
            pairs = parse_qsl(env.get("QUERY_STRING", ""), keep_blank_values=True,
                              max_num_fields=64, errors="strict")
            if len(dict(pairs)) != len(pairs):
                raise ValueError("Duplicate parameter")
            body, mime = dispatch(path, dict(pairs))
            return respond(200, body, mime)
        except KeyError:
            return error(404, "Not found")
        except ValueError as exc:
            return error(400, str(exc))
        except Exception:
            logging.exception("RoundScope request failed")
            return error(500, "Internal server error")
        finally:
            if limited:
                slots.release()

    return app


def main(desktop=False):
    from .desktop_update import directory as desktop_directory
    directory = desktop_directory() if desktop else ROOT / "build"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=directory / "arena.duckdb")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--browser", action=argparse.BooleanOptionalAction, default=desktop)
    args = parser.parse_args()
    password = os.getenv("ROUNDSCOPE_PASSWORD", "")
    if args.host == "localhost":
        args.host = "127.0.0.1"
    if args.host not in ("127.0.0.1", "::1") and not password.strip():
        parser.error("Set ROUNDSCOPE_PASSWORD before binding a non-local address")
    if not args.db.is_file():
        parser.error(f"Database not found: {args.db}")
    from waitress import create_server
    from .service import Scout

    url = f"http://127.0.0.1:{args.port}/"
    browse = args.browser and args.host == "127.0.0.1"
    if browse:
        import webbrowser
        from urllib.request import build_opener, ProxyHandler
        if not password and args.db == directory / "arena.duckdb":
            try:
                with build_opener(ProxyHandler({})).open(url + "mark.svg", timeout=1) as other:
                    if other.read(8192) == (ROOT / "web" / "mark.svg").read_bytes():
                        webbrowser.open(url)
                        return
            except OSError:
                pass
    print(f"RoundScope 2.0   |   Loading {args.db.name} ...", flush=True)
    scout = Scout(args.db)
    try:
        app = create_app(scout, password=password, desktop_api=args.host in LOOPBACK)
        server = create_server(app, host=args.host, port=args.port,
                               threads=8, connection_limit=64, channel_timeout=195,
                               max_request_header_size=16384, max_request_body_size=COACH_BODY_LIMIT)
        print(f"Ready   |   {len(scout.teams)} teams   |   {scout.info['stats']['rounds']} rounds", flush=True)
        if args.host == "127.0.0.1":
            print(f"Open {url}   |   Ctrl+C to stop", flush=True)
        if browse:
            webbrowser.open(url)
        server.run()
    finally:
        scout.close()


if __name__ == "__main__":
    main()
