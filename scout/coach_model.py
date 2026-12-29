"""Local inference and explicitly selected Chat Completions endpoints."""

from contextlib import contextmanager
from http.client import HTTPException, HTTPSConnection
from ipaddress import ip_address
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

import orjson


DEFAULT_MODEL = "Qwen3.5-9B"


class ModelFailure(Exception):
    """Only a public error code should cross the HTTP boundary."""


def _public_address(value):
    ip = ip_address(value)
    return (ip.is_global and not ip.is_multicast and not ip.is_reserved
            and not ip.is_loopback and not ip.is_link_local and not ip.is_unspecified
            and not getattr(ip, "ipv4_mapped", None) and not getattr(ip, "sixtofour", None))


def _custom_post(url, body, headers, deadline):
    """Resolve once, connect only to a screened address, and verify TLS for the original host."""
    target = urlsplit(url)
    port = target.port or 443
    records = socket.getaddrinfo(target.hostname, port, type=socket.SOCK_STREAM)
    if not records or any(not _public_address(r[4][0]) for r in records):
        raise ModelFailure("address")
    context = ssl.create_default_context()
    conn = HTTPSConnection(target.hostname, port, context=context)
    try:
        for index, (family, kind, proto, _, sockaddr) in enumerate(records):
            raw = socket.socket(family, kind, proto)
            try:
                raw.settimeout(min(8, _remaining(deadline)))
                raw.connect(sockaddr)
                conn.sock = context.wrap_socket(raw, server_hostname=target.hostname)
                break
            except OSError:
                if index == len(records) - 1:
                    raise
            finally:
                raw.close()
        conn.sock.settimeout(_remaining(deadline))
        conn.request("POST", target.path, body, headers)
        with conn.getresponse() as response:
            if response.status != 200:
                raise ModelFailure(_http_error(response.status))
            return response.read(131073)
    finally:
        conn.close()


def _http_error(status):
    if status in (401, 403):
        return "auth"
    return "quota" if status == 429 else "upstream"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _remaining(deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ModelFailure("timeout")
    return remaining


class Model:
    """Use a managed, offline llama.cpp or an explicitly configured compatible endpoint."""

    def __init__(self, *, base="", name=DEFAULT_MODEL, key="", allow_remote=False, custom=False):
        root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RoundScope" / "Coach"
        self.binary = root / "llama-b13801" / "llama-server.exe"
        self.weights = root / (DEFAULT_MODEL + "-Q4_K_M.gguf")
        self.base = base.strip().rstrip("/").removesuffix("/chat/completions").rstrip("/")
        self.name = name.strip()
        self.key = key.strip()
        self.custom = custom
        self.host = ""
        self.local = True
        self.valid = not custom and not base
        if self.base:
            try:
                u = urlsplit(self.base)
                self.host = u.hostname or ""
                self.local = u.hostname in ("127.0.0.1", "localhost", "::1")
                self.valid = bool(
                    0 < len(self.name) <= 128 and self.name.isprintable()
                    and not any(c.isspace() for c in self.name)
                    and len(base.strip()) <= 512 and all("!" <= c <= "~" for c in self.base)
                    and u.hostname and not any(c in self.base for c in "?#\\")
                    and u.username is None and u.port != 0 and "%" not in u.netloc
                    and len(self.key) <= 2048 and all("!" <= c <= "~" for c in self.key)
                    and (not custom or (not self.local and self.key))
                    and (self.local and u.scheme in ("http", "https") or u.scheme == "https" and allow_remote)
                )
            except ValueError:
                self.valid = False
        self.http = build_opener(ProxyHandler({}), _NoRedirect())

    @classmethod
    def from_environment(cls):
        base = os.getenv("ROUNDSCOPE_COACH_URL", "").strip()
        if not base:
            return None
        return cls(base=base, name=os.getenv("ROUNDSCOPE_COACH_MODEL", ""),
                   key=os.getenv("ROUNDSCOPE_COACH_KEY", ""),
                   allow_remote=os.getenv("ROUNDSCOPE_COACH_ALLOW_REMOTE") == "1")

    @classmethod
    def from_api(cls, api):
        if (not isinstance(api, dict) or set(api) != {"base_url", "model", "key"}
                or not all(isinstance(v, str) for v in api.values())):
            raise ModelFailure("address")
        model = cls(base=api["base_url"], name=api["model"], key=api["key"],
                    allow_remote=True, custom=True)
        if not model.valid or model.key in model.name or model.key in model.base:
            raise ModelFailure("address")
        return model

    def status(self):
        ready = self.valid and (bool(self.base) or self.binary.is_file() and self.weights.is_file())
        return dict(ready=ready, local=self.local, model=self.name)

    @contextmanager
    def session(self, deadline):
        if not self.status()["ready"]:
            raise ModelFailure("setup")
        if self.base:
            yield self.base, self.key
            return
        # One local model per uncached review. Release VRAM even on malformed output.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        key = secrets.token_hex(32)
        args = [str(self.binary), "--model", str(self.weights), "--alias", self.name,
                "--host", "127.0.0.1", "--port", str(port), "--offline", "--no-webui",
                "--ctx-size", "8192", "--parallel", "1", "--no-warmup", "--n-gpu-layers", "auto",
                "--reasoning", "on", "--reasoning-budget", "850"]
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("LLAMA_", "ROUNDSCOPE_", "GGML_"))}
        env["LLAMA_API_KEY"] = key
        try:
            process = subprocess.Popen(args, cwd=self.binary.parent, env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            raise ModelFailure("startup") from None
        try:
            start_by = min(deadline, monotonic() + 55)
            while process.poll() is None and monotonic() < start_by:
                try:
                    req = Request(base + "/health", headers={"Authorization": "Bearer " + key})
                    with self.http.open(req, timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    pass  # llama.cpp returns 503 while loading the weights.
                sleep(0.25)
            else:
                raise ModelFailure("startup")
            yield base + "/v1", key
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    def test(self):
        deadline = monotonic() + 55
        try:
            with self.session(deadline) as session:
                answer = self.complete(session, [{"role": "user", "content": 'Return only this JSON: {"ok":true}'}],
                                       None, deadline)
        except ModelFailure as exc:
            if exc.args == ("invalid",):
                raise ModelFailure("test") from None
            raise
        if not isinstance(answer, dict) or answer.get("ok") is not True:
            raise ModelFailure("test")

    def complete(self, session, messages, schema, deadline):
        base, key = session
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        data = dict(model=self.name, messages=messages, stream=False,
                    response_format={"type": "json_object"})
        data["max_completion_tokens" if self.host == "api.openai.com" else "max_tokens"] = (
            1280 if schema is None else 1800)
        if not self.base:
            data["temperature"] = 0.25
            data["response_format"]["schema"] = schema
        elif not self.local:
            data["store"] = False
        url = base + "/chat/completions"
        body = orjson.dumps(data)
        try:
            if self.custom:
                raw = _custom_post(url, body, headers, deadline)
            else:
                req = Request(url, data=body, headers=headers)
                with self.http.open(req, timeout=_remaining(deadline)) as response:
                    raw = response.read(131073)
            if len(raw) > 131072:
                raise ModelFailure("invalid")
            choice = orjson.loads(raw)["choices"][0]
            if choice.get("finish_reason") not in ("stop", None):
                raise ModelFailure("invalid")
            content = choice["message"]["content"]
            if not isinstance(content, str) or (key and key in content):
                raise ModelFailure("invalid")
            answer = orjson.loads(content)
            if key and orjson.dumps(key)[1:-1] in orjson.dumps(answer):
                raise ModelFailure("invalid")
            return answer
        except HTTPError as exc:
            exc.close()
            raise ModelFailure(_http_error(exc.code)) from None
        except TimeoutError:
            raise ModelFailure("timeout") from None
        except URLError as exc:
            raise ModelFailure("timeout" if isinstance(exc.reason, TimeoutError) else "upstream") from None
        except (OSError, HTTPException):
            raise ModelFailure("upstream") from None
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            raise ModelFailure("invalid") from None
