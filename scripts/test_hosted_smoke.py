import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from scripts.hosted_smoke import onboarding_action


class HostedOnboardingTest(unittest.TestCase):
    def test_agreement_is_never_accepted_without_explicit_permission(self):
        root = ElementTree.fromstring('''<hierarchy>
            <node text="抖音用户服务协议"/><node text="同意"/>
            <node text="基本功能模式"/>
        </hierarchy>''')
        self.assertEqual(onboarding_action(root, False), "基本功能模式")
        self.assertEqual(onboarding_action(root, True), "同意")

    def test_does_not_click_generic_consent_outside_onboarding(self):
        root = ElementTree.fromstring('<hierarchy><node text="同意"/></hierarchy>')
        self.assertIsNone(onboarding_action(root, True))


class MenuEvidenceTest(unittest.TestCase):
    def test_only_visible_native_share_button_and_allowlisted_labels(self):
        from scripts.hosted_smoke import share_buttons, visible_actions

        root = ElementTree.fromstring('''<hierarchy>
            <node package="com.ss.android.ugc.aweme" content-desc="分享 12.5万"
                  clickable="true" enabled="true"/>
            <node package="com.ss.android.ugc.aweme" text="保存至相册"/>
            <node package="com.ss.android.ugc.aweme" text="arbitrary content"/>
            <node package="outside" text="分享" clickable="true" enabled="true"/>
        </hierarchy>''')
        self.assertEqual(len(share_buttons(root)), 1)
        self.assertEqual(visible_actions(root), ["保存至相册", "分享"])

    def test_matches_the_real_share_control_description(self):
        from scripts.hosted_smoke import share_buttons

        root = ElementTree.fromstring('''<hierarchy>
            <node package="com.ss.android.ugc.aweme" content-desc="分享40.4万，按钮"
                  visible="true" clickable="true" enabled="true"/>
            <node package="com.ss.android.ugc.aweme" content-desc="分享40.4万，按钮"
                  visible="false" clickable="true" enabled="true"/>
            <node package="com.ss.android.ugc.aweme" text="分享给朋友"
                  visible="true" clickable="true" enabled="true"/>
        </hierarchy>''')
        self.assertEqual(share_buttons(root), [root[0]])


class NotificationPermissionTest(unittest.TestCase):
    def test_denies_the_system_notification_dialog_only(self):
        from scripts.hosted_smoke import notification_denial

        root = ElementTree.fromstring('''<hierarchy>
            <node package="com.android.permissioncontroller"
                  text="Allow Douyin to send you notifications?" visible="true"/>
            <node package="com.android.permissioncontroller"
                  resource-id="com.android.permissioncontroller:id/permission_deny_button"
                  text="Don’t allow" visible="true" clickable="true" enabled="true"/>
        </hierarchy>''')
        self.assertIs(notification_denial(root), root[1])
        for node in root:
            node.set("package", "com.google.android.permissioncontroller")
        self.assertIs(notification_denial(root), root[1])
        for node in root:
            node.set("package", "other.app")
        self.assertIsNone(notification_denial(root))
        for node in root:
            node.set("package", "com.android.permissioncontroller")
        root[0].set("text", "Allow Douyin to take pictures and record video?")
        self.assertIsNone(notification_denial(root))


class NativeShareMenuTest(unittest.TestCase):
    def test_scrolls_the_share_actions_until_the_save_button_is_visible(self):
        from scripts.hosted_smoke import HostedSmoke

        root = ElementTree.fromstring('''<hierarchy>
            <node package="com.ss.android.ugc.aweme" text="分享给" visible="true"/>
            <node package="com.ss.android.ugc.aweme" class="androidx.recyclerview.widget.RecyclerView"
                  bounds="[0,923][720,1143]" visible="true">
                <node package="com.ss.android.ugc.aweme" content-desc="分享链接" visible="true"/>
                <node package="com.ss.android.ugc.aweme" content-desc="保存本地"
                      visible="true" clickable="true" enabled="true" bounds="[709,948][720,1118]"/>
            </node>
        </hierarchy>''')
        smoke = HostedSmoke(Mock(output=Mock(), expect_long_press=False), Mock(), Mock(), "unused", "123")
        smoke.shell = Mock()
        self.assertIsNone(smoke.save_menu_entry(root))
        smoke.reveal_save_menu(root, 720, 1280, "316", "716")
        smoke.shell.assert_called_once_with("input", "swipe", "648", "1033", "102", "1033", "470")

        button = root[1][1]
        button.set("bounds", "[247,948][389,1118]")
        self.assertIs(smoke.save_menu_entry(root), button)

        root.remove(root[0])
        self.assertIsNone(smoke.save_menu_entry(root))


class LongPressMenuTest(unittest.TestCase):
    def test_accepts_a_rendered_native_baseline_after_network_retry(self):
        from scripts.hosted_smoke import HostedSmoke
        from scripts.smoke import Smoke

        smoke = HostedSmoke(Mock(output=Mock(), expect_long_press=True), Mock(), Mock(), "unused", "123")
        smoke.open_home = Mock()

        def observe_menu(*args, **kwargs):
            if smoke.network_retries:
                smoke.long_press_entries[smoke.stage] = 0
            raise RuntimeError("Timed out waiting for native save menu")

        with (patch.object(Smoke, "video_menu", side_effect=observe_menu) as menu,
              patch("scripts.hosted_smoke.failure_signals", side_effect=[["network_error"], []]),
              patch("scripts.hosted_smoke.ui_status",
                    return_value={"live_process": True, "same_detail_process": True, "exit_reasons": []}),
              patch("builtins.print")):
            smoke.video_menu("123", "native")
        self.assertEqual(menu.call_count, 2)
        self.assertEqual(smoke.long_press_entries, {"native baseline": 0})

    def test_identifies_the_long_press_save_row_and_rejects_duplicates(self):
        from scripts.hosted_smoke import HostedSmoke

        root = ElementTree.fromstring('''<hierarchy>
            <node package="com.ss.android.ugc.aweme" text="清屏播放"/>
            <node package="com.ss.android.ugc.aweme" text="保存至相册" visible="false"/>
            <node package="com.ss.android.ugc.aweme" text="保存本地"/>
        </hierarchy>''')
        smoke = HostedSmoke(Mock(output=Mock(), expect_long_press=True), Mock(), Mock(), "unused", "123")
        smoke.stage = "native baseline"
        self.assertIsNone(smoke.save_menu_entry(root))
        self.assertEqual(smoke.long_press_entries, {"native baseline": 0})

        smoke.stage = "module save"
        root[1].set("visible", "true")
        self.assertIs(smoke.save_menu_entry(root), root[1])
        self.assertEqual(smoke.long_press_entries["module save"], 1)
        root.append(ElementTree.fromstring(ElementTree.tostring(root[1])))
        with self.assertRaisesRegex(RuntimeError, "duplicate save entries"):
            smoke.save_menu_entry(root)


class CrashEvidenceTest(unittest.TestCase):
    def test_retains_native_and_java_exit_reasons(self):
        from scripts.hosted_smoke import app_exit_reasons

        exits = """
            process=com.ss.android.ugc.aweme reason=5 (APP CRASH(NATIVE)) subreason=0 (UNKNOWN) status=6
            process=com.ss.android.ugc.aweme reason=10 (USER REQUESTED) subreason=21 (FORCE STOP) status=0
        """
        self.assertEqual(app_exit_reasons(exits), ["APP CRASH(NATIVE)", "USER REQUESTED"])


class ValidationFailureTest(unittest.TestCase):
    def test_only_media_tool_rejection_is_a_decode_failure(self):
        import subprocess
        from scripts.hosted_smoke import validation_failure

        for tool in ("ffprobe", "ffmpeg"):
            self.assertTrue(validation_failure("video validation", subprocess.CalledProcessError(1, [tool])))
            self.assertFalse(validation_failure("video validation", subprocess.CalledProcessError(-9, [tool])))
            self.assertFalse(validation_failure("video validation", subprocess.TimeoutExpired([tool], 30)))
        self.assertFalse(validation_failure("video validation", subprocess.CalledProcessError(1, ["adb"])))
        self.assertFalse(validation_failure("video validation", FileNotFoundError()))
        self.assertFalse(validation_failure("module save", RuntimeError("Device unavailable")))

    def test_rendered_menu_missing_module_entry_is_a_validation_failure(self):
        from scripts.hosted_smoke import HostedSmoke, validation_failure
        from scripts.smoke import Smoke

        smoke = HostedSmoke(Mock(output=Mock(), expect_long_press=True), Mock(), Mock(), "unused", "123")
        smoke.open_home = Mock()
        smoke.shell = Mock(return_value="")

        def observe_menu(*args, **kwargs):
            smoke.long_press_entries[smoke.stage] = 0
            raise RuntimeError("Timed out waiting for native save menu")

        with (patch.object(Smoke, "video_menu", side_effect=observe_menu),
              patch("scripts.hosted_smoke.failure_signals", return_value=[]),
              patch("scripts.hosted_smoke.ui_status",
                    return_value={"live_process": True, "same_detail_process": True, "exit_reasons": []}),
              self.assertRaises(RuntimeError) as result):
            smoke.video_menu("123", "module")
        self.assertTrue(validation_failure(smoke.stage, result.exception))


class NativeBaselineProcessTest(unittest.TestCase):
    def test_prior_stop_is_ignored_only_for_same_live_detail_process(self):
        from scripts.hosted_smoke import HostedSmoke
        from scripts.smoke import Smoke

        def observe_menu(*args, **kwargs):
            smoke.long_press_entries[smoke.stage] = 0
            raise RuntimeError("Timed out waiting for native save menu")

        for same_process, live, reasons, accepted in (
                (True, True, ["USER REQUESTED"], True),
                (False, True, ["USER REQUESTED"], False),
                (False, True, [], False),
                (True, False, ["USER REQUESTED"], False),
                (True, True, ["APP CRASH(NATIVE)", "USER REQUESTED"], False)):
            status = {"live_process": live, "same_detail_process": same_process, "exit_reasons": reasons}
            with self.subTest(status=status):
                smoke = HostedSmoke(Mock(output=Mock(), expect_long_press=True), Mock(), Mock(), "unused", "123")
                smoke.open_home = Mock()
                with (patch.object(Smoke, "video_menu", side_effect=observe_menu),
                      patch("scripts.hosted_smoke.failure_signals", return_value=[]),
                      patch("scripts.hosted_smoke.ui_status", return_value=status),
                      patch("builtins.print")):
                    if accepted:
                        smoke.video_menu("123", "native")
                    else:
                        with self.assertRaisesRegex(RuntimeError, "Timed out"):
                            smoke.video_menu("123", "native")


class SaveEvidenceTest(unittest.TestCase):
    def test_album_lookup_distinguishes_unpublished_files_from_unavailable_provider(self):
        import subprocess
        from scripts.smoke import SaveValidationError, Smoke

        name = "Douyin_123_456.mp4"
        row = f"Row: 0 _display_name={name}, relative_path=Movies/Douyin/, is_pending=0"
        smoke = Mock()
        smoke.shell.return_value = row
        self.assertEqual(Smoke.album_row(smoke, name), row)
        for result in ("No result found.", row.replace("pending=0", "pending=1"),
                       row.replace("Movies/Douyin/", "DCIM/"), row.replace(name, name + ".bak")):
            smoke.shell.return_value = result
            with self.subTest(result=result), self.assertRaises(SaveValidationError):
                Smoke.album_row(smoke, name)
        smoke.shell.return_value = "Error while accessing provider: unavailable"
        with self.assertRaises(RuntimeError) as error:
            Smoke.album_row(smoke, name)
        self.assertIs(type(error.exception), RuntimeError)
        smoke.shell.side_effect = subprocess.CalledProcessError(1, ["adb"])
        with self.assertRaises(subprocess.CalledProcessError):
            Smoke.album_row(smoke, name)

    def test_adb_timeout_is_not_proof_of_a_missing_video(self):
        import subprocess
        from scripts.smoke import SaveValidationError, Smoke

        for probe, expected in ((Mock(side_effect=subprocess.TimeoutExpired(["adb"], 10)), RuntimeError),
                                (Mock(return_value=None), SaveValidationError)):
            with (self.subTest(expected=expected),
                  patch("scripts.smoke.time.monotonic", side_effect=[0, 1, 3]),
                  patch("scripts.smoke.time.sleep"),
                  self.assertRaises(RuntimeError) as error):
                Smoke.wait_for(Mock(), probe, 2, "saved video", SaveValidationError)
            self.assertIs(type(error.exception), expected)

    def test_smoke_requires_both_streams_and_a_finite_duration(self):
        from scripts.smoke import SaveValidationError, video_duration

        media = {"streams": [{"codec_type": "video"}, {"codec_type": "audio"}], "format": {"duration": "2.5"}}
        self.assertEqual(video_duration(media), 2.5)
        for duration in (None, "N/A", "nan", "inf", "-1", "0"):
            with self.subTest(duration=duration), self.assertRaises(SaveValidationError):
                video_duration(dict(media, format={"duration": duration}))
        with self.assertRaises(SaveValidationError):
            video_duration(dict(media, streams=[{"codec_type": "audio"}]))
