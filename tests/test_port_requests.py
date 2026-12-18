# coding: utf-8
"""Replay 1219756 Account commands through the worker using only SQLite :memory:."""
import os
import pickle
import sqlite3
import struct
import sys
import unittest
import zlib
from cStringIO import StringIO

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import native_bootstrap
import port_changes
import port_items
import port_ships
import port_store
import port_tiny
import port_worker


# Recorded arguments only. Tests do not need the original client logs, a
# running service, saved preferences or any existing game profile.
# 39868/19 and /20: stock Erie hull + Chester, then purchase + commander.
RESEARCH = (
    '020000005c141d3373686970494418f0b7eeff237563494418f02fecff136f70'
    'a34578706c6f726555736572436f6d706f6e656e741d3373686970494418f0b7'
    'deff537072657653686970494418f0b7eeff136f705b4578706c6f7265536869'
    '70f513500e').decode('hex')
BUY = (
    '030000006b14153373686970494418f0b7deff136f703b42757953686970354b'
    '554944617461496e7400016363726577506172616d73494418f0a7e2ff437472'
    '61696e696e6700023373686970494418f0b7deff4b5549446174615374722b01'
    '31350330136f70434869726543726577f513500e').decode('hex')

# 25252/32, /35, /37 and /41. 34752/25 installed the expendable paint
# that /37 must return to inventory before mounting the permanent finish.
MOD0 = (
    '0c000000540c2d23736c6f7400004363757272656e6379134352337368697049'
    '4418d0b6effe7b6d6f6465726e697a6174696f6e494418b0cfc2ff136f70d342'
    '7579416e64496e7374616c6c4d6f6465726e697a6174696f6ef513500e').decode('hex')
MOD1 = (
    '0d000000540c2d23736c6f7400014363757272656e6379134352337368697049'
    '4418d0b6effe7b6d6f6465726e697a6174696f6e494418b0cfb2fe136f70d342'
    '7579416e64496e7374616c6c4d6f6465726e697a6174696f6ef513500e').decode('hex')
PAINT = (
    '040000007f141d3373686970494418d0b6effe6363616d6f75666c6167654944'
    '18b0efeeff136f708b496e7374616c6c43616d6f75666c616765254363757272'
    '656e63791343523373686970494418d0b6effe6363616d6f75666c6167654944'
    '18b0efeeff136f70db53657443616d6f75666c6167654175746f726563686172'
    '67696e67f513500e').decode('hex')
PERMANENT = (
    '0e0000009d1c254363757272656e637913474c3373686970494418d0b6effe63'
    '7065726d6f666c616765494418b06f78f8136f706b4275795065726d6f666c61'
    '6765153373686970494418d0b6effe136f709b556e696e7374616c6c43616d6f'
    '75666c616765253373686970494418d0b6effe637065726d6f666c6167654944'
    '18b06f78f83376657262616c01136f708b496e7374616c6c5065726d6f666c61'
    '6765f513500e').decode('hex')
ENQUEUE = '0201d0b6effe000000000100000000000000ffffffffffffffff'.decode('hex')
ERIE, CHESTER, HAKU = 4293834736, 4292786160, 4277122768
HULL, FINISH, COMMON = 4293668848, 4168642480, 4293849008


class PortRequests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''
            CREATE TABLE profile(id INTEGER PRIMARY KEY,credits INTEGER,activeShip INTEGER);
            CREATE TABLE dock(id INTEGER PRIMARY KEY,data BLOB NOT NULL);
            CREATE TABLE receipts(session TEXT,tx INTEGER,payload BLOB,PRIMARY KEY(session,tx));
        ''')
        self.addCleanup(setattr, port_store, 'select_ship', port_store.select_ship)
        port_store.select_ship = lambda state: None
        state = native_bootstrap.starter(qa=True)
        port_items.seed(state)
        self.save(state)

    def save(self, state):
        with self.db:
            port_store.save(self.db, state)

    def read(self):
        return port_store.read(self.db)

    def snapshot(self):
        return (self.read(), self.db.execute('SELECT * FROM profile').fetchall(),
                self.db.execute('SELECT session,tx,hex(payload) FROM receipts ORDER BY 1,2').fetchall())

    def process(self, raw, session='dock-1', failed=False, replay=False):
        stderr = sys.stderr
        errors = StringIO()
        try:
            sys.stderr = errors
            calls = port_worker.process(self.db, session, 192, raw)
        finally:
            sys.stderr = stderr
        expected = ['receiveTransactionState']
        if not failed and not replay:
            expected.insert(0, 'receiveChanges')
        self.assertEqual([c['name'] for c in calls], expected, errors.getvalue())
        response = calls[-1]['data'].decode('hex')
        self.assertEqual(raw[:4], response[:4])
        result = port_tiny.loads(port_worker.unblob(response[4:]))
        if failed:
            self.assertEqual(result, ['unknown_error', {}])
            self.assertIn('ValueError:', errors.getvalue())
        else:
            self.assertEqual(result, {}, errors.getvalue())
            self.assertFalse(errors.getvalue(), errors.getvalue())
        if len(calls) > 1:
            return port_tiny.loads(port_worker.unblob(calls[0]['data'].decode('hex')))

    def test_recorded_research_purchase_and_commander(self):
        initial = self.read()
        self.assertNotIn(HULL, initial['storage'])
        research = self.process(RESEARCH)
        self.assertEqual(research['moneyXP'], -350)
        self.assertEqual(research['storage'][HULL], 0)
        self.assertFalse(research['addedShips'][CHESTER][0])
        self.assertFalse(dict(self.read()['ships'])[CHESTER][0])
        purchase = self.process(BUY)
        self.assertEqual(purchase['moneyCR'], -69300)
        self.assertEqual(purchase['moneyGL'], -25)
        self.assertEqual(purchase['freeShipSlots'], -1)
        self.assertTrue(purchase['changedShips'][CHESTER]['own'])
        state = self.read()
        self.assertTrue(dict(state['ships'])[CHESTER][0])
        self.assertEqual(state['slots'], initial['slots'] - 1)
        for currency, spent in [('freeXP', 350), ('credits', 69300), ('gold', 25)]:
            self.assertEqual(initial['wallet'][currency] - state['wallet'][currency], spent)
        cid = state['lastCrewID']
        self.assertEqual(state['crews'][2][0][cid], CHESTER)
        self.assertEqual(purchase['crewsAssignments'][0][cid], CHESTER)
        self.assertEqual(purchase['addedCrews'][cid][4], 4)
        self.assertEqual(len(self.snapshot()[2]), 2)

    def test_new_profile_already_knows_erie_stock(self):
        state = self.read()
        port_ships.seed(state)
        self.save(state)
        # The client skips the first operation when the stock hull is known.
        ops = port_tiny.loads(port_worker.unblob(RESEARCH[4:-4]))
        self.assertEqual(ops[1], dict(op='ExploreShip', shipID=CHESTER, prevShipID=ERIE))
        body = port_tiny.dumps(ops[1:])
        delta = self.process(RESEARCH[:4] + chr(len(body)) + body + RESEARCH[-4:])
        self.assertEqual(delta['moneyXP'], -350)
        self.assertNotIn(HULL, delta['storage'])
        self.process(BUY)

    def test_receipt_replay_conflict_and_session_scope(self):
        for raw in (RESEARCH, BUY):
            self.process(raw)
            before = self.snapshot()
            self.process(raw, replay=True)
            self.assertEqual(before, self.snapshot())
        # A different purchase with the same request number is a conflict
        # within this session, but valid on a new connection.
        other = BUY[:4] + MOD0[4:]
        self.process(other, failed=True)
        self.assertEqual(before, self.snapshot())
        self.process(other, session='dock-2')
        self.assertEqual(len(self.snapshot()[2]), 3)

    def test_commander_payment_failure_rolls_back_ship_and_allows_retry(self):
        self.process(RESEARCH)
        state = self.read()
        state['wallet']['gold'] = 24
        self.save(state)
        before = self.snapshot()
        self.process(BUY, failed=True)
        self.assertEqual(before, self.snapshot())
        state['wallet']['gold'] = 25
        self.save(state)
        self.process(BUY)
        self.assertEqual(self.read()['wallet']['gold'], 0)

    def purchase_failure(self,raw,code):
        before=self.snapshot()
        reply,notice=port_worker.process(self.db,'dock-1',192,raw)
        self.assertEqual(before,self.snapshot())
        self.assertEqual(reply['name'],'receiveTransactionState')
        data=reply['data'].decode('hex')
        self.assertEqual(raw[:4],data[:4])
        self.assertEqual(port_tiny.loads(port_worker.unblob(data[4:])),[code,{}])
        self.assertEqual(notice['resourceId'],(1<<8)+4)
        obj=pickle.loads(zlib.decompress(notice['data'].decode('hex')))
        self.assertEqual(obj['typeId'],11)
        return pickle.loads(zlib.decompress(obj['data'])).decode('utf-8')

    def test_duplicate_equipment_notice_is_distinct_from_receipt_replay(self):
        self.process(MOD0)
        original=self.snapshot()
        self.process(MOD0,replay=True)
        self.assertEqual(original,self.snapshot())
        second=struct.pack('<I',90)+MOD0[4:]
        message=self.purchase_failure(second,'mod_already_installed')
        self.assertIn(u'已拥有',message)
        self.assertIn(u'第 1 槽',message)

    def test_reserve_shortfall_keeps_capacity_and_allows_retry(self):
        state = self.read()
        state['wallet']['gold'] = 99
        self.save(state)
        body = port_changes.blob(port_tiny.dumps([dict(op='IncreaseBarracksCapacity')]))
        raw = struct.pack('<I', 94) + body + '\0'*4
        message = self.purchase_failure(raw, 'not_enough_gold')
        self.assertIn(u'预备队', message)
        self.assertIn(u'还差 1', message)
        state['wallet']['gold'] = 100
        self.save(state)
        self.process(raw)
        self.assertEqual(self.read()['wallet']['gold'], 0)
        self.assertEqual(self.read()['crews'][0], state['crews'][0] + 4)

    def test_equipment_shortfall_notice_and_retry(self):
        state=self.read()
        state['wallet']['credits']=5000
        self.save(state)
        message=self.purchase_failure(MOD0,'not_enough_credits')
        self.assertIn(u'银币不足',message)
        self.assertIn(u'120,000',message)
        state['wallet']['credits']=125000
        self.save(state)
        self.process(MOD0)
        self.assertEqual(self.read()['wallet']['credits'],0)

    def test_occupied_equipment_slot_does_not_consume_the_second_upgrade(self):
        self.process(MOD0)
        ops = port_tiny.loads(port_worker.unblob(MOD0[4:-4]))
        ops[0]['modernizationID'] = 4261597104
        self.assertTrue(port_items.modernization_allowed(port_ships.SHIPS[HAKU], 0, 4261597104))
        raw = struct.pack('<I', 91) + port_changes.blob(port_tiny.dumps(ops)) + MOD0[-4:]
        message = self.purchase_failure(raw, 'mod_slot_occupied')
        self.assertIn(u'第 1 槽已有其他升级品', message)

    def test_later_equipment_failure_rolls_back_the_whole_purchase(self):
        state = self.read()
        state['wallet']['credits'] = 300000
        self.save(state)
        ops = [port_tiny.loads(port_worker.unblob(r[4:-4]))[0] for r in (MOD0, MOD1)]
        raw = struct.pack('<I', 92) + port_changes.blob(port_tiny.dumps(ops)) + MOD0[-4:]
        message = self.purchase_failure(raw, 'not_enough_credits')
        self.assertIn(u'75,000', message)
        state['wallet']['credits'] = 375000
        self.save(state)
        self.process(raw)
        self.assertEqual(self.read()['wallet']['credits'], 0)
        self.assertEqual(dict(self.read()['ships'])[HAKU][3][0][:2],
                         [op['modernizationID'] for op in ops])
        self.process(raw, replay=True)

    def test_slots_and_camouflage_replacement_on_wire(self):
        first = self.process(MOD0)
        second = self.process(MOD1)
        self.assertEqual((first['moneyCR'], second['moneyCR']), (-125000, -250000))
        self.assertEqual(second['changedShips'][HAKU]['slots'][0]['slots'],
                         [[[], 4290957232], [[], 4273131440]])
        self.assertEqual(self.process(PAINT)['storage'][COMMON], 19)
        paint = self.process(PERMANENT)
        self.assertEqual(paint['storage'][COMMON], 20)
        self.assertEqual(paint['moneyGL'], -5000)
        self.assertEqual(paint['hold'][HAKU], {FINISH: 1})
        self.assertEqual(paint['changedShips'][HAKU]['slots'][1]['slots'], [[[], FINISH]])
        slots = dict(self.read()['ships'])[HAKU][3]
        self.assertEqual(slots[0], [4290957232, 4273131440])
        self.assertEqual(slots[1][0], [FINISH])
        before = self.snapshot()
        self.process(PERMANENT, replay=True)
        self.assertEqual(before, self.snapshot())

    def test_enqueue_returns_wait_modal_failure_without_mutation(self):
        before = self.snapshot()
        calls = port_worker.process(self.db, 'dock-1', 152, ENQUEUE)
        self.assertEqual([call['name'] for call in calls], ['onActionFailed'])
        self.assertEqual(struct.unpack('<hh', calls[0]['data'].decode('hex')), (-1, 294))
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
