#!/usr/bin/env -S python3 -I
"""What a packed liblbug.a needs from the system that links it; fails past pins.env.

Linux: the newest glibc and libstdc++ symbol versions its undefined symbols
bind to, looked up in the build machine's libraries (`nm`, `objdump`), at
most LINUX_GLIBC_MAX and LINUX_GLIBCXX_MAX. macOS: every object's minimum
macOS (LC_BUILD_VERSION), equal to MACOSX_DEPLOYMENT_TARGET. Android: the
API level, which the NDK build sets. Prints the result as JSON for
BUILD-INFO.json.

    python3 -I scripts/check-archive.py <rust target> <liblbug.a>
"""
import sys

if not sys.flags.isolated:
    sys.exit("run as python3 -I scripts/check-archive.py")

import json
import pathlib
import re
import struct
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent


def pins():
    values = {}
    for line in (ROOT / "pins.env").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def numbers(version):
    return tuple(int(x) for x in re.findall(r"\d+", version))


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def linux(archive, values):
    undefined = {line.split()[-1] for line in run("nm", "-u", archive).splitlines() if " U " in line}
    # A name needs the oldest version that provides it (sqrtf: glibc 2.2.5,
    # though a newer glibc's default sqrtf is younger); the archive needs the
    # newest of those.
    family_of = {"GLIBC": "glibc", "GLIBCXX": "glibcxx"}
    oldest = {}
    for lib in ("libc.so.6", "libm.so.6", "libstdc++.so.6"):
        path = run("cc", f"-print-file-name={lib}").strip()
        for line in run("objdump", "-T", path).splitlines():
            parts = line.split()
            if len(parts) < 3 or parts[-1] not in undefined:
                continue
            match = re.fullmatch(r"\(?(GLIBC|GLIBCXX)_([\d.]+)\)?", parts[-2])
            if not match:
                continue
            key = (family_of[match[1]], parts[-1])
            if key not in oldest or numbers(match[2]) < numbers(oldest[key]):
                oldest[key] = match[2]
    needed = {"glibc": ("0", []), "glibcxx": ("0", [])}
    for (family, name), version in oldest.items():
        top, names = needed[family]
        if numbers(version) > numbers(top):
            needed[family] = (version, [name])
        elif version == top:
            names.append(name)
    result = {family: version for family, (version, _) in needed.items()}
    limits = {"glibc": values["LINUX_GLIBC_MAX"], "glibcxx": values["LINUX_GLIBCXX_MAX"]}
    over = [f"{family} {version} (allowed {limits[family]}; needed by {needed[family][1][:4]})"
            for family, version in result.items() if numbers(version) > numbers(limits[family])]
    return result, over


def macho_members(data):
    """Each member of a BSD ar archive, as bytes."""
    if not data.startswith(b"!<arch>\n"):
        sys.exit("not an ar archive")
    offset = 8
    while offset + 60 <= len(data):
        header = data[offset:offset + 60]
        name = header[:16].decode().strip()
        size = int(header[48:58].decode().strip())
        body = data[offset + 60:offset + 60 + size]
        if name.startswith("#1/"):
            body = body[int(name[3:]):]
        yield body
        offset += 60 + size + (size % 2)


def macos(archive, values):
    LC_BUILD_VERSION = 0x32
    minimums = {}
    for body in macho_members(pathlib.Path(archive).read_bytes()):
        if body[:4] != b"\xcf\xfa\xed\xfe":
            continue
        commands = struct.unpack_from("<I", body, 16)[0]
        offset = 32
        for _ in range(commands):
            command, size = struct.unpack_from("<II", body, offset)
            if command == LC_BUILD_VERSION:
                minos = struct.unpack_from("<I", body, offset + 12)[0]
                version = f"{minos >> 16}.{(minos >> 8) & 0xff}"
                minimums[version] = minimums.get(version, 0) + 1
            offset += size
    target = values["MACOSX_DEPLOYMENT_TARGET"]
    over = [f"{count} objects for macOS {version}, not {target}"
            for version, count in sorted(minimums.items()) if version != target]
    return {"macos": target}, over


def main():
    target, archive = sys.argv[1], sys.argv[2]
    values = pins()
    if target.endswith("-linux-gnu"):
        result, over = linux(archive, values)
    elif target.endswith("-apple-darwin"):
        result, over = macos(archive, values)
    elif target.endswith("-linux-android"):
        result, over = {"android_api": int(values["ANDROID_API"])}, []
    else:
        sys.exit(f"no check for {target}")
    for line in over:
        print(f"{archive}: needs {line}", file=sys.stderr)
    if over:
        sys.exit(1)
    print(json.dumps(result))


main()
