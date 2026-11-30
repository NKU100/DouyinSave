import unittest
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
