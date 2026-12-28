"""Offline checks that each kind of sign-in evidence stays separate."""
import unittest

from diagnostic import diagnose

NONE = dict.fromkeys(
    ("initialized", "tools_capability", "list_complete", "listed", "exposed"),
    False)
ALL = dict.fromkeys(NONE, True)


class LoginEvidenceTest(unittest.TestCase):
    def expect(self, code, auth, facts, **changes):
        result = diagnose(auth=auth, **{**facts, **changes})
        self.assertEqual(result["code"], code)
        return result["next"]

    def test_registered_oauth_is_not_signed_in(self):
        text = self.expect("auth_unknown", "unknown", NONE)
        self.assertIn("Do not start sign-in", text)

    def test_observed_failure_stops_retries(self):
        # A leftover tool catalog must not hide the failed login.
        for facts in (NONE, ALL):
            with self.subTest(facts=facts):
                text = self.expect("login_failed", "login_failed", facts)
                self.assertIn("Stop automatic retries", text)
                self.assertIn("fresh session", text)
                self.assertNotIn("sign in once", text)

    def test_renewal_failure_overrules_stale_catalog(self):
        text = self.expect("refresh_failed", "refresh_failed", ALL)
        self.assertIn("Stop automatic retries", text)
        self.assertIn("renew", text)
        self.assertNotIn("last sign-in", text)

    def test_signed_in_does_not_imply_tools(self):
        self.expect("not_initialized", "accepted", NONE)
        self.expect("list_incomplete", "accepted", ALL,
                    listed=False, list_complete=False)

    def test_server_and_agent_lists_are_separate(self):
        self.expect("tool_not_exposed", "accepted", ALL, exposed=False)
        self.expect("tool_not_listed", "accepted", ALL, listed=False)

    def test_visible_tool_is_not_read_approval(self):
        text = self.expect("requires_authorization", "accepted", ALL)
        self.assertIn("approved workspace", text)


if __name__ == "__main__":
    unittest.main()
