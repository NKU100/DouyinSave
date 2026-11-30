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
