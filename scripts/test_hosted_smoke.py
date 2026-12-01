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
              patch("scripts.hosted_smoke.ui_status", return_value={"live_process": True, "exit_reasons": []}),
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
