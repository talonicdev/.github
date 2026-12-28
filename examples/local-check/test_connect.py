import unittest

from connect import Grant, TOOL, execute, plan

SECRET = "SECRET-ANSWER"


class Fake:
    """Simulated client, authorizer and identity source."""

    def __init__(self, hook=None):
        self.calls = []
        self.readers = {"alice", "bob"}
        self.current = "alice"
        self.answer = {"answer": SECRET, "citation": "doc-1#p2"}
        self.hook = hook
        self.checks = []
        self.session = None  # None: client session follows current reader.

    def client(self, tool, arguments, *, workspace, reader):
        self.calls.append((tool, dict(arguments), workspace, reader))
        if reader != (self.session or self.current):
            raise PermissionError(SECRET)
        if self.hook:
            self.hook(self, len(self.calls))
        return dict(self.answer)

    def authorize(self, reader, workspace, action, match):
        self.checks.append(reader)
        return (reader in self.readers and workspace == "ws-test"
                and action == "read" and match == "invoices")

    def validate(self, data):
        # Fictional fixture shape, not the hosted schema.
        return set(data) == {"answer", "citation"} and all(
            isinstance(v, str) and bool(v) for v in data.values())

    def run(self, grant=None, request=None):
        return execute(
            plan("invoices") if request is None else request,
            grant or Grant("ws-test", self.current, "read"),
            self.client, self.authorize, lambda: self.current, self.validate)


class ConnectTest(unittest.TestCase):
    def stopped(self, result, status, reason):
        self.assertEqual((result["status"], result["reason"]), (status, reason))
        self.assertNotIn("data", result)
        self.assertNotIn(SECRET, repr(result))
        self.assertNotIn("doc-1", repr(result))

    def test_plan_is_workspace_free(self):
        request = plan("invoices")
        self.assertEqual(request["tool"], TOOL)
        self.assertEqual(request["arguments"],
                         {"view": "tables", "match": "invoices"})
        self.assertEqual(request["requires"], ["workspace", "reader", "action"])

    def test_bad_match(self):
        for value in ("", "  ", None, "a\nb", "x" * 201):
            with self.subTest(value=value), self.assertRaises(ValueError):
                plan(value)

    def test_missing_authorization_makes_no_call(self):
        cases = {"workspace": Grant("", "alice", "read"),
                 "reader": Grant("ws-test", "", "read"),
                 "action": Grant("ws-test", "alice", "")}
        for field, grant in cases.items():
            with self.subTest(field=field):
                fake = Fake()
                result = fake.run(grant)
                self.stopped(result, "blocked", "missing_authorization")
                self.assertEqual(result["missing"], [field])
                self.assertEqual(fake.calls, [])

    def test_read_does_not_allow_publish(self):
        fake = Fake()
        self.stopped(fake.run(Grant("ws-test", "alice", "publish")),
                     "blocked", "action_not_allowed")
        self.assertEqual(fake.calls, [])

    def test_request_allowlist(self):
        changed_tool = {**plan("x"), "tool": "other"}
        extra_arg = plan("x")
        extra_arg["arguments"]["workspace"] = "ws-test"
        for request in (changed_tool, extra_arg, {}):
            with self.subTest(request=request):
                fake = Fake()
                self.stopped(fake.run(request=request),
                             "blocked", "request_not_allowed")
                self.assertEqual(fake.calls, [])

    def test_two_readers_then_revocation(self):
        fake = Fake()
        first = fake.run()
        self.assertEqual(first, {"status": "ok", "data": fake.answer})
        self.assertEqual(len(fake.calls), 2)
        fake.current = "bob"
        self.assertEqual(fake.run(), first)
        fake.readers.remove("bob")
        self.stopped(fake.run(), "withheld", "access_denied")
        self.assertEqual(len(fake.calls), 4)

    def test_reader_bound_to_authorizer_and_client(self):
        for reader, other in (("alice", "bob"), ("bob", "alice")):
            with self.subTest(reader=reader):
                fake = Fake()
                fake.current = fake.session = reader
                self.assertEqual(fake.run()["status"], "ok")
                self.assertEqual([c[3] for c in fake.calls], [reader] * 2)
                self.assertEqual(fake.checks, [reader] * 3)

                # Both readers are approved, but the session is the other's.
                fake = Fake()
                fake.current, fake.session = reader, other
                self.stopped(fake.run(), "withheld", "read_failed")
                self.assertEqual([c[3] for c in fake.calls], [reader])
                self.assertEqual(fake.checks, [reader])

    def test_revoked_during_either_read(self):
        for when in (1, 2):
            with self.subTest(read=when):
                fake = Fake(lambda f, n: f.readers.clear() if n == when else None)
                self.stopped(fake.run(), "withheld", "access_denied")
                self.assertEqual(len(fake.calls), when)

    def test_identity_changed_during_read(self):
        def switch(fake, count):
            fake.current = "bob"
        fake = Fake(switch)
        self.stopped(fake.run(), "withheld", "access_denied")

    def test_changed_evidence(self):
        def change(fake, count):
            if count == 2:
                fake.answer["citation"] = "doc-1#p3"
        self.stopped(Fake(change).run(), "withheld", "evidence_changed")

    def test_invalid_responses_withheld(self):
        for answer in ({}, {"error": {"message": SECRET}},
                       {"answer": SECRET}, {"answer": SECRET, "citation": ""}):
            with self.subTest(answer=answer):
                fake = Fake()
                fake.answer = answer
                self.stopped(fake.run(), "withheld", "read_failed")

    def test_error_rejected_even_if_validator_accepts(self):
        for answer in ({}, {"error": {"message": SECRET}}):
            with self.subTest(answer=answer):
                fake = Fake()
                fake.answer = answer
                fake.validate = lambda data: True
                self.stopped(fake.run(), "withheld", "read_failed")

    def test_validator_must_return_exactly_true(self):
        def broken(data):
            raise RuntimeError(SECRET)

        for validator in (broken, lambda data: 1, lambda data: None):
            with self.subTest(validator=validator):
                fake = Fake()
                fake.validate = validator
                self.stopped(fake.run(), "withheld", "read_failed")

    def test_approval_is_bound_to_match(self):
        fake = Fake()
        self.stopped(fake.run(request=plan("payroll")),
                     "withheld", "access_denied")
        self.assertEqual(fake.calls, [])

    def test_identity_changed_inside_authorizer(self):
        fake = Fake()
        original = fake.authorize

        def switch(*args):
            allowed = original(*args)
            fake.current = "bob"
            return allowed

        fake.authorize = switch
        self.stopped(fake.run(), "withheld", "access_denied")
        self.assertEqual(fake.calls, [])

    def test_failed_reads_do_not_leak(self):
        def error(fake, count):
            raise RuntimeError(SECRET)

        def tool_error(fake, count):
            fake.answer["isError"] = True

        for hook in (error, tool_error):
            with self.subTest(hook=hook.__name__):
                self.stopped(Fake(hook).run(), "withheld", "read_failed")


if __name__ == "__main__":
    unittest.main()
