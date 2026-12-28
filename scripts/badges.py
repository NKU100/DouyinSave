"""Publish Shields endpoint data from completed, trusted GitHub Actions runs."""

import json
import re
import subprocess
import sys
from pathlib import Path

REPOSITORY = "NKU100/DouyinSave"
MAIN = "main"
BUILD = ".github/workflows/build.yml"
COMPATIBILITY = ".github/workflows/compatibility.yml"
REPORT_LIMIT = 4096

APPROVED_EVENTS = {BUILD: {"push"}, COMPATIBILITY: {"schedule", "workflow_dispatch"}}
ENDPOINTS = {
    BUILD: ("build-badge-data", "build.json", "构建"),
    COMPATIBILITY: ("compatibility-badge-data", "douyin.json", "抖音适配"),
}


def trusted_run(event):
    run = event["workflow_run"]
    head = run.get("head_repository") or {}
    if (event["repository"]["full_name"] != REPOSITORY or head.get("full_name") != REPOSITORY
            or run.get("head_branch") != MAIN or run.get("status") != "completed"
            or run.get("event") not in APPROVED_EVENTS.get(run.get("path"), set())):
        raise ValueError("Badge source must be a completed first-party main workflow")
    if any(type(run.get(key)) is not int or run[key] < 1 for key in ("id", "run_number", "run_attempt")):
        raise ValueError("Badge source lacks a valid run identity")
    if not re.fullmatch(r"[a-f0-9]{40}", run.get("head_sha", "")):
        raise ValueError("Badge source lacks a valid commit SHA")
    return run


def read_evidence(path):
    try:
        if path.is_symlink():
            return {}
        with path.open("rb") as stream:
            data = stream.read(REPORT_LIMIT + 1)
        if len(data) > REPORT_LIMIT:
            return {}
        report = json.loads(data)
        if (not isinstance(report, dict)
                or not isinstance(report.get("version_name"), str)
                or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,3}\.[0-9]{1,3}", report["version_name"])
                or type(report.get("version_code")) is not int
                or not 0 < report["version_code"] < 2**31
                or not isinstance(report.get("sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", report["sha256"])
                or report.get("newer") not in {"true", "false"}
                or report.get("verified") not in {"true", "false"}):
            return {}
        return report
    except (OSError, ValueError, TypeError):
        return {}


def appearance(run, evidence, jobs):
    conclusion = run["conclusion"]
    if conclusion == "cancelled":
        return "已取消", "lightgrey"
    if conclusion not in {"success", "failure"}:
        return "执行异常", "lightgrey"
    if run["path"] == BUILD:
        return ("通过", "brightgreen") if conclusion == "success" else ("构建失败", "red")

    prepare = jobs.get("prepare")
    candidate = prepare or jobs.get("candidate", {})
    steps = {step["name"]: step["conclusion"] for step in candidate.get("steps", [])}
    runtime = jobs.get("smoke", {}).get("conclusion")
    regression = (prepare or jobs.get("static", {})).get("conclusion")
    if steps.get("Find and verify the Douyin APK") == "failure":
        return "APK 获取或校验失败", "red"
    if runtime == "failure":
        return "运行验证未通过", "red"
    if regression == "failure":
        return "固定样本回归失败", "red"
    if jobs.get("register", {}).get("conclusion") == "failure":
        return "运行通过，登记失败", "yellow"
    if not evidence:
        return "缺少验证记录", "lightgrey"
    if conclusion == "failure":
        return "检查失败", "red"
    if prepare and jobs.get("result", {}).get("conclusion") != "success":
        return "验收判定未完成", "lightgrey"
    if regression != "success":
        return "固定样本回归未完成", "lightgrey"
    if runtime == "success":
        return "运行通过", "brightgreen"
    acceptance = prepare or jobs.get("acceptance", {})
    if (runtime in {None, "skipped"} and acceptance.get("conclusion") == "success"
            and evidence["verified"] == "true"
            and any(step["name"] == "Confirm reusable runtime acceptance"
                    and step["conclusion"] == "success" for step in acceptance.get("steps", []))):
        return "已兼容", "brightgreen"
    if evidence["newer"] == "true":
        return "待运行验证", "yellow"
    if evidence["verified"] == "true":
        return "固定样本回归通过", "blue"
    return "旧版未验证", "lightgrey"


def badge_record(run, evidence, jobs):
    _, _, label = ENDPOINTS[run["path"]]
    message, color = appearance(run, evidence, jobs)
    if evidence:
        message = f'{evidence["version_name"]} · {message}'
    record = {
        "schemaVersion": 1, "label": label, "message": message, "color": color,
        "runNumber": run["run_number"], "runAttempt": run["run_attempt"],
        "runId": run["id"], "sha": run["head_sha"],
    }
    if evidence:
        record.update(versionName=evidence["version_name"], versionCode=evidence["version_code"],
                      candidateSha256=evidence["sha256"])
    return record


def git(*args, input_text=None):
    return subprocess.run(["git", *args], input=input_text, capture_output=True,
                          text=True, check=True).stdout.strip()


def remote_head(ref):
    result = subprocess.run(["git", "ls-remote", "--exit-code", "origin", ref],
                            capture_output=True, text=True)
    if result.returncode == 2:
        return None
    result.check_returncode()
    git("fetch", "--no-tags", "--depth=1", "origin", ref)
    return git("rev-parse", "FETCH_HEAD")


def run_order(badge):
    return badge["runNumber"], badge["runAttempt"]


def publish(branch, filename, record):
    ref = f"refs/heads/{branch}"
    for _ in range(3):
        previous = remote_head(ref)
        if previous and run_order(json.loads(git("show", f"{previous}:{filename}"))) >= run_order(record):
            return
        payload = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        blob = git("hash-object", "-w", "--stdin", input_text=payload)
        tree = git("mktree", input_text=f"100644 blob {blob}\t{filename}\n")
        parent = ["-p", previous] if previous else []
        commit = git("-c", "user.name=github-actions[bot]",
                     "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                     "commit-tree", tree, *parent, input_text="Update README badge\n")
        try:
            git("push", "origin", f"{commit}:{ref}")
            return
        except subprocess.CalledProcessError as error:
            print(error.stderr, file=sys.stderr)
    raise RuntimeError(f"Could not publish {ref}")


def main():
    event_path, evidence_path = map(Path, sys.argv[1:])
    run = trusted_run(json.loads(event_path.read_text()))
    evidence, jobs = {}, {}
    if run["path"] == COMPATIBILITY:
        evidence = read_evidence(evidence_path)
        source = f"repos/{REPOSITORY}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs"
        response = subprocess.run(["gh", "api", source], capture_output=True, text=True, check=True)
        jobs = {job["name"].split(" / ")[-1]: job for job in json.loads(response.stdout)["jobs"]}
    branch, filename, _ = ENDPOINTS[run["path"]]
    publish(branch, filename, badge_record(run, evidence, jobs))


if __name__ == "__main__":
    main()
