"""Prepare the exact signed APK fixtures recorded for static regression."""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys

from scripts import compatibility

FIXTURES = compatibility.VERSIONS.with_name("regression.json")


def prepare(output, build_tools, local=None, cache=None):
    fixtures = json.loads(FIXTURES.read_text())
    versions = compatibility.supported_versions()
    if [fixture["version_code"] for fixture in fixtures] != versions:
        raise ValueError("Regression fixtures must match the verified version list")
    output.mkdir(parents=True, exist_ok=True)
    prepared = []
    for fixture in fixtures:
        version, expected = fixture["version_code"], fixture["sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"Invalid fixture SHA-256 for {version}")
        apk = output / f"douyin-{version}.apk"
        source = local / apk.name if local else None
        if source and source.is_file():
            shutil.copyfile(source, apk)
        elif not fixture.get("url"):
            print(f"No public fixture source for {version}; supply it from a local archive.")
            continue
        else:
            cached = cache / apk.name if cache else None
            if cached and cached.is_file() and compatibility.digest(cached) == expected:
                shutil.copyfile(cached, apk)
            else:
                compatibility.download(fixture["url"], apk)
        actual = compatibility.verify(apk, build_tools)
        if actual["version_code"] != version or actual["sha256"] != expected:
            raise ValueError(f"Regression fixture {version} does not match its pinned identity")
        if cache and fixture.get("url"):
            cache.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(apk, cache / apk.name)
        prepared.append(version)
        print(f"Verified static regression fixture {version}")
    if not prepared:
        raise ValueError("No static regression fixture was available")
    return prepared


def coverage_summary(paths):
    names = {Path(path).name for path in paths}
    versions = compatibility.supported_versions()
    matched = [str(code) for code in versions if f"douyin-{code}.apk" in names]
    skipped = [str(code) for code in versions if f"douyin-{code}.apk" not in names]
    summary = f"静态回归通过 {len(matched)}/{len(versions)} 个固定样本（完整扫描和缓存恢复） {', '.join(matched)}"
    if skipped:
        summary += f"\n\n跳过未提供的固定样本 {', '.join(skipped)}"
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--build-tools", type=Path, required=True)
    parser.add_argument("--local-apks", type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    try:
        prepared = prepare(args.output, args.build_tools, args.local_apks, args.cache)
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    print(f"Prepared {len(prepared)} pinned fixture(s)")


if __name__ == "__main__":
    main()
