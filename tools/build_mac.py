"""Build a private local .app from a relocatable uv Python and Homebrew FFmpeg."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def run(*cmd):
    subprocess.run(cmd, check=True, cwd=ROOT)


def pack_media(target, notices):
    seen = {}

    def copy(source):
        source = Path(source).resolve()
        dest = target / source.name
        if dest in seen:
            if seen[dest] != source:
                raise ValueError(f"Library name conflict: {dest}")
            return dest
        seen[dest] = source
        shutil.copy2(source, dest)
        dest.chmod(0o755)
        args = []
        if source.suffix == ".dylib":
            args.extend(["-id", "@loader_path/" + dest.name])
        entries = subprocess.check_output(["otool", "-L", source], text=True).splitlines()
        for entry in entries[1:]:
            dep = entry.strip().split(" (compatibility")[0]
            if dep.startswith(("/System/", "/usr/lib/")) or Path(dep).resolve() == source:
                continue
            if dep.startswith("@"):
                raise ValueError(f"Unresolved library {dep} in {source}")
            local = copy(dep)
            args.extend(["-change", dep, "@loader_path/" + local.name])
        if args:
            run("install_name_tool", *args, dest)
            run("codesign", "--force", "--sign", "-", dest)
        if "Cellar" in source.parts:
            package = Path(*source.parts[:source.parts.index("Cellar")+3])
            for path in package.iterdir():
                if path.is_file() and path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                    shutil.copy2(path, notices / f"{package.parent.name}-{package.name}-{path.name}")
        return dest

    for name in ("ffmpeg", "ffprobe"):
        executable = copy(shutil.which(name))
        subprocess.run([executable, "-version"], stdout=subprocess.DEVNULL, check=True)


def icon(path):
    image = Image.new("RGBA", (1024,1024))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((82,82,942,942), radius=206, fill="#181827",outline="#46465B",width=8)
    for x, color in [(224,"#9083FF"),(377,"#FA9884"),(530,"#FFE1AE")]:
        draw.polygon([(x,699),(x+147,325),(x+255,325),(x+108,699)],fill=color)
    image.save(path)


def build(contents):
    resources = contents / "Resources"
    runtime = resources / "runtime"
    binaries = runtime / "bin"
    notices = resources / "Licenses"
    native = contents / "MacOS"
    for directory in [native, binaries, notices]:
        directory.mkdir(parents=True)
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    info = dict(CFBundleName="Previs Studio", CFBundlePackageType="APPL",
                CFBundleIconFile="Studio.icns", CFBundleIdentifier="local.previs.studio",
                CFBundleVersion=meta["version"], CFBundleShortVersionString=meta["version"],
                CFBundleExecutable="Studio", NSHighResolutionCapable=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    icon(resources / "Studio.icns")
    run("swiftc", "tools/build_mac_host.swift", "-o", native / "Studio")
    base = Path(sys.base_prefix).resolve()
    if not (base / "BUILD").exists():
        raise RuntimeError("Launch build_mac.py from a uv-managed relocatable Python environment.")
    shutil.copy2(base / "bin/python3", binaries / "python3")
    shutil.copytree(base / "lib", runtime / "lib", symlinks=True,
                    ignore=shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc"))
    site = runtime / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    run("uv", "pip", "install", "--python", sys.executable, "--target", site, ".")
    # uv generates absolute script launchers. This bundle uses module invocation only.
    if (site / "bin").is_dir():
        shutil.rmtree(site / "bin")
    pack_media(binaries, notices)
    shutil.copy2(ROOT / "LICENSE", notices / "Previs-Studio-LICENSE")
    run(binaries / "python3", "-IB", "-c",
        "import cv2, yaml, uvicorn, previs_studio.launcher; print(previs_studio.launcher.__file__)")
    run("codesign", "--force", "--sign", "-", contents.parent)
    run("codesign", "--verify", contents.parent)


def main():
    destination = ROOT / "dist/Previs Studio.app"
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        bundle = Path(tmp) / destination.name
        build(bundle / "Contents")
        if destination.exists():
            previous = Path(tempfile.mkdtemp(prefix="prior-", dir=destination.parent))
            destination.rename(previous / destination.name)
        bundle.rename(destination)
    print(destination)


if __name__ == "__main__":
    main()
