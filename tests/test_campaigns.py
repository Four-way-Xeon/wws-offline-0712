"""Exercise campaign selection and snapshots without loading an on-disk profile."""
import binascii
import os
import pickle
import struct
import sys
import unittest
import zlib
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server'))
import native_bootstrap
import native_msgpack
import port_campaigns as c
import port_store


class TestCampaigns(unittest.TestCase):
    def setUp(self):
        self.state = native_bootstrap.starter(qa=True)
        self.first = c.CAMPAIGNS[0]
        self.mission, self.next_mission = self.first['missions'][:2]
        self.task = self.mission['tasks'][0]

    def reject(self, cmd, *args):
        before = deepcopy(self.state)
        self.assertRaises(ValueError, c.handle, self.state, 18, cmd, list(args))
        self.assertEqual(self.state, before)

    def test_full_dump_and_native_stream(self):
        data = c.initial(self.state)
        self.assertIsNone(data[0])
        self.assertEqual([len(m) for m in data[1:]], [4, 4, 25, 262])
        self.assertEqual(sum(r[0] == c.OPENED for r in data[4].values()), 32)
        self.assertEqual(data[4][self.task], (c.OPENED, False, 0))
        self.assertEqual(data[4][self.mission['main']], (c.LOCKED, False, 0))
        self.assertEqual(data[3][self.next_mission['id']], (c.LOCKED, 0, 0))
        stream, = c.handle(self.state, 18, 1, [])
        self.assertEqual(stream['resourceId'], 18 * 256 + 1)
        raw = binascii.unhexlify(stream['data'])
        size, crc = pickle.loads(binascii.unhexlify(stream['description']))
        self.assertEqual((size, crc & 0xffffffff), (len(raw), zlib.crc32(raw) & 0xffffffff))
        self.assertEqual(pickle.loads(zlib.decompress(raw)), data)

    def test_select_cancel_and_persistence(self):
        cid, tid = self.first['id'], self.task
        for _ in range(2):
            self.assertEqual(c.handle(self.state, 18, 6, [cid]), [])
            self.assertEqual(c.handle(self.state, 18, 2, [tid]),
                             [dict(name='onActivateTask', data=binascii.hexlify(struct.pack('<I', tid)))])
        self.assertEqual(self.state['campaigns'], dict(viewed=[cid], activeTasks=[tid]))
        restored = port_store.restore(native_msgpack.dumps(self.state))
        self.assertEqual(c.initial(restored), c.initial(self.state))
        self.assertEqual(c.initial(restored)[1][cid], (True, False, True, 0, 0))
        self.assertEqual(c.initial(restored)[4][tid], (c.ACTIVATED, False, 0))
        restored['campaigns']['taskProgress'] = {tid: 5}
        self.assertEqual(c.handle(restored, 18, 3, [tid]),
                         [dict(name='onDeactivateTask', data=binascii.hexlify(struct.pack('<IB', tid, 1)))])
        self.assertEqual(c.initial(restored)[4][tid], (c.OPENED, False, 0))
        self.assertEqual(restored['campaigns']['activeTasks'], [])
        self.assertEqual(restored['campaigns']['taskProgress'], {})

    def test_shared_slot_limit(self):
        tasks = [campaign['missions'][0]['tasks'][0] for campaign in c.CAMPAIGNS]
        for tid in tasks[:2]:
            c.handle(self.state, 18, 2, [tid])
        self.reject(2, tasks[2])
        for key in ('premiumLeft', 'wowsPremiumLeft'):
            self.state['wallet'][key] = 10
            c.handle(self.state, 18, 2, [tasks[2]])
            self.reject(2, tasks[3])
            self.state['wallet'][key] = 0
            self.assertEqual(self.state['campaigns']['activeTasks'], tasks[:3])
            c.handle(self.state, 18, 3, [tasks[2]])

    def test_main_task_needs_stars_and_predecessor(self):
        main = self.mission['main']
        self.reject(2, main)
        self.reject(5, main)
        self.reject(5, self.task)
        self.reject(2, self.next_mission['tasks'][0])
        self.state['campaigns'] = dict(missionStars={self.mission['id']: self.mission['stars'],
                                                     self.next_mission['id']: 99})
        self.reject(5, self.next_mission['main'])
        self.assertEqual(c.handle(self.state, 18, 5, [main]),
                         [dict(name='onUnlockTask', data=binascii.hexlify(struct.pack('<I', main)))])
        self.assertEqual(c.initial(self.state)[3][self.mission['id']][0], c.OPENED_BOSS)
        c.handle(self.state, 18, 2, [main])
        self.reject(4, main)
        self.reject(2, self.next_mission['tasks'][0])

    def test_unknown_and_malformed(self):
        self.assertIsNone(c.handle(self.state, 5, 1, []))
        self.assertIsNone(c.handle(self.state, 18, 16, [self.task]))
        self.reject(2)
        self.reject(6, self.task)
        self.reject(3, self.first['id'])
        self.reject(2, self.task, 0)
        self.reject(2, str(self.task))
        self.reject(2, True)
        self.reject(4, self.task)


if __name__ == '__main__':
    unittest.main()
