"""Run the existing Douyin save smoke inside ImPad's hosted ReDroid environment."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace
from xml.etree import ElementTree

from scripts.smoke import HOST, MANAGER, MODULE, SAVE, SaveValidationError, Smoke, version_code

MODULE_LABEL = "抖音视频保存"
AGREEMENTS = ("服务协议", "隐私政策", "个人信息保护", "基础服务数据处理规则")
CONSENT_BUTTONS = ("同意并继续", "同意并关闭", "同意并进入", "同意并使用", "同意并开始使用", "我同意", "同意")
BASIC_MODE = ("基本功能模式", "进入基本功能模式", "不同意但仅使用基本功能模式", "仅使用基本功能")
SHARE_SAVE = "保存本地"
SHARE_HEADERS = ("分享给", "分享给朋友")
LONG_PRESS_ACTIONS = ("清屏播放", "添加至稍后再看", "缓存视频")
SHARE_ACTIONS = (SHARE_SAVE, "转发到日常", "分享链接", "复制链接", "建群分享", "身边的人", "帮上热门", "生成图片")
ACTIONS = (SAVE, "分享", *SHARE_HEADERS, *SHARE_ACTIONS, "清屏播放", "添加至稍后再看",
           "缓存视频", "重试", "加载中", "暂时无法播放", "登录", "不感兴趣", "退出基本功能模式")
SHARE_DESCRIPTION = re.compile(r"分享(?:[ ：，,0-9.万亿]+)?(?:[ ，,]*按钮)?")
PERMISSION_CONTROLLERS = {"com.android.permissioncontroller", "com.google.android.permissioncontroller"}
HOST_ACTIVITY = re.compile(rf"{re.escape(HOST)}/([A-Za-z0-9_.$]+)")


class HostedSmoke(Smoke):
    def __init__(self, args, probe, manager, serial, aid):
        super().__init__(args, SimpleNamespace(serial=serial, aid=aid))
        self.probe = probe
        self.expect_long_press = args.expect_long_press
        self.long_press_entries = {}
        self.reopen_detail = False
        self.network_retries = 0
        self.menu_attempts = 0
        self.share_panel_attempted = False
        self.share_swipes = 0
        self.share_panel_requested = False
        self.menu_snapshots = []
        self.detail_launches = []
        self.detail_pid = None
        self.manager = manager
        manager.MODULE = MODULE
        manager.MODULE_LABEL = MODULE_LABEL
        manager.EVIDENCE = self.output

        def manager_ocr():
            return subprocess.check_output(
                ["tesseract", str(self.output / "manager-current.png"), "stdout",
                 "-l", "eng+chi_sim", "--psm", "11", "tsv"],
                text=True, stderr=subprocess.DEVNULL, timeout=30
            )

        manager.manager_ocr = manager_ocr
        original_target = manager.ocr_target

        def ocr_target(tsv, label):
            node = original_target(tsv, label)
            if node is None and label == MODULE_LABEL:
                return original_target(tsv, " ".join(label))
            return node

        manager.ocr_target = ocr_target

    def verify_device(self):
        if (self.probe.report["status"] != "FRAMEWORK_ENVIRONMENT_READY"
                or self.shell("getprop", "ro.product.name") != "redroid_arm64_only"
                or self.shell("getprop", "sys.boot_completed") != "1"
                or self.shell("id", "-u") != "0"):
            raise RuntimeError("The disposable ARM64 ReDroid environment is not ready")
        self.safe_device = True
        self.shell("input", "keyevent", "KEYCODE_WAKEUP")
        self.shell("wm", "dismiss-keyguard")

    def nodes(self):
        self.shell("env", "CLASSPATH=/data/local/tmp/ui-hierarchy.jar",
                   "app_process", "/system/bin", "UiHierarchy", self.xml_path, timeout=24)
        data = self.call("exec-out", "cat", self.xml_path, timeout=8)
        root = ElementTree.fromstring(data)
        if root.tag != "hierarchy":
            raise ElementTree.ParseError("Missing UI hierarchy")
        return root, data

    def module_state(self, enabled):
        if enabled:
            if self.expect_long_press:
                self.enable_manager_module()
            else:
                self.manager.configure_manager(True)

        def verified():
            state, scope = self.scoped_state()
            return state == enabled and (not enabled or scope == [(HOST,)])

        if enabled:
            self.wait_for(verified, 20, "verified LSPosed scope")
        elif self.manager.manager_module_enabled() is not False:
            raise RuntimeError("Fresh hosted device did not start with the module disabled")
        self.report[f"moduleEnabled{'On' if enabled else 'Off'}"] = enabled

    def enable_manager_module(self):
        self.shell("am", "force-stop", MANAGER)
        self.shell("am", "start", "-W", "-n", MANAGER + "/.ui.activity.MainActivity", timeout=40)
        if not self.shell("wm", "size").endswith("720x1280"):
            raise RuntimeError("The long-press experiment requires the verified 720x1280 Manager layout")

        def manager_in_focus():
            return f" {MANAGER}/" in self.shell("dumpsys window | grep mCurrentFocus")

        for label, x, y in (("Modules", "270", "1100"), (MODULE_LABEL, "263", "437"),
                            ("Enable module", "610", "337")):
            self.report["managerControl"] = label
            self.wait_for(manager_in_focus, 15, "LSPosed Manager focus")
            self.shell("input", "tap", x, y)
            time.sleep(2)
        self.report["managerControl"] = "confirm enabled app scope"

    def handle_onboarding(self, root):
        deny = notification_denial(root)
        if deny is not None:
            self.click(root, deny)
            self.report["notificationsDenied"] = True
            return True
        label = onboarding_action(root, os.environ.get("DOUYINSAVE_CI_CONSENT") == "true")
        if not label:
            return False
        self.click(root, self.find(root, label)[0])
        self.report["onboardingActionCount"] = self.report.get("onboardingActionCount", 0) + 1
        return True

    def launch_detail(self, aid):
        launched = self.shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d",
                              f"snssdk1128://aweme/detail/{aid}", "-p", HOST, timeout=35)
        status = re.search(r"(?m)^Status: ([a-z_]+)$", launched)
        activity = HOST_ACTIVITY.search(launched)
        self.detail_launches.append({
            "status": status.group(1) if status else "unreported",
            "activity": activity.group(1) if activity else "unreported",
        })
        if "Error:" in launched or (status and status.group(1) == "timeout"):
            raise RuntimeError("Android did not launch the Douyin video link")

    def detail_ready(self, aid):
        root, _ = self.nodes()
        if self.handle_onboarding(root):
            self.reopen_detail = True
            return False
        if super().detail_ready(aid):
            self.detail_pid = self.shell("pidof", HOST, timeout=8)
            self.reopen_detail = False
            return True
        if self.reopen_detail and not any(self.find(root, label) for label in CONSENT_BUTTONS):
            self.launch_detail(aid)
            self.reopen_detail = False
        return False

    def save_menu_entry(self, root):
        if self.expect_long_press:
            labels = visible_actions(root)
            if not any(label in labels for label in LONG_PRESS_ACTIONS):
                return None
            matches = [node for node in self.find(root, SAVE)
                       if node.get("package") == HOST and node_visible(node)]
            self.long_press_entries[self.stage] = len(matches)
            if len(matches) > 1:
                raise SaveValidationError("Long-press menu contains duplicate save entries")
            return next(iter(matches), None)
        baseline_entry = self.report.get("saveEntries", {}).get("native")
        if baseline_entry != SHARE_SAVE:
            for node in self.find(root, SAVE):
                if node.get("package") == HOST and node_visible(node):
                    return node
        if baseline_entry == SAVE:
            return None
        row = share_action_row(root)
        if row is None:
            return None
        left, _, right, _ = bounds(row)
        targets = []
        for node in self.find(row, SHARE_SAVE):
            if node.get("package") != HOST or not node_visible(node):
                continue
            x1, y1, x2, y2 = bounds(node)
            visible_width = max(0, min(right, x2) - max(left, x1))
            if node.get("clickable") == "true" and node.get("enabled") == "true" and y2 > y1:
                if visible_width * 10 >= right - left:
                    targets.append(node)
        return targets[0] if len(targets) == 1 else None

    def reveal_save_menu(self, root, width, height, x, y):
        self.menu_attempts += 1
        labels = visible_actions(root)
        if len(self.menu_snapshots) < 12 and (not self.menu_snapshots or self.menu_snapshots[-1] != labels):
            self.menu_snapshots.append(labels)
        if self.expect_long_press:
            return super().reveal_save_menu(root, width, height, x, y)
        if any(label in labels for label in SHARE_HEADERS):
            row = share_action_row(root)
            if row is not None and self.share_swipes < 4:
                left, top, right, bottom = bounds(row)
                span = right - left
                middle_y = (top + bottom) // 2
                self.shell("input", "swipe", str(right - span // 10), str(middle_y),
                           str(left + span // 7), str(middle_y), "470")
                self.share_swipes += 1
            return
        long_press_menu = any(label in labels for label in LONG_PRESS_ACTIONS)
        if self.menu_attempts == 3 and long_press_menu:
            self.share_panel_requested = True
            self.shell("input", "keyevent", "KEYCODE_BACK")
            return
        if self.menu_attempts >= 3 and not self.share_panel_attempted and not long_press_menu:
            targets = share_buttons(root)
            if len(targets) == 1:
                self.click(root, targets[0])
                self.share_panel_attempted = True
                self.share_panel_requested = False
                return
            if self.share_panel_requested and self.menu_attempts < 8:
                return
        super().reveal_save_menu(root, width, height, x, y)

    def open_home(self):
        resolved = self.shell("cmd", "package", "resolve-activity", "--brief", "-a",
                              "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", HOST)
        components = [line for line in resolved.splitlines()
                      if re.fullmatch(rf"{re.escape(HOST)}/[A-Za-z0-9_.$]+", line)]
        if len(components) != 1:
            raise RuntimeError("Douyin launcher activity is missing or ambiguous")
        launched = self.shell("am", "start", "-W", "-n", components[0], timeout=45)
        if "Error:" in launched or "Status: timeout" in launched:
            raise RuntimeError("Douyin launcher did not start on the disposable device")

        def feed_ready():
            root, _ = self.nodes()
            return not self.handle_onboarding(root) and bool(share_buttons(root))

        self.wait_for(feed_ready, 60, "Douyin home feed on the disposable test device")

    def video_menu(self, aid, name):
        self.stage = f"{name} app startup"
        if name != "native":
            # Start a new process after enabling the LSPosed module.
            self.shell("am", "force-stop", HOST)
        try:
            self.open_home()
        except RuntimeError:
            if (name == "native" or not self.expect_long_press
                    or not self.long_press_evidence()["softwareWindowApplied"]):
                raise
            self.report["directDetailFallback"] = True
            self.shell("am", "force-stop", HOST)
            print("Launching the same video directly after the software-drawn home feed failed to open.", flush=True)
        self.stage = "native baseline" if name == "native" else "module save"
        for attempt in range(2):
            self.menu_attempts = 0
            self.share_panel_attempted = False
            self.share_panel_requested = False
            self.share_swipes = 0
            self.long_press_entries.pop(self.stage, None)
            self.detail_pid = None
            try:
                super().video_menu(aid, name, restart_app=False)
                return
            except RuntimeError as error:
                if str(error) != "Timed out waiting for native save menu":
                    raise
                signals = failure_signals(self)
                if (self.expect_long_press and not signals
                        and self.long_press_entries.get(self.stage) == 0):
                    status = ui_status(self)
                    # Switching the module deliberately force-stops the preceding process.
                    if (status.get("live_process") and status.get("same_detail_process")
                            and set(status["exit_reasons"]) <= {"USER REQUESTED"}):
                        if name == "module":
                            raise SaveValidationError("Missing save entry in the module long-press menu") from error
                        print("Confirmed that the native long-press menu has no save entry.", flush=True)
                        return
                if attempt or "network_error" not in signals:
                    raise
                self.network_retries += 1
                print(f"Retrying the original video detail once after an in-app network error ({name}).", flush=True)

    def long_press_evidence(self):
        try:
            logs = self.tags()
        except (OSError, subprocess.SubprocessError):
            logs = ""
        return {"entryCounts": self.long_press_entries,
                "hookMatched": "Matched native long-press visibility LPPSaveVideoModule" in logs,
                "entryRestored": "Restored native long-press save entry" in logs,
                "softwareWindowApplied": "Test software window " in logs}


def labels_of(node):
    return tuple(node.get(key, "").strip() for key in ("text", "content-desc"))


def node_visible(node):
    return all(node.get(attr) != "false" for attr in ("visible", "visible-to-user"))


def bounds(node):
    match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
    return tuple(map(int, match.groups())) if match else (0, 0, 0, 0)


def share_action_row(root):
    if not any(node.get("package") == HOST and node_visible(node)
               and any(label in SHARE_HEADERS for label in labels_of(node)) for node in root.iter("node")):
        return None
    rows = []
    for row in root.iter("node"):
        if (row.get("package") != HOST or not node_visible(row)
                or row.get("class") != "androidx.recyclerview.widget.RecyclerView"):
            continue
        left, top, right, bottom = bounds(row)
        if right - left <= bottom - top or bottom <= top:
            continue
        if any(node.get("package") == HOST and node_visible(node)
               and any(label in SHARE_ACTIONS for label in labels_of(node)) for node in row.iter("node")):
            rows.append(row)
    return rows[0] if len(rows) == 1 else None


def notification_denial(root):
    nodes = [node for node in root.iter("node") if node.get("package") in PERMISSION_CONTROLLERS
             and node_visible(node)]
    if not any("notifications" in label.lower() or "通知" in label
               for node in nodes for label in labels_of(node)):
        return None
    buttons = [node for node in nodes
               if node.get("resource-id") == "com.android.permissioncontroller:id/permission_deny_button"
               and node.get("clickable") == "true" and node.get("enabled") == "true"]
    return buttons[0] if len(buttons) == 1 else None


def share_buttons(root):
    parents = {child: parent for parent in root.iter() for child in parent}
    targets = set()
    for node in root.iter("node"):
        if node.get("package") != HOST or not node_visible(node):
            continue
        if not any(SHARE_DESCRIPTION.fullmatch(label) for label in labels_of(node)):
            continue
        while node.get("clickable") != "true" and node in parents:
            node = parents[node]
        if node.get("package") == HOST and node_visible(node) and node.get("clickable") == "true" and node.get("enabled") == "true":
            targets.add(node)
    return list(targets)


def visible_actions(root):
    texts = {label for node in root.iter("node") if node.get("package") == HOST and node_visible(node)
             for label in labels_of(node)}
    labels = {label for label in ACTIONS if label in texts}
    if share_buttons(root):
        labels.add("分享")
    return sorted(labels)


def app_exit_reasons(exits):
    return re.findall(rf"(?m)\bprocess={re.escape(HOST)} reason=\d+ \(([^\n]+?)\) subreason=", exits)[:5]


def ui_status(smoke):
    if not smoke.safe_device:
        return {}
    status = {"menu_observations": smoke.menu_snapshots, "menu_attempts": smoke.menu_attempts,
              "detail_launches": smoke.detail_launches,
              "share_panel_clicked": smoke.share_panel_attempted, "share_swipes": smoke.share_swipes}
    try:
        exited = smoke.shell("dumpsys", "activity", "exit-info", HOST, timeout=10)
        status["exit_reasons"] = app_exit_reasons(exited)
        current_pid = smoke.shell("pidof", HOST, timeout=8)
        status["live_process"] = bool(current_pid)
        status["same_detail_process"] = bool(current_pid and current_pid == smoke.detail_pid)
    except (OSError, subprocess.SubprocessError):
        status["live_process"] = False
    try:
        focus = smoke.shell("dumpsys window | grep mCurrentFocus", timeout=8)
        activity = HOST_ACTIVITY.search(focus)
        status["activity"] = activity.group(1) if activity else "outside_douyin"
        root, _ = smoke.nodes()
        status["app_nodes"] = sum(node.get("package") == HOST for node in root.iter("node"))
        status["visible_actions"] = visible_actions(root)
    except (OSError, ElementTree.ParseError, subprocess.SubprocessError):
        pass
    return status


def onboarding_action(root, consent_allowed):
    texts = " ".join(node.get("text", "") for node in root.iter("node"))
    if not any(marker in texts for marker in AGREEMENTS):
        return None
    choices = (*CONSENT_BUTTONS, *BASIC_MODE) if consent_allowed else BASIC_MODE
    return next((label for label in choices if Smoke.find(root, label)), None)


def validation_failure(stage, error):
    if isinstance(error, SaveValidationError):
        return True
    return (stage == "video validation" and isinstance(error, subprocess.CalledProcessError)
            and error.returncode > 0 and error.cmd[0] in {"ffprobe", "ffmpeg"})


def failure_signals(smoke):
    if not smoke.safe_device:
        return []
    try:
        root, _ = smoke.nodes()
        text = " ".join(node.get("text", "") for node in root.iter("node"))
    except (OSError, ElementTree.ParseError, subprocess.SubprocessError):
        return []
    return [name for name, strings in {
        "agreement": AGREEMENTS, "network_error": ("网络错误", "网络异常", "加载失败"),
        "login_screen": ("登录发现更多精彩", "请输入手机号"),
    }.items() if any(marker in text for marker in strings)]


def network_status(smoke):
    if not smoke.safe_device:
        return {}
    result = {}
    try:
        output = smoke.shell("env", "CLASSPATH=/data/local/tmp/runtime-network.jar",
                             "app_process", "/system/bin", "RuntimeNetworkProbe", timeout=38)
        result["android_https"] = dict(re.findall(
            r"(?m)^(android_connectivity|douyin_web|douyin_api_host)=([a-z0-9_]+)$", output
        ))
    except (OSError, subprocess.SubprocessError):
        result["android_https"] = {"probe": "unavailable"}
    try:
        connectivity = smoke.shell("dumpsys", "connectivity", timeout=8)
        result["active_default"] = bool(re.search(r"Active default network:\s*\d+", connectivity))
        result["validated_transports"] = sorted(set(re.findall(
            r"Transports: (WIFI|ETHERNET|CELLULAR)[^\n]*\bVALIDATED\b", connectivity
        )))
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        logs = smoke.call("logcat", "-d", "-t", "1200", timeout=10).decode(errors="replace")
        markers = ("ERR_NAME_NOT_RESOLVED", "ERR_CONNECTION_TIMED_OUT", "ERR_CONNECTION_RESET",
                   "ERR_INTERNET_DISCONNECTED", "ERR_ADDRESS_UNREACHABLE", "ERR_SSL_PROTOCOL_ERROR",
                   "UnknownHostException", "SSLHandshakeException", "SocketTimeoutException")
        result["android_error_markers"] = [token for token in markers if token in logs]
    except (OSError, subprocess.SubprocessError):
        pass
    return result


def prepare_manager(probe, impad, directory, sdk):
    manager = directory / "manager.apk"
    manager.write_bytes(subprocess.check_output(
        ["7z", "e", "-so", str(probe.output / "assets/lsposed.zip"), "manager.apk"], timeout=60
    ))
    probe.adb(["install", "-r", str(manager)], "install-manager", timeout=120)
    android = sdk / "platforms/android-37.2/android.jar"
    source = impad / "scripts/ci/UiHierarchy.java"
    subprocess.run(["javac", "--release", "17", "-cp", str(android), "-d", directory, source],
                   check=True, timeout=60)
    ui = directory / "ui-hierarchy.jar"
    subprocess.run([sdk / "build-tools/37.0.0/d8", "--min-api", "28", "--lib", android,
                    "--output", ui, directory / "UiHierarchy.class"], check=True, timeout=60)
    probe.adb(["push", str(ui), "/data/local/tmp/ui-hierarchy.jar"], "install-ui-hierarchy")
    subprocess.run(["javac", "--release", "17", "-d", directory, "scripts/RuntimeNetworkProbe.java"],
                   check=True, timeout=60)
    network = directory / "runtime-network.jar"
    subprocess.run([sdk / "build-tools/37.0.0/d8", "--min-api", "28", "--lib", android,
                    "--output", network, directory / "RuntimeNetworkProbe.class"], check=True, timeout=60)
    probe.adb(["push", str(network), "/data/local/tmp/runtime-network.jar"], "install-network-probe")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--impad", type=Path, required=True)
    parser.add_argument("--version", type=version_code, required=True)
    parser.add_argument("--host-apk", type=Path, required=True)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-long-press", action="store_true")
    args = parser.parse_args()
    aid = os.environ.get("DOUYINSAVE_SMOKE_AID", "")
    if not re.fullmatch(r"[0-9]{1,24}", aid):
        parser.error("DOUYINSAVE_SMOKE_AID must identify an approved public smoke-test video")

    impad = args.impad.resolve(strict=True)
    sys.path.insert(0, str(impad))
    from scripts.ci import runtime_smoke as manager
    from scripts.ci.redroid_environment_probe import Probe, SERIAL

    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    status = args.output / "status.json"
    with args.host_apk.open("rb") as apk:
        apk_sha256 = hashlib.file_digest(apk, "sha256").hexdigest()
    args.adb = "/usr/bin/adb"
    os.environ.update(IMPAD_ADB_BINARY=args.adb, ANDROID_SERIAL=SERIAL)
    probe = Probe(args.output / "framework")
    smoke = None
    stage = "framework setup"
    try:
        probe.setup()
        stage = "manager setup"
        prepare_manager(probe, impad, args.output, Path(os.environ["ANDROID_HOME"]))
        args.output = args.output / "save"
        smoke = HostedSmoke(args, probe, manager, SERIAL, aid)
        smoke.run(args)
        report = {"result": "passed", "versionCode": int(args.version), "apkSha256": apk_sha256,
                  "saveEntries": smoke.report["saveEntries"], "nativeBaseline": smoke.report["nativeBaseline"],
                  "duration": smoke.report["duration"]}
        if args.expect_long_press:
            smoke.stage = "long-press hook verification"
            evidence = smoke.long_press_evidence()
            if not evidence["softwareWindowApplied"]:
                raise RuntimeError("The hosted software window was not observed")
            if not evidence["hookMatched"]:
                raise SaveValidationError("The native long-press hook was not observed")
            if evidence["entryCounts"].get("native baseline") == 0 and not evidence["entryRestored"]:
                raise SaveValidationError("The native long-press visibility hook did not restore the save entry")
            with (args.output / "video.mp4").open("rb") as video:
                report["videoSha256"] = hashlib.file_digest(video, "sha256").hexdigest()
            report.update(longPress=evidence, ui=ui_status(smoke),
                          directDetailFallback=bool(smoke.report.get("directDetailFallback")))
        status.write_text(json.dumps(report) + "\n")
        print(f"Runtime save and video decoding passed for Douyin {args.version}.")
    except Exception as error:
        stage = smoke.stage if smoke else stage + " / " + probe.report["stage"]
        if smoke:
            smoke.report.update(stage=stage, error=str(error))
        reason = str(error).replace(aid, "[sample]")
        status.write_text(json.dumps({"result": "failed", "stage": stage, "apkSha256": apk_sha256,
                                      "validationFailure": validation_failure(stage, error),
                                      "reason": reason[:400], "versionCode": int(args.version),
                                      "signals": failure_signals(smoke) if smoke else [],
                                      "onboardingActions": smoke.report.get("onboardingActionCount", 0) if smoke else 0,
                                      "networkRetries": smoke.network_retries if smoke else 0,
                                      "notificationsDenied": bool(smoke and smoke.report.get("notificationsDenied")),
                                      "managerControl": smoke.report.get("managerControl") if smoke else None,
                                      "directDetailFallback": bool(smoke and smoke.report.get("directDetailFallback")),
                                      "saveEntries": smoke.report.get("saveEntries", {}) if smoke else {},
                                      "longPress": smoke.long_press_evidence() if smoke and args.expect_long_press else {},
                                      "network": network_status(smoke) if smoke else {},
                                      "ui": ui_status(smoke) if smoke else {}}) + "\n")
        sys.exit(f"Runtime validation failed at {stage}: {reason[:400]}")
    finally:
        try:
            if smoke:
                smoke.finish(print_report=False)
        finally:
            probe.cleanup()


if __name__ == "__main__":
    main()
