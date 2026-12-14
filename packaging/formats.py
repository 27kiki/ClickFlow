#!/usr/bin/python3
"""Build a portable tarball and Arch recipe. Optional RPM, AppImage and Flatpak."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "clickflow-6.3.0"
APP = "app.clickflow.ClickFlow"
RUNTIME_SHA = "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(temp, dest):
    folder = temp / NAME
    folder.mkdir()
    for src, name in [
        (dest / "ClickFlow.pyz", "clickflow"),
        (ROOT / "assets" / (APP + ".desktop"), APP + ".desktop"),
        (ROOT / "clickflow/icon.svg", APP + ".svg"),
        (ROOT / "packaging/install-user.sh", "install-user.sh"),
        *((ROOT / f, f) for f in ("LICENSE", "THIRD-PARTY.md", "README.md")),
    ]:
        shutil.copy(src, folder / name)
    archive = dest / (NAME + ".tar.gz")
    run(
        "tar",
        "--sort=name",
        "--mtime=@1795996800",
        "--owner=0",
        "--group=0",
        "--numeric-owner",
        "-czf",
        archive,
        "-C",
        temp,
        NAME,
    )
    (dest / "PKGBUILD").write_text(
        (ROOT / "packaging/PKGBUILD.in").read_text().replace("@SHA256@", digest(archive))
    )
    return folder, archive


def rpm(temp, dest, archive):
    src = temp / "SOURCES"
    src.mkdir()
    shutil.copy(archive, src)
    run(
        "rpmbuild",
        "--define",
        f"_topdir {temp}",
        "--define",
        f"_tmppath {temp}",
        "--define",
        "_buildhost localhost",
        "-bb",
        ROOT / "packaging/clickflow.spec",
    )
    package = next((temp / "RPMS").rglob("*.rpm"))
    run("rpmkeys", "--checksig", package)
    shutil.copy(package, dest / package.name)


def appimage(temp, dest, folder, runtime):
    if digest(runtime) != RUNTIME_SHA:
        raise ValueError("Check the AppImage runtime digest before changing the pinned version.")
    appdir = temp / "ClickFlow.AppDir"
    appdir.mkdir()
    for f in ("clickflow", APP + ".desktop", APP + ".svg", "LICENSE", "THIRD-PARTY.md"):
        shutil.copy(folder / f, appdir / f)
    (appdir / ".DirIcon").symlink_to(APP + ".svg")
    (appdir / "AppRun").write_text('#!/bin/sh\nexec "$(dirname "$0")/clickflow" "$@"\n')
    (appdir / "AppRun").chmod(0o755)
    fs = temp / "payload.squashfs"
    run(
        "mksquashfs",
        appdir,
        fs,
        "-root-owned",
        "-noappend",
        "-all-time",
        "1795996800",
        "-mkfs-time",
        "1795996800",
        "-no-progress",
    )
    out = dest / "ClickFlow-6.3.0-x86_64.AppImage"
    out.write_bytes(runtime.read_bytes() + fs.read_bytes())
    out.chmod(0o755)


def flatpak(temp, dest, folder):
    build = temp / "flatpak"
    repo = temp / "repo"
    run("flatpak", "build-init", build, APP, "org.gnome.Platform", "org.gnome.Platform", "50")
    for src, target in [
        ("clickflow", "bin/clickflow"),
        (APP + ".desktop", "share/applications/" + APP + ".desktop"),
        (APP + ".svg", "share/icons/hicolor/scalable/apps/" + APP + ".svg"),
        ("THIRD-PARTY.md", "share/doc/clickflow/THIRD-PARTY.md"),
    ]:
        out = build / "files" / target
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(folder / src, out)
    run(
        "flatpak",
        "build-finish",
        "--command=clickflow",
        "--socket=wayland",
        "--socket=fallback-x11",
        "--share=ipc",
        build,
    )
    run("flatpak", "build-export", repo, build, "stable")
    run("flatpak", "build-bundle", repo, dest / "ClickFlow-6.3.0.flatpak", APP, "stable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--rpm", action="store_true")
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--flatpak", action="store_true")
    args = parser.parse_args()
    dest = args.destination.resolve()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        folder, archive = stage(tmp, dest)
        if args.rpm:
            rpm(tmp, dest, archive)
        if args.runtime:
            appimage(tmp, dest, folder, args.runtime)
        if args.flatpak:
            flatpak(tmp, dest, folder)
    (dest / "SHA256SUMS").write_text(
        "".join(
            f"{digest(p)}  {p.name}\n"
            for p in sorted(dest.iterdir())
            if p.is_file() and p.name != "SHA256SUMS"
        )
    )
