#!/usr/bin/env python3
"""Check the original save menu and the resulting album file on a dedicated AVD."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree

HOST = "com.ss.android.ugc.aweme"
MANAGER = "org.lsposed.manager"
MODULE = "io.github.nku100.douyinsave"
SAVE = "保存至相册"
MATCH_LOG = "Matched native save action"
STORAGE = "/sdcard/Movies/Douyin"
AVD = "DouyinApi37"


class Smoke:
    def __init__(self, args):
        if not re.fullmatch(r"emulator-\d+", args.serial):
            raise ValueError("The smoke test requires a local emulator")
        self.adb = [args.adb, "-s", args.serial]
        self.output = args.output
        self.output.mkdir(parents=True, exist_ok=False)
        self.stage = "environment"
        self.report = {"result": "failed", "serial": args.serial, "aid": args.aid}
        self.safe_device = False
        self.xml_path = f"/data/local/tmp/douyinsave-smoke-{time.time_ns()}.xml"

    def call(self, *args, timeout=20):
        return subprocess.check_output(self.adb + list(args), timeout=timeout)

    def shell(self, *args, timeout=20):
        return self.call("shell", *args, timeout=timeout).decode(errors="replace").strip()

    def screenshot(self, name):
        (self.output / f"{name}.png").write_bytes(self.call("exec-out", "screencap", "-p"))

    def nodes(self):
        result = self.shell("uiautomator", "dump", self.xml_path, timeout=12)
        if self.xml_path not in result:
            raise ElementTree.ParseError("UI hierarchy was not captured")
        data = self.call("exec-out", "cat", self.xml_path, timeout=5)
        root = ElementTree.fromstring(data)
        if root.tag != "hierarchy":
            raise ValueError("Missing UI hierarchy")
        return root, data

    @staticmethod
    def find(root, text):
        return [node for node in root.iter("node")
                if text in (node.get("text"), node.get("content-desc"))]

    def click(self, root, node):
        parents = {child: parent for parent in root.iter() for child in parent}
        while node.get("clickable") != "true" and node in parents:
            node = parents[node]
        if node.get("clickable") != "true" or node.get("enabled") != "true":
            raise ValueError("Target row is not clickable")
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds", "")))
        self.shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    def wait_for(self, find, timeout, description):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                result = find()
                if result:
                    return result
            except (ElementTree.ParseError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                pass
            time.sleep(0.65)
        raise RuntimeError(f"Timed out waiting for {description}")

    def wait_node(self, label, timeout=25):
        def check():
            root, data = self.nodes()
            matches = self.find(root, label)
            return (root, matches[0], data) if matches else None

        return self.wait_for(check, timeout, label)

    def scoped_state(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "modules_config.db"
            remote = "/data/adb/lspd/config/modules_config.db"
            db.write_bytes(self.call("exec-out", "cat", remote))
            if self.shell(f"if test -f {remote}-wal; then echo yes; fi") == "yes":
                db.with_name(db.name + "-wal").write_bytes(self.call("exec-out", "cat", remote + "-wal"))
            with sqlite3.connect(db) as config:
                installed = set(self.shell("pm", "list", "packages", "--user", "0").splitlines())
                modules = {pkg for (pkg,) in config.execute("select module_pkg_name from modules")
                           if f"package:{pkg}" in installed}
                if modules != {MODULE}:
                    raise RuntimeError("The smoke AVD must contain only the DouyinSave LSPosed module")
                state = config.execute(
                    "select enabled from modules_state where module_pkg_name=? and user_id=0",
                    (MODULE,),
                ).fetchone()
                scopes = config.execute(
                    "select app_pkg_name from scope where module_pkg_name=? and user_id=0",
                    (MODULE,),
                ).fetchall()
                return bool(state and state[0]), scopes

    def module_state(self, enabled):
        current, _ = self.scoped_state()
        if current != enabled:
            self.shell("am", "force-stop", MANAGER)
            self.shell("am", "start", "-n", f"{MANAGER}/.ui.activity.MainActivity")
            root, node, _ = self.wait_node("Modules")
            self.click(root, node)
            time.sleep(1.4)
            self.screenshot(f"manager-before-{'on' if enabled else 'off'}")
            # The dedicated fixture has one module card and a fixed manager layout.
            self.shell("input", "tap", "450", "678")
            time.sleep(1.4)
            if MANAGER not in self.shell("dumpsys window | grep mCurrentFocus"):
                raise RuntimeError("LSPosed Manager lost focus")
            self.shell("input", "tap", "935", "532")

        def verified():
            state, actual_scope = self.scoped_state()
            return state == enabled and (not enabled or actual_scope == [(HOST,)])

        self.wait_for(verified, 15, f"LSPosed enabled={enabled}")
        self.report[f"moduleEnabled{'On' if enabled else 'Off'}"] = enabled

    def files(self):
        return set(self.shell(
            "find /sdcard/Movies /sdcard/DCIM /sdcard/Download -type f -iname '*.mp4' ! -name '.pending-*' 2>/dev/null; true"
        ).splitlines())

    def tags(self):
        return self.call("logcat", "-d", "-s", "DouyinSave").decode(errors="replace")

    def video_menu(self, aid, name):
        self.shell("am", "force-stop", HOST)
        self.shell("am", "start", "-a", "android.intent.action.VIEW", "-d",
                   f"snssdk1128://aweme/detail/{aid}", "-p", HOST)
        self.wait_for(lambda: f"{HOST}.detail.ui.DetailActivity" in self.shell(
            "dumpsys window | grep mCurrentFocus"
        ), 90, "Douyin video detail")
        time.sleep(6)

        sizes = re.findall(r"(\d+)x(\d+)", self.shell("wm", "size"))
        width, height = map(int, sizes[-1])
        x, y = str(width * 44 // 100), str(height * 56 // 100)
        self.shell("input", "tap", str(width * 45 // 100), str(height * 45 // 100))
        time.sleep(0.5)
        self.shell("input", "swipe", x, y, x, y, "1050")
        time.sleep(1)

        def open_menu():
            root, data = self.nodes()
            matches = self.find(root, SAVE)
            if matches:
                return root, matches[0], data
            if any(self.find(root, label) for label in ("清屏播放", "添加至稍后再看", "缓存视频")):
                self.shell("input", "swipe", str(width // 2), str(height * 89 // 100),
                           str(width // 2), str(height * 62 // 100), "440")
            else:
                self.shell("input", "swipe", x, y, x, y, "1050")
            return None

        root, node, data = self.wait_for(open_menu, 40, "native save menu")
        (self.output / f"{name}-menu.xml").write_bytes(data)
        self.screenshot(f"{name}-menu")
        self.click(root, node)

    def install_module(self, apk):
        apk = apk.resolve(strict=True)
        expected = hashlib.sha256(apk.read_bytes()).hexdigest()
        package = subprocess.run(self.adb + ["shell", "pm", "path", MODULE],
                                 capture_output=True, text=True, timeout=10)
        if package.returncode == 0 and package.stdout.startswith("package:"):
            installed = package.stdout.strip().removeprefix("package:")
            remote_hash = self.shell("sha256sum", installed).split()
            if remote_hash and remote_hash[0] == expected:
                return

        command = self.adb + ["install", "--no-incremental", "-r", str(apk)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        output = result.stdout + result.stderr
        if result.returncode and "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in output:
            # Hosted build jobs use different debug keys. Only replace our fixture module.
            self.call("uninstall", MODULE)
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            output += result.stdout + result.stderr
        (self.output / "module-install.log").write_text(output)
        if result.returncode:
            raise RuntimeError(f"Could not install candidate module: {output.strip()}")

    def run(self, args):
        if not args.aid.isascii() or not args.aid.isdigit():
            raise ValueError("Video ID must be numeric")
        if self.call("emu", "avd", "name").decode().splitlines()[0].strip() != AVD:
            raise RuntimeError(f"Select the dedicated {AVD} AVD")
        self.safe_device = True
        if self.shell("getprop", "sys.boot_completed") != "1":
            raise RuntimeError("Finish booting the AVD")
        if self.shell("id", "-u") != "0" or not self.shell("wm", "size").endswith("1080x2340"):
            raise RuntimeError("The dedicated fixture requires adb root and 1080x2340")
        version = re.search(r"versionCode=(\d+)", self.shell("dumpsys", "package", HOST))
        if not version or version.group(1) != args.version:
            raise RuntimeError(f"Install Douyin versionCode {args.version} on the AVD")
        self.report["versionCode"] = int(args.version)
        self.install_module(args.module)
        self.wait_for(lambda: self.shell("pm", "path", MODULE).startswith("package:"),
                      10, "module installation")
        before = self.files()
        old_logs = set(self.tags().splitlines())

        self.stage = "native baseline"
        self.module_state(False)
        self.video_menu(args.aid, "native")
        time.sleep(10)
        self.screenshot("native-result")
        if self.files() - before:
            raise RuntimeError("Native baseline created a video. Use a sample with its save option disabled")
        if any(MATCH_LOG in line and line not in old_logs for line in self.tags().splitlines()):
            raise RuntimeError("Module matched during the disabled baseline")
        self.report["nativeBaseline"] = "no new video"

        self.stage = "module save"
        self.module_state(True)
        old_logs = set(self.tags().splitlines())
        self.video_menu(args.aid, "module")
        expected = re.compile(rf"{STORAGE}/Douyin_{args.aid}_\d+\.mp4")

        def result():
            new = self.files() - before
            if len(new) > 1 or any(not expected.fullmatch(path) for path in new):
                raise RuntimeError("Save produced unexpected or duplicate MP4 files")
            if not new:
                return None
            path = next(iter(new))
            logs = [line for line in self.tags().splitlines() if line not in old_logs]
            name = Path(path).name
            if (any(MATCH_LOG in line for line in logs)
                    and any(f"Saved video {args.aid} " in line and name in line for line in logs)):
                return path
            return None

        path = self.wait_for(result, 60, "matched Hook and saved MP4")
        self.screenshot("module-result")
        self.stage = "video validation"
        local = self.output / "video.mp4"
        self.call("pull", path, str(local), timeout=120)
        media = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(local)
        ], timeout=30))
        (self.output / "media.json").write_text(json.dumps(media, indent=2))
        streams = {stream["codec_type"] for stream in media["streams"]}
        if not {"video", "audio"} <= streams or float(media["format"]["duration"]) <= 0:
            raise RuntimeError("Saved video does not have playable video and audio streams")
        row = self.shell(
            "content query --uri content://media/external/video/media "
            "--projection _display_name:relative_path:is_pending "
            f"| grep -F {Path(path).name}"
        )
        (self.output / "album.txt").write_text(row + "\n")
        if "relative_path=Movies/Douyin/" not in row or "is_pending=0" not in row:
            raise RuntimeError("Saved video is not published in the system album")
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(local),
            "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"
        ], check=True, timeout=180)
        self.report.update(result="passed", file=path, bytes=local.stat().st_size,
                           duration=float(media["format"]["duration"]))

    def finish(self):
        if self.safe_device:
            try:
                (self.output / "douyinsave.log").write_text(self.tags())
                self.shell(f"if test -f {self.xml_path}; then rm {self.xml_path}; fi")
                if self.report["result"] != "passed":
                    self.screenshot("failure")
            except (OSError, subprocess.SubprocessError):
                pass
        (self.output / "report.json").write_text(json.dumps(self.report, indent=2) + "\n")
        print(json.dumps(self.report, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", default="emulator-5588")
    parser.add_argument("--module", required=True, type=Path)
    parser.add_argument("--version", required=True, choices=("410101", "410301"))
    parser.add_argument("--aid", default="7708352447291776474")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    smoke = Smoke(args)
    try:
        smoke.run(args)
    except Exception as error:
        smoke.report.update(stage=smoke.stage, error=str(error))
    finally:
        smoke.finish()
    return 0 if smoke.report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
