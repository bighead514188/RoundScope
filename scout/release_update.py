"""Fetch and stage a verified release. Never run it or touch the current installation."""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
import re
import ssl
import stat
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

_REPO = "bighead514188/RoundScope"
_RELEASES = f"https://github.com/{_REPO}/releases"
_API = f"https://api.github.com/repos/{_REPO}/releases/latest"
_TARGETS = ("windows-x64", "macos-arm64", "macos-x86_64")
_NUMBER = r"(?:0|[1-9][0-9]*)"
_MAX_ASSET = 512 * 1024 * 1024
_MAX_EXPANDED = 768 * 1024 * 1024
_CHUNK = 256 * 1024


def _number(tag):
    if not isinstance(tag, str) or len(tag) > 64 or not re.fullmatch(rf"v?{_NUMBER}\.{_NUMBER}(\.{_NUMBER})?", tag):
        raise ValueError("Invalid release version")
    parts = tag.removeprefix("v").split(".")
    return tuple(map(int, parts)) + ((0,) if len(parts) == 2 else ())


def _asset_name(tag, target):
    if target not in _TARGETS:
        raise ValueError("Unsupported release platform")
    if target == "windows-x64":
        return "RoundScope.exe"
    return f"RoundScope-{tag.removeprefix('v')}-macOS-{target.removeprefix('macos-')}.zip"


@dataclass(frozen=True)
class Release:
    tag: str
    target: str
    size: int
    sha256: str

    def __post_init__(self):
        _number(self.tag)
        if (self.target not in _TARGETS or type(self.size) is not int or not 0 < self.size <= _MAX_ASSET
                or not isinstance(self.sha256, str) or not re.fullmatch("[0-9a-f]{64}", self.sha256)):
            raise ValueError("Invalid release asset")

    @property
    def version(self):
        return self.tag.removeprefix("v")

    @property
    def name(self):
        return _asset_name(self.tag, self.target)

    @property
    def url(self):
        return f"{_RELEASES}/download/{self.tag}/{self.name}"


def _check(deadline, cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Update cancelled")
    if monotonic() >= deadline:
        raise TimeoutError("Update timed out")


@contextmanager
def _response(url, deadline, cancel=None):
    # End-to-end HTTPS only. Never forward GitHub credentials or follow arbitrary redirects.
    context = ssl.create_default_context()
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    headers = {"User-Agent": "RoundScope-Desktop", "Accept-Encoding": "identity"}
    if url == _API:
        headers["Accept"] = "application/vnd.github+json"
    for hop in range(2):
        _check(deadline, cancel)
        target = urlsplit(url)
        if hop and (target.scheme != "https" or target.fragment
                    or target.netloc not in ("release-assets.githubusercontent.com", "objects.githubusercontent.com")
                    or not re.fullmatch(r"/github-production-release-asset/1512759191/[a-zA-Z0-9-]+", target.path)):
            raise ValueError("Unexpected GitHub asset redirect")
        proxy = urlsplit(getproxies().get("https", ""))
        if proxy.scheme == "http" and proxy.hostname and not proxy_bypass(target.hostname):
            conn = HTTPSConnection(proxy.hostname, proxy.port or 80, timeout=12, context=context)
            conn.set_tunnel(target.hostname, 443)
        else:
            conn = HTTPSConnection(target.netloc, timeout=12, context=context)
        try:
            conn.request("GET", target.path + ("?" + target.query if target.query else ""), headers=headers)
            with conn.getresponse() as response:
                if not hop and url != _API and response.status in (301, 302, 303, 307, 308):
                    url = response.getheader("Location", "")
                    continue
                if response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity":
                    raise OSError("Unexpected GitHub response")
                yield response
                return
        except (OSError, HTTPException) as error:
            if cancel is not None and cancel.is_set():
                raise InterruptedError("Update cancelled") from error
            raise
        finally:
            conn.close()


def _blocks(response, limit, deadline, cancel=None):
    received = 0
    while True:
        _check(deadline, cancel)
        block = response.read1(min(_CHUNK, limit - received + 1))
        _check(deadline, cancel)
        if not block:
            return
        received += len(block)
        if received > limit:
            raise ValueError("Release response exceeds limit")
        yield block


def latest(current: str, target: str) -> Release | None:
    installed = _number(current)
    if target not in _TARGETS:
        raise ValueError("Unsupported release platform")
    deadline = monotonic() + 20
    with _response(_API, deadline) as response:
        info = json.loads(b"".join(_blocks(response, 1024 * 1024, deadline)))
    if not isinstance(info, dict) or info.get("draft") is not False or info.get("prerelease") is not False:
        raise ValueError("Expected a published stable release")
    tag = info.get("tag_name")
    version = _number(tag)
    if info.get("html_url") != f"{_RELEASES}/tag/{tag}":
        raise ValueError("Unexpected release origin")
    if version <= installed:
        return None
    name = _asset_name(tag, target)
    assets = info.get("assets")
    if not isinstance(assets, list) or not all(isinstance(a, dict) for a in assets):
        raise ValueError("Invalid GitHub assets")
    matches = [a for a in assets if a.get("name") == name]
    if len(matches) != 1 or matches[0].get("state") != "uploaded":
        raise ValueError("Missing or ambiguous release asset")
    asset = matches[0]
    digest = asset.get("digest")
    if not isinstance(digest, str) or not digest.startswith("sha256:"):
        raise ValueError("Missing GitHub SHA-256 digest")
    release = Release(tag, target, asset.get("size"), digest[7:])
    if asset.get("browser_download_url") != release.url:
        raise ValueError("Unexpected asset URL")
    return release


def _extract(archive, deadline, cancel):
    base = archive.parent / "RoundScope.app"
    prefix = "RoundScope/RoundScope.app/"
    main = "Contents/MacOS/RoundScope"
    seen = set()
    found_main = False
    expanded = 0
    with ZipFile(archive) as bundle:
        if len(bundle.infolist()) > 4096:
            raise ValueError("Too many archive entries")
        for item in bundle.infolist():
            _check(deadline, cancel)
            name = item.orig_filename
            mode = item.external_attr >> 16
            if (name != item.filename or "\\" in name or ":" in name or not name.isprintable()
                    or any(p in ("", ".", "..") for p in name.removesuffix("/").split("/"))
                    or stat.S_IFMT(mode) not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)):
                raise ValueError("Unsafe archive member")
            if not name.startswith(prefix) or item.is_dir():
                continue
            rel = name.removeprefix(prefix)
            key = normalize("NFD", rel).casefold()
            expanded += item.file_size
            if (key in seen or expanded > _MAX_EXPANDED or item.flag_bits & 1
                    or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise ValueError("Invalid app archive")
            seen.add(key)
            executable = bool(mode & stat.S_IXUSR)
            if rel == main:
                if not (executable and item.file_size):
                    raise ValueError("Missing executable permissions")
                found_main = True
            output = base / rel
            output.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item) as source, output.open("xb") as out:
                while block := source.read(_CHUNK):
                    _check(deadline, cancel)
                    out.write(block)
                if out.tell() != item.file_size:
                    raise ValueError("Incomplete archive member")
            output.chmod(0o755 if executable else 0o644)
    if not found_main:
        raise ValueError("Missing app executable")
    return base


def stage(release: Release, destination: Path, progress: Callable[[int, int], None], cancel: Event) -> Path:
    """Return a verified EXE or app bundle in an existing, private empty directory."""
    deadline = monotonic() + 600
    _check(deadline, cancel)
    if (type(release) is not Release or destination.is_symlink() or destination.is_junction()
            or not destination.is_dir() or any(destination.iterdir())):
        raise ValueError("Invalid release or staging directory")
    with TemporaryDirectory(dir=destination) as work:
        asset = Path(work) / release.name
        digest = sha256()
        with _response(release.url, deadline, cancel) as response, asset.open("xb") as output:
            length = response.getheader("Content-Length")
            if length is not None and length != str(release.size):
                raise ValueError("Incorrect asset length")
            for block in _blocks(response, release.size, deadline, cancel):
                digest.update(block)
                output.write(block)
                progress(output.tell(), release.size)
            if output.tell() != release.size or digest.hexdigest() != release.sha256:
                raise ValueError("Release integrity check failed")
        if release.target != "windows-x64":
            asset = _extract(asset, deadline, cancel)
        _check(deadline, cancel)
        return asset.rename(destination / asset.name)
