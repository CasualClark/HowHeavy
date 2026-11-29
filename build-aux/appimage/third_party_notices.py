#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Write license notices for everything quick-sharun bundled into an AppDir.

Maps each bundled file back to the Arch package that installed it, copies
those packages' license files into APPDIR/share/licenses, and writes a
THIRD-PARTY.md listing every package with its version, license and source.

Usage: third_party_notices.py APPDIR NOTICES_OUT
"""
import pathlib
import re
import shutil
import subprocess
import sys

PACMAN_DB = pathlib.Path("/var/lib/pacman/local")
LICENSES = pathlib.Path("/usr/share/licenses")

# Bundled by quick-sharun itself rather than from an Arch package.
TOOLING = [
    ("sharun", "MIT", "https://github.com/VHSgunzo/sharun"),
    ("Anylinux-sharun helper libraries", "MIT", "https://github.com/pkgforge-dev/Anylinux-sharun"),
    ("cross-libc-dlopen", "MIT", "https://github.com/pkgforge-dev/cross-libc-dlopen"),
    ("uruntime (AppImage runtime)", "MIT", "https://github.com/VHSgunzo/uruntime"),
    ("quick-sharun hooks and AppRun", "MIT", "https://github.com/pkgforge-dev/Anylinux-AppImages"),
]


def host_path(rel):
    """The system path an AppDir file was copied from."""
    parts = rel.parts
    if parts[0] == "shared":
        parts = parts[1:]
    if not parts:
        return None
    if parts[0] in ("lib", "bin", "share"):
        return pathlib.Path("/usr", *parts)
    if parts[0] == "etc":
        return pathlib.Path("/", *parts)
    if len(parts) == 1:
        return pathlib.Path("/usr/bin", parts[0])
    return None


def owners(paths):
    found = set()
    paths = [str(p) for p in paths]
    for i in range(0, len(paths), 500):
        result = subprocess.run(["pacman", "-Qqo", *paths[i:i + 500]],
                                capture_output=True, text=True, check=False)
        found.update(result.stdout.split())
    return found


def package_info(name):
    """Fields from the package's pacman database entry (NAME, VERSION, LICENSE, ...)."""
    version = subprocess.run(["pacman", "-Q", name], capture_output=True, text=True,
                             check=True).stdout.split()[1]
    fields, key = {}, None
    for line in (PACMAN_DB / f"{name}-{version}" / "desc").read_text().splitlines():
        if line.startswith("%") and line.endswith("%"):
            key = line.strip("%")
            fields[key] = []
        elif line and key:
            fields[key].append(line)
    return fields


def main():
    appdir = pathlib.Path(sys.argv[1])
    notices_out = pathlib.Path(sys.argv[2])
    files = [p for p in appdir.rglob("*") if p.is_file() and not p.is_symlink()]
    candidates = {h for p in files if (h := host_path(p.relative_to(appdir))) and h.exists()}
    packages = sorted(owners(candidates))

    dest = appdir / "share" / "licenses"
    spdx_ids = set()
    rows = []
    for name in packages:
        info = package_info(name)
        license_expr = " AND ".join(info.get("LICENSE", ["unknown"]))
        spdx_ids.update(re.findall(r"[A-Za-z0-9.+-]+", license_expr))
        base = info.get("BASE", [name])[0]
        version = info["VERSION"][0]
        packager = info.get("PACKAGER", [""])[0]
        if packager in ("", "Unknown Packager"):  # pkgforge's debloated rebuilds
            source = "https://github.com/pkgforge-dev/archlinux-pkgs-debloated"
        else:  # Arch tags 1:2.0-1 as 1-2.0-1
            tag = version.replace(":", "-")
            source = f"https://gitlab.archlinux.org/archlinux/packaging/packages/{base}/-/tree/{tag}"
        rows.append((name, version, license_expr, info.get("URL", [""])[0], source))
        if (LICENSES / name).is_dir():
            shutil.copytree(LICENSES / name, dest / name, symlinks=False, dirs_exist_ok=True)

    for spdx in sorted(spdx_ids):
        text = LICENSES / "spdx" / f"{spdx}.txt"
        if text.is_file():
            (dest / "spdx").mkdir(parents=True, exist_ok=True)
            shutil.copy(text, dest / "spdx" / text.name)

    lines = [
        "# Third-party software in the How Heavy AppImage",
        "",
        "How Heavy itself is GPL-3.0-or-later. Its USB scale code is ported from",
        "usbscale by Eric Jiang (GPL-3.0-or-later), https://github.com/erjiang/usbscale.",
        "",
        "The AppImage also bundles the following software, unmodified from the Arch",
        "Linux packages listed (or pkgforge's slimmed builds of them, marked with the",
        "archlinux-pkgs-debloated source). Each package's license texts are in",
        "`share/licenses/` inside the AppImage, with the standard SPDX texts in",
        "`share/licenses/spdx/`. The source for each version is at the link given.",
        "",
        "| Package | Version | License | Upstream | Source |",
        "|---|---|---|---|---|",
    ]
    lines += [f"| {n} | {v} | {lic} | {url} | {src} |" for n, v, lic, url, src in rows]
    lines += ["", "Packaging tools bundled by quick-sharun:", "",
              "| Component | License | Source |", "|---|---|---|"]
    lines += [f"| {n} | {lic} | {src} |" for n, lic, src in TOOLING]
    text = "\n".join(lines) + "\n"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "THIRD-PARTY.md").write_text(text)
    notices_out.parent.mkdir(parents=True, exist_ok=True)
    notices_out.write_text(text)
    print(f"{len(rows)} packages, {len(spdx_ids)} license ids -> {notices_out}")


if __name__ == "__main__":
    main()
