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
