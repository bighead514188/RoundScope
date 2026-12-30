"""Publish only the checked package for an existing version tag. No build code runs here."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zipfile import ZipFile

from stamp_version import VERSION

MAC_MANIFEST = "SHA256SUMS-macOS.txt"


def number(tag):
    version = tag.removeprefix("v")
    if not re.fullmatch(VERSION, version):
        raise ValueError(f"Unsupported version tag: {tag!r}")
    return tuple(map(int, version.split("."))) + ((0,) if version.count(".") == 1 else ())


def checksums(folder, version):
    names = ["RoundScope.exe", f"RoundScope-{version}-Windows.zip", f"RoundScope-{version}-Source.zip"]
    sums = {name: sha256((folder / name).read_bytes()).hexdigest() for name in names}
    manifest = (folder / "SHA256SUMS.txt").read_bytes()
    if sorted(manifest.decode("ascii").splitlines()) != sorted(f"{h}  {name}" for name, h in sums.items()):
        raise ValueError("Release files do not match SHA256SUMS.txt")
    sums["SHA256SUMS.txt"] = sha256(manifest).hexdigest()
    return sums


def macos_checksums(folder, version, existing):
    sums = {}
    for arch in ("arm64", "x86_64"):
        name = f"RoundScope-{version}-macOS-{arch}.zip"
        if name in existing:
            # Rebuilding may produce different bytes. On a partial backfill keep
            # the checksum of the already published file, never replace it.
            asset = existing[name]
            digest = asset.get("digest") or ""
            if asset["state"] != "uploaded" or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError(f"Cannot verify existing asset {name}")
            sums[name] = digest.removeprefix("sha256:")
        else:
            sums[name] = sha256((folder / name).read_bytes()).hexdigest()
    manifest = "".join(f"{digest}  {name}\n" for name, digest in sums.items()).encode("ascii")
    (folder / MAC_MANIFEST).write_bytes(manifest)
    sums[MAC_MANIFEST] = sha256(manifest).hexdigest()
    return sums


def request(route, method="GET", payload=None):
    upload = isinstance(payload, Path)
    host = "uploads.github.com" if upload else "api.github.com"
    url = f"https://{host}/repos/{os.environ['GITHUB_REPOSITORY']}/{route}"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"}
    if upload:
        headers["Content-Type"] = "application/octet-stream"
        payload = payload.read_bytes()
    elif payload is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(payload).encode()
    with urlopen(Request(url, payload, headers, method=method), timeout=180) as response:
        return json.loads(response.read() or b"null")


def releases():
    page = 1
    while True:
        batch = request(f"releases?per_page=100&page={page}")
        yield from batch
        if len(batch) < 100:
            break
        page += 1


def uses_launcher(folder, version):
    # The publish job has the artifacts and release tooling, not the tag's source checkout.
    with ZipFile(folder / f"RoundScope-{version}-macOS-arm64.zip") as archive:
        return "RoundScope/RoundScope.app/Contents/MacOS/RoundScope" in archive.namelist()


def macos_notes(tag, version, gui):
    url = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/{tag}/RoundScope-{version}-macOS"
    if gui:
        start = """1. 完整解压到可写目录，双击 `RoundScope.app` 打开启动器。已有兼容的 `arena.duckdb` 时，将它放在 `RoundScope.app` 同一目录。
2. 首次准备数据仅限获授权的团队和评审。阅读 [GRID 数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md) 后，在启动器中确认授权并准备数据。启动和停止服务都在窗口中操作，无需终端。"""
    else:
        start = """1. 完整解压到可写目录。已有兼容的 `arena.duckdb` 时，将它放在 `Start.command` 旁边，双击 `Start.command` 启动。
2. 首次准备数据仅限获授权的团队和评审。请先阅读 [GRID 数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md)，再双击 `Prepare.command`。使用期间保持终端开启，按 `Ctrl+C` 停止。"""
    return f"""## macOS

在「苹果菜单 → 关于本机」查看芯片，下载 **[Apple 芯片（M 系列）]({url}-arm64.zip)** 或 **[Intel]({url}-x86_64.zip)**。两个版本均在 macOS 15 上测试，内置 Python。

{start}
3. 可用 `{MAC_MANIFEST}` 校验压缩包。程序未获 Apple 公证。若系统拦截，请先核实来源，再到「系统设置 → 隐私与安全性」选择「仍要打开」。"""


def notes(tag, version, marker, gui):
    extra = Path(__file__).resolve().parents[1] / "release-notes" / f"{version}.md"
    summary = extra.read_text(encoding="utf-8").strip() if extra.exists() else ""
    root = "https://github.com/" + os.environ["GITHUB_REPOSITORY"]
    prepare = ("双击 `RoundScope.exe`，在启动器中确认授权并准备数据" if gui else
               "运行 `Prepare.cmd`，联网下载并构建本地快照")
    return f"""## Windows x64

首次使用请下载 **[RoundScope-{version}-Windows.zip]({root}/releases/download/{tag}/RoundScope-{version}-Windows.zip)** 并完整解压。已内置 Python。

- 已有兼容的 `arena.duckdb` 时，将其放在 `RoundScope.exe` 同一目录，双击启动。
- 首次准备数据仅限获授权的参赛团队和评审。阅读 [GRID 数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md) 后{prepare}。
- 发行文件不含比赛数据库和原始事件。程序未进行 Windows 代码签名，可用 `SHA256SUMS.txt` 核对下载文件。

{macos_notes(tag, version, gui)}

{summary}

[版本源码]({root}/tree/{tag}) · [部署指南]({root}/blob/{tag}/docs/deployment.md)

{marker}"""


def publish(tag, commit, folder, macos_only=False):
    current = number(tag)
    version = tag.removeprefix("v")

    def verify_tag():
        if request(f"commits/refs/tags/{tag}")["sha"] != commit:
            raise ValueError("Tag moved after the build")

    verify_tag()
    sums = {} if macos_only else checksums(folder, version)
    marker = f"<!-- RoundScope Windows release {commit} -->"
    release = next((r for r in releases() if r["tag_name"] == tag), None)
    if macos_only:
        if not release or release["draft"] or release.get("immutable"):
            raise ValueError("Mac backfill requires an editable published release")
    elif release and not release["draft"]:
        print(f"{tag} already published, leaving it unchanged")
        return
    elif release and marker not in (release["body"] or ""):
        raise ValueError("An unrelated draft already exists for this tag")
    published_files = {a["name"]: a for a in release["assets"]} if macos_only else {}
    sums.update(macos_checksums(folder, version, published_files))
    if not release:
        release = request("releases", "POST", {
            "tag_name": tag, "target_commitish": commit, "name": f"RoundScope {version}",
            "body": notes(tag, version, marker, uses_launcher(folder, version)), "draft": True,
        })

    route = f"releases/{release['id']}"
    existing = {a["name"]: a for a in release["assets"]}
    if not macos_only and existing.keys() - sums.keys():
        raise ValueError("Unexpected attachments on draft")
    for name, digest in sums.items():
        # A failed upload may leave an empty attachment. Only repair this build's own draft.
        if name in existing:
            if existing[name]["state"] == "uploaded" and existing[name].get("digest") == "sha256:" + digest:
                continue
            if macos_only:
                raise ValueError(f"Refusing to replace published asset {name}")
            request(f"releases/assets/{existing[name]['id']}", "DELETE")
        print(f"Uploading {name} ({digest})", flush=True)
        request(f"{route}/assets?name={name}", "POST", folder / name)
    uploads = request(f"{route}/assets")
    remote = {a["name"]: a.get("digest") for a in uploads if a["state"] == "uploaded"}
    if any(remote.get(name) != "sha256:" + digest for name, digest in sums.items()) or (
            not macos_only and len(uploads) != len(sums)):
        raise ValueError("Remote release assets do not match the verified build")
    if macos_only:
        verify_tag()
        body = request(route)["body"] or ""
        if "## macOS" not in body:
            intro, separator, rest = body.partition("\n## ")
            guide = macos_notes(tag, version, uses_launcher(folder, version))
            body = intro.rstrip() + "\n\n" + guide + "\n" + separator + rest
            request(route, "PATCH", {"body": body})
        print(release["html_url"])
        return
    latest = not any(number(r["tag_name"]) >= current for r in releases()
                     if not r["draft"] and not r["prerelease"] and re.fullmatch("v?" + VERSION, r["tag_name"]))
    verify_tag()
    published = request(route, "PATCH", {"draft": False, "make_latest": "true" if latest else "false"})
    print(published["html_url"])


if __name__ == "__main__":
    publish(os.environ["TAG"], os.environ["SOURCE_COMMIT"], Path("dist"),
            macos_only=os.environ.get("MACOS_ONLY") == "true")
