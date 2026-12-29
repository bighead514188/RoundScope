"""Publish only the checked package for an existing version tag. No build code runs here."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

from stamp_version import VERSION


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


def notes(tag, version, marker):
    extra = Path(__file__).resolve().parents[1] / "release-notes" / f"{version}.md"
    summary = extra.read_text(encoding="utf-8").strip() if extra.exists() else ""
    root = "https://github.com/" + os.environ["GITHUB_REPOSITORY"]
    return f"""## Windows x64

首次使用请下载 **[RoundScope-{version}-Windows.zip]({root}/releases/download/{tag}/RoundScope-{version}-Windows.zip)** 并完整解压。已内置 Python。

- 已有兼容的 `arena.duckdb` 时，将其放在 `RoundScope.exe` 同一目录，双击启动。
- 首次准备数据仅限获授权的参赛团队和评审。阅读 [GRID 数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md) 后运行 `Prepare.cmd`，联网下载并构建本地快照。
- 发行文件不含比赛数据库和原始事件。程序未进行 Windows 代码签名，可用 `SHA256SUMS.txt` 核对下载文件。

{summary}

[版本源码]({root}/tree/{tag}) · [部署指南]({root}/blob/{tag}/docs/deployment.md)

{marker}"""


def publish(tag, commit, folder):
    current = number(tag)
    version = tag.removeprefix("v")

    def verify_tag():
        if request(f"commits/refs/tags/{tag}")["sha"] != commit:
            raise ValueError("Tag moved after the build")

    verify_tag()
    sums = checksums(folder, version)
    marker = f"<!-- RoundScope Windows release {commit} -->"
    release = next((r for r in releases() if r["tag_name"] == tag), None)
    if release and not release["draft"]:
        print(f"{tag} already published, leaving it unchanged")
        return
    if release and marker not in (release["body"] or ""):
        raise ValueError("An unrelated draft already exists for this tag")
    if not release:
        release = request("releases", "POST", {
            "tag_name": tag, "target_commitish": commit, "name": f"RoundScope {version}",
            "body": notes(tag, version, marker), "draft": True,
        })

    route = f"releases/{release['id']}"
    existing = {a["name"]: a for a in release["assets"]}
    if existing.keys() - sums.keys():
        raise ValueError("Unexpected attachments on draft")
    for name, digest in sums.items():
        # A failed upload may leave an empty attachment. Only repair this build's own draft.
        if name in existing:
            if existing[name]["state"] == "uploaded" and existing[name].get("digest") == "sha256:" + digest:
                continue
            request(f"releases/assets/{existing[name]['id']}", "DELETE")
        print(f"Uploading {name} ({digest})", flush=True)
        request(f"{route}/assets?name={name}", "POST", folder / name)
    uploads = request(f"{route}/assets")
    if {a["name"]: a.get("digest") for a in uploads if a["state"] == "uploaded"} != {
        name: "sha256:" + digest for name, digest in sums.items()
    } or len(uploads) != len(sums):
        raise ValueError("Remote release assets do not match the verified build")
    latest = not any(number(r["tag_name"]) >= current for r in releases()
                     if not r["draft"] and not r["prerelease"] and re.fullmatch("v?" + VERSION, r["tag_name"]))
    verify_tag()
    published = request(route, "PATCH", {"draft": False, "make_latest": "true" if latest else "false"})
    print(published["html_url"])


if __name__ == "__main__":
    publish(os.environ["TAG"], os.environ["SOURCE_COMMIT"], Path("dist"))
