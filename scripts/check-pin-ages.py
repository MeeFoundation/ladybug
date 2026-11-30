#!/usr/bin/env -S python3 -I
"""Fails when anything a release is built from is younger than the quarantine.

Every crate version in harness/Cargo.lock and android/openssl/Cargo.lock,
and the ladybugdb/extensions commit, must be at least QUARANTINE_DAYS
(pins.env) older than the commit being built. A compromised release is
usually found and yanked within days; the quarantine keeps it out of a
release for that time. Publish times come from the crates.io index (its
`pubtime` field), the commit's date from GitHub's API, with GITHUB_TOKEN
when set.

    python3 -I scripts/check-pin-ages.py
"""
import sys

if not sys.flags.isolated:
    sys.exit("run as python3 -I scripts/check-pin-ages.py")

import datetime
import json
import os
import pathlib
import subprocess
import tomllib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCKS = ["harness/Cargo.lock", "android/openssl/Cargo.lock"]
AGENT = "ladybug-pin-age-check"


def pins():
    values = {}
    for line in (ROOT / "pins.env").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def get(url, headers=None):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, **(headers or {})})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


def index_path(name):
    name = name.lower()
    if len(name) <= 2:
        return f"{len(name)}/{name}"
    if len(name) == 3:
        return f"3/{name[0]}/{name}"
    return f"{name[:2]}/{name[2:4]}/{name}"


def parse_time(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def crate_times(packages):
    """Publish time of each (name, version), one index request per crate."""
    by_name = {}
    for name, version in packages:
        by_name.setdefault(name, set()).add(version)
    times = {}
    for name, versions in sorted(by_name.items()):
        for line in get(f"https://index.crates.io/{index_path(name)}").splitlines():
            entry = json.loads(line)
            if entry["vers"] in versions:
                if "pubtime" not in entry:
                    sys.exit(f"{name} {entry['vers']}: the index gives no publish time")
                times[(name, entry["vers"])] = parse_time(entry["pubtime"])
        for version in versions:
            if (name, version) not in times:
                sys.exit(f"{name} {version}: not in the crates.io index")
    return times


def main():
    values = pins()
    days = int(values["QUARANTINE_DAYS"])
    built_at = datetime.datetime.fromtimestamp(
        int(subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%ct"],
                           check=True, capture_output=True, text=True).stdout),
        datetime.timezone.utc)
    cutoff = built_at - datetime.timedelta(days=days)

    packages = set()
    for lock in LOCKS:
        for package in tomllib.loads((ROOT / lock).read_text())["package"]:
            if package.get("source", "").startswith("registry+"):
                packages.add((package["name"], package["version"]))
    ages = {f"crate {name} {version}": time for (name, version), time in crate_times(packages).items()}

    commit = values["EXTENSIONS_COMMIT"]
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = json.loads(get(f"https://api.github.com/repos/ladybugdb/extensions/commits/{commit}", headers))
    ages[f"ladybugdb/extensions {commit[:12]}"] = parse_time(data["commit"]["committer"]["date"])

    young = sorted((time, what) for what, time in ages.items() if time > cutoff)
    newest_time, newest = max((time, what) for what, time in ages.items())
    print(f"{len(ages)} inputs, quarantine {days} days before {built_at:%Y-%m-%d %H:%M} UTC; "
          f"newest: {newest}, {newest_time:%Y-%m-%d}")
    for time, what in young:
        print(f"too young: {what}, published {time:%Y-%m-%d %H:%M} UTC", file=sys.stderr)
    if young:
        sys.exit(1)


main()
