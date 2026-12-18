# coding: utf-8
"""Isolated 1219756 catalogue, migration and commander tests."""
from copy import deepcopy
import os
import sys
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server'))
import native_bootstrap
import native_msgpack
import port_arena
import port_catalog
import port_crew
import port_items
import port_ships
import port_store
from ship_extensions import CLIENT

MASS, HINDENBURG, LITTORIO = 3332323312, 3361650480, 3552524016


@unittest.skipUnless(port_ships.AZUR_CREWS, 'requires AL assets')
class TestAzur(unittest.TestCase):
    def setUp(self):
        self.s = native_bootstrap.starter(qa=False)
        self.s['wallet'].update(gold=100000, eliteXP=100000)
        self.s['slots'] = 3

    def reload(self):
        self.s = port_store.restore(native_msgpack.dumps(self.s))

    def test_exact_grant_and_trade(self):
        self.assertEqual(set(port_ships.AZUR_CREWS), {MASS, HINDENBURG, LITTORIO})
        for sid, identity, finish in [(HINDENBURG, 3762464560, 4168642480),
                                      (LITTORIO, 3979519728, 4182273968),
                                      (MASS, 3797067760, 4182273968)]:
            previous = deepcopy(self.s)
            self.assertTrue(port_ships.buy_special(self.s,sid))
            diff = port_crew.changes(previous, self.s)
            self.assertEqual(len(diff['addedCrews']),1)
            row, = diff['addedCrews'].values()
            self.assertEqual((row[1],row[4],row[6]),(identity,1,sid))
            self.assertEqual(diff['crewsAssignments'][0],{row[0]:sid})
            self.reload()
            unchanged = deepcopy(self.s)
            self.assertRaises(ValueError,port_ships.buy_special,self.s,sid)
            self.assertEqual(unchanged,self.s)
            self.assertFalse(port_crew.deliver_azur(self.s,sid))
            ship = port_arena.native_ship(self.s,sid)
            self.assertEqual((ship['crew'],ship['camo']),(identity,finish))
            port_items.apply(self.s,'UninstallCamouflage',dict(shipID=sid))
            self.assertEqual(port_arena.native_ship(self.s,sid)['camo'],0)
            port_items.apply(self.s,'InstallPermoflage',dict(shipID=sid,permoflageID=finish))
            self.assertEqual(port_arena.native_ship(self.s,sid)['camo'],finish)
        self.assertEqual(self.s['wallet']['gold'],38500)
        self.assertEqual(self.s['slots'],0)

    def test_retrain_and_prevent_direct_hiring(self):
        port_ships.buy_special(self.s, MASS)
        port_ships.buy_special(self.s, HINDENBURG)
        cid = next(r[0] for r in self.s['crews'][1] if r[1] == 3797067760)
        before = deepcopy(self.s)
        self.assertRaises(ValueError,port_crew.apply,self.s,'HireCrew',
                          dict(shipID=MASS, crewParamsID=3797067760))
        self.assertRaises(ValueError,port_crew.apply,self.s,'AssignCrew',
                          dict(shipID=HINDENBURG, crewID=cid))
        self.assertEqual(before, self.s)
        erie = next(k for k, v in port_ships.SHIPS.items() if v['index']=='PASC001')
        port_crew.apply(self.s, 'AssignCrew', dict(crewID=cid,shipID=erie))
        port_crew.apply(self.s, 'RetrainCrew',
                        dict(specializationShipID=erie,crewID=cid,retrainingType=1))
        self.assertEqual(port_arena.native_ship(self.s,erie)['crew'],3797067760)
        self.assertEqual(next(r[6] for r in self.s['crews'][1] if r[0]==cid),erie)

    def test_one_time_migration_keeps_captain_and_does_not_regrant(self):
        import sqlite3
        import tempfile
        import shutil
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        db_path, prefs = os.path.join(work,'test.db'), os.path.join(work,'empty.xml')
        state = port_store.load_profile(db_path, prefs, qa=False)
        self.assertFalse(state.get('azurDelivered'))
        port_ships.grant_bundle_ship(state, HINDENBURG,4168642480)
        port_crew.apply(state,'HireDefaultCrew',dict(shipID=HINDENBURG))
        cap, rows, maps = state['crews']
        state['crews'] = (len(rows)-len(maps[0]), rows, maps)
        def save():
            conn = sqlite3.connect(db_path)
            try:
                with conn:
                    port_store.save(conn, state)
            finally:
                conn.close()
        save()
        migrated = port_store.load_profile(db_path, prefs, qa=False)
        self.assertEqual(migrated['crews'][2], maps)
        self.assertEqual(migrated['crews'][0], state['crews'][0]+1)
        self.assertEqual(migrated['crews'][1][:-1], rows)
        self.assertEqual(migrated['azurDelivered'],[HINDENBURG])
        state = port_store.load_profile(db_path, prefs, qa=False)
        self.assertEqual(migrated['crews'], state['crews'])
        cid, who = state['crews'][1][-1][:2]
        self.assertEqual(who, 3762464560)
        port_crew.apply(state,'FireCrew',dict(crewID=cid))
        self.assertTrue(port_crew.expire(state,now=9999999999))
        save()
        self.assertEqual(port_store.load_profile(db_path,prefs,qa=False)['crews'][1], rows)

    def test_cannot_grant_while_locked_or_for_a_rental(self):
        self.assertFalse(port_crew.deliver_azur(self.s, MASS))
        port_ships.grant_bundle_ship(self.s, MASS,4182273968)
        for key in ['battleLocked','locked','rents']:
            self.s[key] = {MASS:1}
            self.assertFalse(port_crew.deliver_azur(self.s, MASS))
            del self.s[key]
        self.assertTrue(port_crew.deliver_azur(self.s, MASS))
        self.s.pop('azurDelivered')
        total = len(self.s['crews'][1])
        self.assertTrue(port_crew.deliver_azur(self.s, MASS))
        self.assertEqual(total, len(self.s['crews'][1]))

    def test_catalogue_matches_delivered_content(self):
        cards = {c['key']:c for c in port_catalog.cards(self.s, 'shop')}
        for sid, name in [(HINDENBURG,u'兴登堡'),(LITTORIO,u'利托里奥'),(MASS,u'马萨诸塞')]:
            self.assertIn(name, cards[sid]['name'])
            self.assertIn(port_ships.SHIPS[sid]['index'], cards[sid]['note'])
            self.assertIn(u'0 点', cards[sid]['desc'])
            self.assertIn(u'默认语音', cards[sid]['desc'])
            self.assertIn('0.7.12', cards[sid]['desc'])
        port_ships.buy_special(self.s, MASS)
        after = {c['key']:c for c in port_catalog.cards(self.s,'shop')}[MASS]
        self.assertIn(u'已领取',after['note'])
        self.assertNotIn(u'首购送',after['note'])

    def test_voice_and_portrait_paths(self):
        root = os.path.join(CLIENT,'banks','OfficialMods','Azur_Lane')
        tree = ET.parse(os.path.join(root,'mod.xml'))
        mapping = {}
        for path in tree.iter('Path'):
            info = {s.findtext('Name'):s.findtext('Value') for s in path.findall('StateList/State')}
            if 'CrewName' in info:
                names = [n.text for n in path.findall('FilesList/File/Name')]
                mapping.setdefault(info['CrewName'],[]).append(names)
        self.assertIn('Azur_Hipper',mapping)
        self.assertIn('Azur_Cleveland',mapping)
        for sid, crew in port_ships.AZUR_CREWS.items():
            person = crew['person']
            nation = port_ships.SHIPS[sid]['nation']
            portrait = os.path.join(CLIENT,'gui','crew_commander','base',nation,person+'.png')
            with open(portrait,'rb') as stream:
                self.assertEqual(stream.read(8),'\x89PNG\r\n\x1a\n')
            self.assertGreaterEqual(len(mapping[person]),115)
            clips = set(sum(mapping[person], []))
            self.assertTrue(any('Quick_Commands_Aye_Aye' in f for f in clips))
            self.assertTrue(any('Quick_Commands_Need_Scouting' in f for f in clips))
            for clip in clips:
                self.assertIn(person[5:].lower(),clip.lower())
                with open(os.path.join(root,clip),'rb') as stream:
                    self.assertEqual(stream.read(4),'RIFF')
