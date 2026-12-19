"""Buffered evaluation must see precisely the information available at discard time."""
import json
import unittest
from pathlib import Path

from extract_decision_points import Extractor


def replay(events):
    rows = []
    reader = Extractor(Path('/dev/null'), write=False, max_samples=0)
    reader.emit = rows.append
    game = dict(game_id='test', source='test', events='\n'.join(map(json.dumps, events)))
    if not reader.run_game(game, 0, True):
        raise AssertionError("fixture failed to replay")
    return rows


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.events = [
            dict(type='start_kyoku', bakaze='E', kyoku=1, honba=0, kyotaku=0,
                 oya=0, scores=[25000]*4, dora_marker='8s',
                 tehais=[['1m', '2m'], ['3p', '4p'], ['4s', '5s'], ['E', 'F']]),
            dict(type='tsumo', actor=0, pai='9s'),
            dict(type='dahai', actor=0, pai='9s'),
            dict(type='tsumo', actor=1, pai='5p'),
            dict(type='reach', actor=1),
            dict(type='dahai', actor=1, pai='4p'),
        ]

    def test_prefix_and_full_replay_are_identical_at_decision(self):
        rows = replay(self.events)
        self.assertEqual(rows[0], replay(self.events[:3])[0])
        self.assertEqual(rows[0]['input']['discards'], [[], [], [], []])
        self.assertEqual(rows[1]['input']['discards'], [['9s'], [], [], []])
        self.assertEqual(rows[0]['input']['reach'], [False]*4)
        self.assertEqual(rows[1]['input']['reach'], [False, True, False, False])

    def test_later_call_cannot_rewrite_a_previous_river(self):
        events = self.events + [
            dict(type='chi', actor=2, target=1, pai='4p', consumed=['2p','3p']),
            dict(type='dahai', actor=2, pai='4s'),
        ]
        events[0]['tehais'][2].extend(['2p', '3p'])
        before = replay(events[:6])
        after = replay(events)
        self.assertEqual(before, after[:2])
        for row in after:
            state = row['input']
            self.assertEqual(len(state['discards'][state['self']]), state['turn']-1)


if __name__ == "__main__":
    unittest.main()
