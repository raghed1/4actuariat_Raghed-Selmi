import unittest
from unittest.mock import patch

from shadow import analyze, objective
from telemetry import collect


class ShadowTests(unittest.TestCase):
    def test_budget_requires_traffic_and_valid_counts(self):
        self.assertEqual(objective(None, None)['state'], 'missing')
        self.assertEqual(objective(100, 101)['state'], 'missing')
        self.assertEqual(objective(99, 0)['state'], 'low')
        self.assertIsNone(objective(0, 0)['remaining'])
        self.assertEqual(objective(100, 0)['remaining'], 100)
        self.assertEqual(objective(100, 1)['remaining'], 0)
        self.assertEqual(objective(100, 2)['remaining'], -100)

    def setUp(self):
        self.model = dict(trees=[[[0, 5, 1, 2], 2., 1.]], normalizer=1., cutoff=30,
                          median=[1, 2], scale=[1, 2], threshold=.4)

    def test_excludes_training_and_requires_adjacent_scores(self):
        rows = [[30, 10, 2], [45, 10, 2]]
        result = analyze(self.model, rows, 45)
        self.assertEqual(len(result['points']), 1)
        self.assertNotIn('trees', result['model'])
        self.assertEqual(result['state'], 'watch')
        self.assertEqual(analyze(self.model, rows + [[60, 10, 2]], 60)['state'], 'anomaly')
        self.assertEqual(analyze(self.model, rows + [[75, 10, 2]], 75)['state'], 'watch')
        self.assertEqual(analyze(self.model, rows + [[60, 1, 2]], 60)['state'], 'normal')
        self.assertEqual(analyze(self.model, rows, 75)['state'], 'unavailable')

    def test_drift_requires_full_window(self):
        rows = [[45 + 15*i, 5, 2] for i in range(12)]
        self.assertEqual(analyze(self.model, rows, 210)['drift'], [4., 0.])
        self.assertIsNone(analyze(self.model, rows[1:], 210)['drift'])

    @patch('telemetry.query')
    def test_missing_and_stale_values_are_never_filled(self, query):
        query.side_effect = [{'backend': {15: 1, 30: 2, 45: 3}},
                             {'backend': {15: 4, 45: 6}},
                             {'backend': {15: 1, 30: 1, 45: 1}},
                             {'backend': {15: 9, 30: 8, 45: 20}}]
        result = collect(end=45)
        self.assertEqual(result['series'], {'backend': [[15, 1, 4]], 'projects': []})
