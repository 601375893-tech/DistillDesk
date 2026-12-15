"""Build one portable local Mac app. No network, installer, or global environment edits."""
import argparse
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "package.json").read_text())["version"]
BUILD = ROOT / "dist"
ARCH = platform.machine()


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def sign(path):
    run("codesign", "--force", "--sign", "-", "--timestamp=none", path)


def runtime(prefix, dest):
    prefix = prefix.expanduser().resolve()
    source = prefix / "bin/python3"
    info = subprocess.check_output([source, "-I", "-B", "-S", "-c",
        "import platform,sys;print(platform.python_version(),platform.machine(),sys.prefix)"],
        text=True).strip().split(" ", 2)
    version, arch, home = info
    if arch != ARCH or not version.startswith("3.12.") or Path(home).resolve() != prefix:
        raise ValueError("Use a standalone CPython 3.12 build matching the native architecture.")
    stdlib = prefix / "lib/python3.12"
    lib = prefix / "lib/libpython3.12.dylib"
    if not (prefix / "BUILD").is_file() or not lib.exists():
        raise ValueError("Expected python-build-standalone with a BUILD file and relocatable libpython.")
    (dest / "bin").mkdir(parents=True)
    # No installed packages, bytecode, user environment, Tcl/Tk or developer tools.
    target = dest / "lib/python3.12"
    if any(p.is_symlink() for p in stdlib.rglob("*") if "site-packages" not in p.parts):
        raise ValueError("Use a clean standalone runtime without stdlib symlinks.")
    shutil.copytree(stdlib, target, ignore=shutil.ignore_patterns(
        "site-packages", "__pycache__", "*.pyc", "config-3.12-*", "test", "tests",
        "tkinter", "idlelib", "turtledemo", "_tkinter.*", "ensurepip", "venv",
        ".DS_Store", "lib-dynload", "*.pth", "*.local", "*.log"))
    # This build links all modules required by DistillDesk into libpython.
    (target / "lib-dynload").mkdir()  # CPython uses this landmark to resolve exec_prefix.
    shutil.copyfile(source, dest / "bin/python3")
    (dest / "bin/python3").chmod(0o755)
    shutil.copyfile(lib, dest / "lib" / lib.name)
    shutil.copyfile(prefix / "BUILD", dest / "BUILD")
    # uv writes its installation path into the dylib ID and sysconfig data.
    # Rewrite only the staged copy. The launcher already uses @executable_path/../lib.
    run("install_name_tool", "-id", "@rpath/" + lib.name, dest / "lib" / lib.name)
    for cfg in target.glob("_sysconfigdata_*.py"):
        content = cfg.read_text().replace(str(prefix), "/install")
        content = re.sub(r"(?:/private)?/var/folders/[^/]+/[^/]+/T/tmp\w+", "/build", content)
        cfg.write_text(content)
    if (version, arch, (dest / "BUILD").read_text().strip()) == ("3.12.13", "arm64", "20260414"):
        shutil.copytree(ROOT / "desktop/licenses", dest / "licenses")
    else:
        print("Custom local runtime: review its third-party license files before distribution.", file=sys.stderr)
    sign(dest / "lib" / lib.name)
    sign(dest / "bin/python3")
    run(dest / "bin/python3", "-I", "-S", "-B", "-c",
        "import sqlite3,json,ssl,sys,hashlib,ctypes,zipfile,xml.parsers.expat;"
        "from pathlib import Path; assert sys.prefix==sys.exec_prefix and Path(sys.prefix).resolve()==Path(sys.argv[1]).resolve()",
        dest, cwd=dest)
    print(f"Embedded CPython {version} ({arch})")


def pdf_support(app):
    # Copy only package modules and the upstream license from the build environment.
    from importlib.metadata import distribution
    dist = distribution("pypdf")
    if dist.version != "6.10.2":
        raise ValueError("--pdf expects pypdf 6.10.2 in the build environment")
    for rel in dist.files:
        if rel.parts[0] == "pypdf" and rel.suffix == ".py" and ".." not in rel.parts:
            dst = app / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(rel), dst)
    license_file = next(path for path in dist.files if path.name == "LICENSE")
    shutil.copyfile(dist.locate_file(license_file), app / "pypdf/LICENSE")


def payload(resources):
    sys.path.insert(0, str(ROOT))
    from community.kits import active_kits
    from community.resources import NAMES

    app = resources / "app"
    app.mkdir()
    for pattern in ("LICENSE", "THIRD_PARTY_NOTICES.md", "server.py", "distill/*.py",
                    "distill/*.json", "scripts/demo.py", "scripts/*_worker.py",
                    "examples/*.json", "examples/**/*.txt", "examples/**/*.md",
                    "web/*.js", "web/*.html", "web/*.css", "web/*.svg",
                    "community/*.py", "community/field/*.json", "community/field/__init__.py",
                    *(str(path.relative_to(ROOT)) for path, _ in active_kits()),
                    *(f"skills/{name}/{file}" for name in NAMES for file in ("SKILL.md", "agents/openai.yaml"))):
        for p in ROOT.glob(pattern):
            if p.is_symlink() or p.name.startswith("."):
                continue
            target = app / p.relative_to(ROOT)
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(p, target)
    shutil.copyfile(ROOT / "desktop/desktop_entry.py", app / "desktop_entry.py")
    return app


def bundle(prefix, temp, sdk, pdf):
    app = temp / "DistillDesk.app"
    contents = app / "Contents"
    resources = contents / "Resources"
    resources.mkdir(parents=True)
    executable = contents / "MacOS/DistillDesk"
    executable.parent.mkdir()
    info = dict(CFBundleName="DistillDesk", CFBundleDisplayName="DistillDesk 蒸馏器",
                CFBundleIdentifier="io.github.distilldesk.workbench", CFBundleExecutable="DistillDesk",
                CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION, CFBundlePackageType="APPL",
                NSHighResolutionCapable=True, LSMinimumSystemVersion="13.0",
                CFBundleIconFile="AppIcon", CFBundleDevelopmentRegion="zh_CN",
                NSAppTransportSecurity={"NSAllowsLocalNetworking": True},
                LSApplicationCategoryType="public.app-category.productivity")
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    swift = ["swiftc", "-sdk", sdk, "-target", f"{ARCH}-apple-macosx13.0", "-O"]
    run(*swift, ROOT / "desktop/main.swift", "-o", executable)
    run(*swift, ROOT / "desktop/icon.swift", "-o", temp / "makeicon")
    icons = temp / "AppIcon.iconset"
    icons.mkdir()
    run(temp / "makeicon", icons)
    run("iconutil", "-c", "icns", icons, "-o", resources / "AppIcon.icns")
    contents_app = payload(resources)
    if pdf:
        pdf_support(contents_app)
    runtime(prefix, resources / "python")
    run("plutil", "-lint", contents / "Info.plist")
    # Reject accidental disclosure even for a local build using another Python.
    private = [os.fsencode(Path.home()), os.fsencode(prefix.expanduser().resolve()), b"/var/folders/"]
    for file in app.rglob("*"):
        if file.is_file():
            content = file.read_bytes()
            if any(pattern in content for pattern in private):
                raise ValueError(f"Private build path found in {file.relative_to(app)}")
    sign(app)
    run("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
    return app


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--python-root", type=Path, required=True, help="clean relocatable CPython 3.12 prefix")
    p.add_argument("--sdk", help="SDK path matching your installed Swift compiler")
    p.add_argument("--out", type=Path, default=BUILD)
    p.add_argument("--pdf", action="store_true", help="bundle locally installed pypdf 6.10.2")
    p.add_argument("--check", action="store_true", help="run both WKWebView checks in disposable libraries")
    opts = p.parse_args()
    if sys.platform != "darwin":
        p.error("Build this app on macOS with the Command Line Tools installed.")
    sdk = opts.sdk or subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    out = opts.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if (out / "DistillDesk.app").exists() or (out / f"DistillDesk-{VERSION}-macOS-{ARCH}.zip").exists():
        p.error("An app or ZIP already exists. Choose an empty --out directory.")
    with tempfile.TemporaryDirectory(prefix="mac-build-", dir=out) as build:
        temp = Path(build)
        app = bundle(opts.python_root, temp, sdk, opts.pdf)
        name = f"DistillDesk-{VERSION}-macOS-{ARCH}.zip"
        if opts.check:
            for args in (["--smoke-test"], ["--smoke-test", "--demo"]):
                run(app / "Contents/MacOS/DistillDesk", *args, timeout=55)
        run("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
        run("ditto", "-c", "-k", "--keepParent", "--norsrc", app, temp / name)
        target = out / app.name
        if target.exists():
            p.error(f"{target} already exists. Choose an empty --out directory.")
        app.rename(target)
        os.replace(temp / name, out / name)
        print(target)
        print(out / name)


if __name__ == "__main__":
    main()
