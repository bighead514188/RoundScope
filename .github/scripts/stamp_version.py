"""Apply a numeric release tag to a disposable RoundScope checkout in the current directory."""

import argparse
from pathlib import Path
import re


NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = rf"{NUMBER}\.{NUMBER}(?:\.{NUMBER})?"

# Only replace current product labels. Historical records, licenses, game patches and
# the board storage format also contain numbers that resemble release versions.
LABELS = {
    "README.md": ("# RoundScope {}　",),
    "docs/JUDGING.md": ("# RoundScope {} |",),
    "docs/modules.md": ("# RoundScope {} ", "。{} 的具体实现以上方模块表为准"),
    "docs/deployment.md": ("RoundScope-{}-Windows.zip",),
    "scout/__init__.py": ('"""RoundScope {} ',),
    "scout/server.py": ('print(f"RoundScope {} ',),
    "scout/service.py": ('version="{}"',),
    "tools/Prepare.cmd": ("echo RoundScope {} -",),
    "tools/package_release.py": ('PREFIX = "RoundScope-{}-"',),
    "web/app.js": (
        "ROUNDSCOPE <em>{}</em>",
        "<p>RoundScope {} ·",
        "SCOUTING REPORT　{}</small>",
    ),
}
LAUNCHER_LABELS = {
    '"""RoundScope {} ': '__version__ = "{}"',
    "echo RoundScope {} -": "rem RoundScope {} -",
}


def stamp(root, version):
    if not re.fullmatch(VERSION, version):
        raise ValueError("Expected a numeric version such as 1.2 or 1.2.3")
    catalog = version + ".0" if version.count(".") == 1 else version
    root = root.resolve()
    changes = {}
    for name, labels in LABELS.items():
        path = root / name
        if path.resolve() != path:
            raise ValueError(f"Unexpected symbolic link in {name}")
        # Preserve original bytes including CRLF in Windows launchers.
        original = text = path.read_bytes().decode("utf-8")
        value = catalog if name == "scout/service.py" else version
        for label in labels:
            # The target may predate the graphical launcher. Exactly one form must match.
            forms = (label, LAUNCHER_LABELS[label]) if label in LAUNCHER_LABELS else (label,)
            count = 0
            for form in forms:
                before, after = form.split("{}")
                pattern = re.escape(before) + VERSION + re.escape(after)
                text, matches = re.subn(pattern, form.format(value), text)
                count += matches
            if count != 1:
                raise ValueError(f"{name}: expected one {label!r} version label, found {count}")
        if text != original:
            changes[path] = text.encode("utf-8")

    # Validate every label before writing anything. Rebuilding an existing tag is a no-op.
    for path, data in changes.items():
        path.write_bytes(data)
    return len(changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    args = parser.parse_args()
    try:
        count = stamp(Path.cwd(), args.version)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"RoundScope {args.version}: updated {count} files")
