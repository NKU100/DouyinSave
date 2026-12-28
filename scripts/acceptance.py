"""Register and reuse runtime acceptance for exact APK and verification inputs."""

import argparse
import json
from pathlib import Path
import re

from scripts import compatibility


def identity(candidate, fingerprint):
    version = candidate["version_code"]
    sha256 = candidate["sha256"]
    if (type(version) is not int or not 0 < version < 2**31
            or not re.fullmatch(r"[a-f0-9]{64}", sha256)
            or not re.fullmatch(r"[a-f0-9]{64}", fingerprint)):
        raise ValueError("Invalid runtime acceptance identity")
    return {"versionCode": version, "apkSha256": sha256, "runtimeSha256": fingerprint}


def checked_evidence(status, version):
    long_press = status["longPress"]
    counts = long_press["entryCounts"]
    if (status["result"] != "passed" or status["versionCode"] != version
            or status["nativeBaseline"] != "no new video" or long_press["hookMatched"] is not True
            or long_press["softwareWindowApplied"] is not True or counts["module save"] != 1
            or counts["native baseline"] not in (0, 1)
            or (counts["native baseline"] == 0 and long_press["entryRestored"] is not True)
            or not re.fullmatch(r"[a-f0-9]{64}", status["videoSha256"])):
        raise ValueError("Runtime report does not prove the native save action worked")
    return {"result": "passed", "versionCode": version, "nativeBaseline": status["nativeBaseline"],
            "longPress": {"hookMatched": True, "softwareWindowApplied": True,
                          "entryRestored": bool(long_press["entryRestored"]),
                          "entryCounts": {"native baseline": counts["native baseline"], "module save": 1}},
            "videoSha256": status["videoSha256"]}


def record_path(root, inputs):
    return root / "acceptance" / f'{inputs["versionCode"]}-{inputs["apkSha256"]}.json'


def reusable(root, candidate, fingerprint):
    inputs = identity(candidate, fingerprint)
    try:
        record = json.loads(record_path(root, inputs).read_text())
        return (record["schemaVersion"] == 1 and record["inputs"] == inputs
                and checked_evidence(record["evidence"], inputs["versionCode"]) == record["evidence"])
    except (OSError, KeyError, TypeError, ValueError):
        return False


def confirmed_failure(status, inputs):
    stage = status.get("stage")
    if (status.get("result") != "failed" or status.get("validationFailure") is not True
            or status.get("versionCode") != inputs["versionCode"]
            or status.get("apkSha256") != inputs["apkSha256"] or status.get("signals") != []
            or stage not in {"module save", "video validation", "long-press hook verification"}):
        return False
    if stage == "module save":
        network = status.get("network", {})
        if (not isinstance(network, dict) or network.get("active_default") is not True
                or network.get("android_error_markers") != []):
            return False
        # The API root may return 403 or 404 even when Android can reach it.
        https = network.get("android_https")
        if not isinstance(https, dict) or not all(
                re.fullmatch(r"http_[234][0-9]{2}", str(https.get(host)))
                for host in ("douyin_web", "douyin_api_host")):
            return False
    return True


def invalidate(root, candidate, status, fingerprint):
    inputs = identity(candidate, fingerprint)
    if not confirmed_failure(status, inputs) or not reusable(root, candidate, fingerprint):
        return False
    # Keep the historical version and pinned regression sample for the next full check.
    record_path(root, inputs).unlink()
    return True


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def register(root, candidate, status, fingerprint, run_id, run_attempt):
    inputs = identity(candidate, fingerprint)
    version = inputs["versionCode"]
    if status.get("apkSha256") != inputs["apkSha256"]:
        raise ValueError("Runtime APK does not match the signed candidate")
    evidence = checked_evidence(status, version)
    url = compatibility.validate_url(candidate["url"])
    official_code = compatibility.official_build_code(url)
    if official_code is not None and official_code != version:
        raise ValueError("Official APK URL does not match the verified version")
    versions_path = root / "versions.json"
    regression_path = root / "regression.json"
    versions = compatibility.supported_versions(versions_path)
    fixtures = json.loads(regression_path.read_text())
    if [fixture["version_code"] for fixture in fixtures] != versions:
        raise ValueError("Regression fixtures must match the verified version list")
    path = record_path(root, inputs)
    if version not in versions:
        write_json(versions_path, sorted([*versions, version]))
        fixtures.append({"version_code": version, "sha256": inputs["apkSha256"], "url": url})
        write_json(regression_path, sorted(fixtures, key=lambda fixture: fixture["version_code"]))
    if not reusable(root, candidate, fingerprint):
        path.parent.mkdir(exist_ok=True)
        write_json(path, {"schemaVersion": 1, "inputs": inputs, "runId": run_id, "runAttempt": run_attempt,
                          "evidence": evidence})
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--fingerprint", required=True)
    parser.add_argument("--status", type=Path)
    parser.add_argument("--invalidate", action="store_true")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--run-attempt", type=int)
    args = parser.parse_args()
    candidate = json.loads(args.candidate.read_text())
    root = compatibility.VERSIONS.parent
    if args.invalidate:
        if args.status is None:
            parser.error("Invalidation requires a failed runtime report")
        invalidate(root, candidate, json.loads(args.status.read_text()), args.fingerprint)
        return 0
    if args.status is None:
        return 0 if reusable(root, candidate, args.fingerprint) else 3
    if not args.run_id or not args.run_attempt:
        parser.error("Registration requires the workflow run and attempt")
    register(root, candidate, json.loads(args.status.read_text()), args.fingerprint, args.run_id, args.run_attempt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
