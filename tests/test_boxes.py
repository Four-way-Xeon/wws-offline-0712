"""Native container claims and rewards, tested entirely in memory."""
import binascii
import cPickle
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import native_bootstrap
import native_msgpack
import port_boxes as boxes
import port_tiny


class TestBoxes(unittest.TestCase):
    def setUp(self):
        self.s = boxes.seed(native_bootstrap.starter(qa=True), grant_test=True)

    def claim(self, kind):
        before = copy.deepcopy(self.s)
        self.assertTrue(boxes.apply(self.s, 'BuyLootbox', {'type': kind}))
        changes = boxes.changes(before, self.s)
        self.assertEqual(port_tiny.loads(port_tiny.dumps(changes))['lootboxes'], self.s['lootboxes'])
        calls = boxes.notifications(before, self.s)
        self.assertEqual(calls[0]['name'], 'onChangeLootbox')
        self.assertEqual(binascii.unhexlify(calls[0]['data']), '\x03add' + chr(kind) + chr(kind == 4))

    def open_box(self, kind):
        before = copy.deepcopy(self.s)
        calls = boxes.handle(self.s, 1, 25, [kind])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['name'], 'onGetLootboxRewards')
        self.assertEqual(boxes.notifications(before, self.s), [])
        raw = binascii.unhexlify(calls[0]['data'])
        self.assertEqual(ord(raw[0]), len(raw) - 1)
        self.assertLess(len(raw), 255)
        return cPickle.loads(raw[1:])

    def test_all_choices(self):
        for kind in (1, 2, 3, 4, 34):
            self.s = boxes.seed(native_bootstrap.starter(qa=True), grant_test=True)
            self.claim(kind)
            before = copy.deepcopy(self.s)
            actual, rewards = self.open_box(kind)
            self.assertEqual(actual, kind)
            self.assertTrue(1 <= len(rewards) <= 3)
            for tag, params in rewards:
                if tag == 'Item':
                    key = params['idx']
                    count = self.s['storage'][key] - before['storage'].get(key, 0)
                else:
                    self.assertEqual(tag, 'ResAdd')
                    key = {0: 'credits', 16: 'freeXP'}[params['type']]
                    count = self.s['wallet'][key] - before['wallet'][key]
                self.assertEqual(count, params['count'])
            self.assertEqual(self.s['lootboxes']['inStorage'], 0)
            self.assertEqual(self.s['lootboxes']['curBoxType'], 0)
            after = copy.deepcopy(self.s)
            self.assertEqual(self.open_box(kind), (0, None))
            self.assertEqual(after, self.s)

    def test_three_claims_and_restart(self):
        for kind, remaining in [(1, 35000), (3, 24500), (4, 0)]:
            self.claim(kind)
            self.assertEqual(self.s['lootboxes']['lootExp'], remaining)
            self.s = boxes.seed(native_msgpack.loads(native_msgpack.dumps(self.s)), grant_test=True)
            self.assertEqual(self.s['lootboxes']['lootExp'], remaining)
        self.assertRaises(ValueError, boxes.apply, self.s, 'BuyLootbox', {'type': 1})
        after = copy.deepcopy(self.s)
        self.assertEqual(self.open_box(3), (0, None))
        self.assertEqual(after, self.s)
        for kind in [4, 3, 1]:
            self.assertEqual(self.s['lootboxes']['curBoxType'], kind)
            self.assertEqual(self.open_box(kind)[0], kind)
        boxes.seed(self.s, grant_test=True)
        self.assertEqual(self.s['lootboxes']['lootExp'], 0)
        self.assertEqual(self.s['lootboxes']['boughtToday'], 3)

    def test_rejected_operations(self):
        self.s['lootboxes']['lootExp'] = 1999
        before = copy.deepcopy(self.s)
        self.assertFalse(boxes.apply(self.s, 'BuySlot', {}))
        self.assertIsNone(boxes.handle(self.s, 2, 25, [1]))
        self.assertIsNone(boxes.handle(self.s, 1, 24, [1]))
        for kind in [1, 0, 5, None, '2', True]:
            self.assertRaises(ValueError, boxes.apply, self.s, 'BuyLootbox', {'type': kind})
        self.assertEqual(boxes.changes(before, self.s), {})
        self.assertEqual(before, self.s)


if __name__ == '__main__':
    unittest.main()
