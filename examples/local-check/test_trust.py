import copy
import unittest
from unittest import mock

import trust


def bodies(events, req):
    return [e['body'] for e in events if e['type'] == 'response' and e['req'] == req]


class TrustTest(unittest.TestCase):
    def setUp(self):
        self.events = trust.scenario()

    def codes(self, events):
        result = trust.evaluate(events)
        self.assertFalse(result['offline_pass'])
        self.assertEqual(result['release'], 'blocked')
        return {f['code'] for f in result['failures']}

    def test_simulation_passes_but_release_stays_blocked(self):
        report = trust.run_simulation()
        self.assertTrue(report['simulation_pass'], report['evaluation'])
        self.assertEqual(len(report['controls_rejected']), 7)
        self.assertEqual(report['release'], 'blocked')
        self.assertEqual(report['evaluation']['release'], 'blocked')

    def test_readers_and_correction(self):
        def total(req):
            return bodies(self.events, req)[0]['total']
        self.assertEqual(total('ana-total'), 35)
        self.assertEqual(total('ben-total'), 10)
        self.assertEqual(total('corrected-total'), 40)
        for op in trust.OPS:
            self.assertEqual(bodies(self.events, 'stale-' + op),
                             [{'status': 'unavailable'}])
        found = bodies(self.events, 'ben-search')[0]['items']
        self.assertEqual([r['id'] for r in found], ['r1'])

    def test_denied_and_unknown_ids_look_identical(self):
        self.assertEqual(bodies(self.events, 'ben-get'), bodies(self.events, 'ben-unknown'))

    def test_revocation_and_retry_disclose_nothing(self):
        for op in trust.OPS:
            self.assertEqual(bodies(self.events, 'race-' + op),
                             [{'status': 'unavailable'}] * 2)

    def test_leaked_total_without_citation_fails(self):
        self.events[-1]['body'] = {'status': 'ok', 'total': 40}
        self.assertIn('leak', self.codes(self.events))

    def test_revoked_data_in_sibling_field_fails(self):
        self.assertEqual(self.events[-1]['body'], {'status': 'unavailable'})
        self.events[-1]['debug'] = {'text': 'alpha receipt', 'amount': 30}
        self.assertIn('malformed', self.codes(self.events))

    def test_event_schemas_are_exact(self):
        for i, original in enumerate(self.events):
            variants = [{**original, 'debug': 1}]
            variants += [{k: v for k, v in original.items() if k != gone}
                         for gone in original]
            for event in variants:
                with self.subTest(seq=i + 1, keys=sorted(event)):
                    events = self.events[:i] + [event] + self.events[i + 1:]
                    result = trust.evaluate(events)
                    self.assertFalse(result['offline_pass'])
                    self.assertIn({'seq': i + 1, 'code': 'malformed'},
                                  result['failures'])

    def test_omitted_requests_fail_coverage(self):
        for prefix in ('ben-', 'stale-', 'corrected-', 'race-'):
            for op in trust.OPS:
                with self.subTest(omitted=prefix + op):
                    events = trust.omit(self.events, prefix + op)
                    self.assertEqual(self.codes(events), {'missing_coverage'})

    def test_version_check_only_on_total_fails(self):
        class TotalOnly(trust.Gateway):
            def respond(self, req):
                self.guard = req not in ('stale-get', 'stale-search')
                super().respond(req)

        with mock.patch.object(trust, 'Gateway', TotalOnly):
            self.assertIn('leak', self.codes(trust.scenario()))
            self.assertFalse(trust.run_simulation()['simulation_pass'])

    def test_every_missing_event_fails(self):
        for i in range(len(self.events)):
            with self.subTest(dropped=i + 1):
                self.codes(self.events[:i] + self.events[i + 1:])

    def test_labels_cannot_clear_release(self):
        for label in ('witnessed_hosted', 'operator_observation', 'approved', None, []):
            events = copy.deepcopy(self.events)
            events[0].update(evidence=label, release='clear')
            with self.subTest(label=label):
                self.assertIn('unverified_evidence', self.codes(events))

    def test_only_owner_changes_access(self):
        for event in self.events:
            if event['type'] == 'access':
                event['actor'] = 'ana'
        self.assertIn('malformed', self.codes(self.events))

    def test_malformed_input_fails_closed(self):
        for bad in (None, {}, [], [None], [{'seq': 1}]):
            with self.subTest(bad=bad):
                self.codes(bad)


if __name__ == '__main__':
    unittest.main()
