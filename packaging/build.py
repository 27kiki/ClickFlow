#!/usr/bin/python3
"""Build a Debian package and single-file Mint executable from the same sources."""
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "app.clickflow.ClickFlow"
DEB = "clickflow_2.0.0_all.deb"
PORTABLE = "ClickFlow.pyz"


def add_file(archive, source, name):
    # ZipInfo's fixed timestamp keeps user, host, and checkout metadata out of the executable.
    member = zipfile.ZipInfo(name)
    member.external_attr = 0o100644 << 16
    member.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(member, Path(source).read_bytes())


def make_executable(path, portable):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"#!/usr/bin/python3\n")
    with zipfile.ZipFile(path, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        add_file(archive, ROOT / "launch.py", "__main__.py")
        add_file(archive, ROOT / "LICENSE", "licenses/ClickFlow.txt")
        for item in sorted((ROOT / "clickflow").iterdir()):
            if item.is_file() and item.suffix in (".py", ".svg"):
                add_file(archive, item, str(item.relative_to(ROOT)))
        if portable:
            import six
            import Xlib
            libdir = Path(Xlib.__file__).parent
            for item in sorted(libdir.rglob("*.py")):
                add_file(archive, item, str(item.relative_to(libdir.parent)))
            add_file(archive, six.__file__, "six.py")
            for pkg in ("python3-six", "python3-xlib"):
                add_file(archive, f"/usr/share/doc/{pkg}/copyright", f"licenses/{pkg}.txt")
            add_file(archive, "/usr/share/common-licenses/LGPL-2.1", "licenses/LGPL-2.1.txt")
            add_file(archive, "/usr/share/common-licenses/GPL-2", "licenses/GPL-2.txt")
    path.chmod(0o755)


def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "clickflow"
        make_executable(root / "usr/bin/clickflow", False)
        files = {
            "packaging/control": "DEBIAN/control",
            f"assets/{APP_ID}.desktop": f"usr/share/applications/{APP_ID}.desktop",
            "clickflow/icon.svg": f"usr/share/icons/hicolor/scalable/apps/{APP_ID}.svg",
            "LICENSE": "usr/share/doc/clickflow/copyright",
            "README.md": "usr/share/doc/clickflow/README.md",
        }
        for name in ("light.png", "dark.png", "routines.png"):
            image = f"docs/screenshots/{name}"
            files[image] = f"usr/share/doc/clickflow/{image}"
        for name in ("THIRD-PARTY.md", "RELEASE_NOTES.md", "CHANGELOG.md", "docs/development.md", "docs/architecture.md",
                     "docs/compatibility.md", "docs/migration.md", "docs/verification.md",
                     "docs/implementation.md", "docs/results/paired.csv", "docs/results/1.0.0.csv",
                     "docs/releases/v1.0.0.md", "docs/releases/v1.0.0-verification.md"):
            files[name] = f"usr/share/doc/clickflow/{name}"
        for source, target in files.items():
            out = root / target
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, out)
            out.chmod(0o644)
        (root / "usr/share/doc/clickflow/LICENSE").symlink_to("copyright")
        for folder in (root, *root.rglob("*")):
            if folder.is_dir():
                folder.chmod(0o755)
        subprocess.run(["desktop-file-validate", str(root / files[f"assets/{APP_ID}.desktop"])], check=True)
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(root),
                        str(dest / DEB)], check=True,
                       env=dict(os.environ, SOURCE_DATE_EPOCH=os.environ.get("SOURCE_DATE_EPOCH", "1795996800")))
    make_executable(dest / PORTABLE, True)
    manifest = "".join(f"{hashlib.sha256((dest / name).read_bytes()).hexdigest()}  {name}\n"
                       for name in (DEB, PORTABLE))
    (dest / "SHA256SUMS").write_text(manifest, encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT / "dist")
    build(parser.parse_args().destination.resolve())
