import itertools
import unittest

from diagnostic import AUTH, NEXT, diagnose

SECRET = "SECRET-TOKEN"
FACTS = ("initialized", "tools_capability", "list_complete", "listed", "exposed")
GOOD = {"auth": "accepted", **dict.fromkeys(FACTS, True)}


def code(**changes):
    return diagnose(**{**GOOD, **changes})["code"]


class DiagnosticTest(unittest.TestCase):
    def test_first_failing_layer(self):
        cases = (
            ({"auth": "unknown"}, "auth_unknown"),
            ({"auth": "login_failed"}, "login_failed"),
            ({"auth": "challenged"}, "sign_in_required"),
            ({"auth": "insufficient_scope"}, "scope_review_required"),
            ({"initialized": False}, "not_initialized"),
            ({"tools_capability": False}, "tools_not_supported"),
            ({"listed": False, "list_complete": False}, "list_incomplete"),
            ({"listed": False}, "tool_not_listed"),
            ({"exposed": False}, "tool_not_exposed"),
            ({}, "requires_authorization"),
        )
        for changes, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(code(**changes), expected)

    def test_earlier_layer_wins(self):
        nothing = dict.fromkeys(FACTS, False)
        self.assertEqual(code(**nothing), "not_initialized")
        self.assertEqual(code(auth="challenged", **nothing), "sign_in_required")

    def test_tool_found_before_last_page(self):
        self.assertEqual(code(list_complete=False), "requires_authorization")
        self.assertEqual(code(list_complete=False, exposed=False),
                         "tool_not_exposed")

    def test_every_combination_is_safe(self):
        for auth in AUTH:
            for values in itertools.product((False, True), repeat=len(FACTS)):
                facts = dict(zip(FACTS, values))
                with self.subTest(auth=auth, **facts):
                    result = diagnose(auth=auth, **facts)
                    self.assertEqual(set(result), {"code", "next"})
                    self.assertEqual(result["next"], NEXT[result["code"]])
                    self.assertNotIn("ready", result["code"])
                    # Sign-in is suggested only for a real challenge.
                    self.assertEqual(result["code"] == "sign_in_required",
                                     auth == "challenged")

    def test_invalid_values_do_not_leak(self):
        cases = [{"auth": bad} for bad in (SECRET, None, True, [SECRET])]
        cases += [{name: bad} for name in FACTS
                  for bad in (SECRET, None, 0, 1, [])]
        for changes in cases:
            with self.subTest(changes=changes):
                result = diagnose(**{**GOOD, **changes})
                self.assertEqual(result["code"], "invalid_observation")
                self.assertNotIn(SECRET, repr(result))

    def test_unexpected_or_missing_inputs_rejected(self):
        for name in ("client", "token", "error"):
            with self.subTest(name=name):
                with self.assertRaises(TypeError) as caught:
                    diagnose(**GOOD, **{name: SECRET})
                self.assertNotIn(SECRET, str(caught.exception))
        with self.assertRaises(TypeError):
            diagnose(auth="accepted")


if __name__ == "__main__":
    unittest.main()
