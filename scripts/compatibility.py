#!/usr/bin/env python3
"""Discover a signed Douyin APK and prepare the version-list change for a candidate."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PACKAGE = "com.ss.android.ugc.aweme"
STORE = f"https://sj.qq.com/appdetail/{PACKAGE}"
CDN = "imtt2.dd.qq.com"
SIGNER = "5182ae3b1b85337bb182cf24882449f84447ded18e296a747a9f6a0a2622512e"
VERSION_NAME = r"[0-9]{1,4}\.[0-9]{1,3}\.[0-9]{1,3}"
VERSIONS = Path(__file__).resolve().parents[1] / "compatibility/versions.json"
USER_AGENT = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
              "Chrome/131.0.0.0 Mobile Safari/537.36")
MAX_APK = 800 * 1024 * 1024
CHUNK = 4 * 1024 * 1024
WORKERS = 12


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ValueError(f"Unexpected HTTP redirect from {urlsplit(request.full_url).hostname}")


def get(url, *, method="GET", headers=None):
    request = Request(url, method=method, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity", **(headers or {})})
    return build_opener(NoRedirect()).open(request, timeout=30)


def validate_url(url):
    host = re.escape(CDN)
    package = re.escape(PACKAGE)
    if not re.fullmatch(rf"https://{host}/[0-9A-Za-z./_-]+\.apk"
                        rf"(?:\?fsname={package}_{VERSION_NAME}\.apk)?", url):
        raise ValueError("Expected an HTTPS APK URL on the Tencent App Store CDN")
    return url


def discover(page):
    page = page.replace(r"\/", "/").replace(r"\u002F", "/")
    candidates = set()
    for link in re.findall(r'"download_url"\s*:\s*"([^"]+)"', page):
        if link.startswith(f"http://{CDN}/"):
            link = "https" + link[4:]
        parts = urlsplit(link)
        if parts.netloc != CDN:
            continue
        names = parse_qs(parts.query).get("fsname", [])
        if any(re.fullmatch(rf"{re.escape(PACKAGE)}_{VERSION_NAME}\.apk", name) for name in names):
            candidates.add(validate_url(link))
    if len(candidates) != 1:
        raise ValueError(f"Expected one Douyin download in the Tencent App Store page, found {len(candidates)}")
    return candidates.pop()


def download_chunk(url, offset, size):
    end = min(offset + CHUNK, size) - 1
    length = end - offset + 1
    content_range = f"bytes {offset}-{end}/{size}"
    separator = "&" if "?" in url else "?"
    # Some CDN edges cache ranges without varying on the Range header.
    range_url = f"{url}{separator}range={offset}-{end}"
    for attempt in range(3):
        try:
            with get(range_url, headers={"Range": f"bytes={offset}-{end}"}) as response:
                actual = response.headers.get("Content-Range")
                if response.status != 206 or actual != content_range:
                    raise ValueError(f"CDN did not return the requested range {content_range}. "
                                     f"Received HTTP {response.status}, Content-Range {actual!r}")
                data = response.read(length + 1)
                if len(data) != length:
                    raise ValueError(f"CDN returned an incomplete range {content_range}")
                return data
        except (OSError, ValueError, IncompleteRead):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def download_stream(url, destination, size):
    with get(url) as response, destination.open("wb") as output:
        if response.status != 200:
            raise ValueError(f"CDN returned HTTP {response.status} for the full APK")
        while block := response.read(1024 * 1024):
            if output.tell() + len(block) > size:
                raise ValueError("Full APK exceeds the advertised download size")
            output.write(block)
        if output.tell() != size:
            raise ValueError("Full APK is shorter than the advertised download size")


def download_ranges(url, destination, size):
    with ThreadPoolExecutor(max_workers=WORKERS) as executor, destination.open("wb") as output:
        for start in range(0, size, WORKERS * CHUNK):
            offsets = range(start, min(start + WORKERS * CHUNK, size), CHUNK)
            for block in executor.map(lambda offset: download_chunk(url, offset, size), offsets):
                output.write(block)
            print(f"Downloaded {output.tell() // (1024 * 1024)} / {size // (1024 * 1024)} MiB", flush=True)


def download(url, destination):
    validate_url(url)
    with get(url, method="HEAD") as response:
        size = int(response.headers.get("Content-Length", "0"))
    if not 0 < size <= MAX_APK:
        raise ValueError("CDN returned an invalid APK download size")

    temporary = destination.with_suffix(".part")
    try:
        try:
            download_ranges(url, temporary, size)
        except (OSError, ValueError, IncompleteRead) as error:
            print(f"Ranged download failed. Trying the complete APK stream. {error}",
                  file=sys.stderr, flush=True)
            download_stream(url, temporary, size)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def command(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} failed ({result.returncode}): {result.stderr[:2000].strip()}")
    return result.stdout


def digest(apk):
    with apk.open("rb") as input_file:
        return hashlib.file_digest(input_file, "sha256").hexdigest()


def verify(apk, build_tools):
    signatures = command(build_tools / "apksigner", "verify", "--min-sdk-version", "29",
                         "--print-certs", apk)
    signers = set(re.findall(r"(?m)^.*Signer.*certificate SHA-256 digest: ([a-fA-F0-9]{64})$", signatures))
    if signers != {SIGNER}:
        raise ValueError("APK signing certificate does not match the verified Douyin certificate")
    badging = command(build_tools / "aapt2", "dump", "badging", apk)
    manifest = re.search(r"(?m)^package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']+)'", badging)
    if not manifest:
        raise ValueError("APK version metadata is missing")
    package, code, name = manifest.groups()
    if package != PACKAGE or not re.fullmatch(VERSION_NAME, name) or not 0 < int(code) < 2**31:
        raise ValueError("APK package or version is invalid")
    return {"version_code": int(code), "version_name": name, "sha256": digest(apk)}


def supported_versions():
    versions = json.loads(VERSIONS.read_text())
    if (not isinstance(versions, list) or not versions
            or any(type(version) is not int or not 0 < version < 2**31 for version in versions)
            or sorted(set(versions)) != versions):
        raise ValueError("Verified version list must contain sorted, unique Android version codes")
    return versions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect_apk = subparsers.add_parser("inspect")
    inspect_apk.add_argument("--build-tools", type=Path, required=True)
    inspect_apk.add_argument("--apk", type=Path, required=True)
    source = inspect_apk.add_mutually_exclusive_group()
    source.add_argument("--download", action="store_true", help="Use the current Tencent App Store APK")
    source.add_argument("--url", help="Use an exact Tencent App Store CDN URL")
    inspect_apk.add_argument("--expected-sha256")
    inspect_apk.add_argument("--report", type=Path, required=True)
    add = subparsers.add_parser("add-version")
    add.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    versions = supported_versions()
    if args.command == "add-version":
        report = json.loads(args.report.read_text())
        code = report["version_code"]
        if type(code) is not int or not max(versions) < code < 2**31:
            raise ValueError("Candidate version must be newer than the verified baseline")
        VERSIONS.write_text(json.dumps([*versions, code], indent=2) + "\n")
        return

    url = args.url
    if args.download:
        with get(STORE) as response:
            page = response.read(4 * 1024 * 1024).decode()
        url = discover(page)
    if url:
        download(url, args.apk)
    report = verify(args.apk, args.build_tools)
    if args.expected_sha256 and report["sha256"] != args.expected_sha256:
        raise ValueError("Downloaded APK no longer matches the inspected candidate SHA-256")
    if url:
        names = parse_qs(urlsplit(url).query).get("fsname", [])
        expected_name = f'{PACKAGE}_{report["version_name"]}.apk'
        if names and names != [expected_name]:
            raise ValueError("Store download name differs from the signed APK version")
    report.update(url=url or "", newer=str(report["version_code"] > max(versions)).lower(),
                  verified=str(report["version_code"] in versions).lower())
    with args.report.open("w") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    if output_file := os.environ.get("GITHUB_OUTPUT"):
        with open(output_file, "a") as outputs:
            for key, value in report.items():
                print(f"{key}={value}", file=outputs)
    print(f'Douyin {report["version_name"]} ({report["version_code"]}) SHA-256 {report["sha256"]}')


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IncompleteRead, subprocess.SubprocessError) as error:
        sys.exit(str(error))
