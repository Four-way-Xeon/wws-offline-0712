# coding: utf-8
"""Exercise clan POSTs, display and persistence without opening any game save."""
from __future__ import unicode_literals
import os
import sqlite3
import sys
import unittest
from copy import deepcopy
from urlparse import parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server'))
import native_bootstrap
import port_changes
import port_clan as clan
import port_ships
import port_store


class TestClan(unittest.TestCase):
    def setUp(self):
        self.s = native_bootstrap.starter(qa=True)
        self.original_day = clan._today
        self.day = 20400
        clan._today = lambda: self.day

    def tearDown(self):
        clan._today = self.original_day

    def post(self, action, **values):
        values.update(action=action, form='xyz')
        params = {str(k): [v.encode('utf-8')] for k, v in values.items()}
        msg = clan.apply(self.s, params)
        self.assertIsInstance(msg, unicode)
        return msg

    def create(self):
        self.post('create', name='远洋舰队', tag='Sea1', about='单人军团')

    def reject(self, action, **values):
        original = deepcopy(self.s)
        self.assertRaises(ValueError, self.post, action, **values)
        self.assertEqual(self.s, original)

    def restore(self):
        db = sqlite3.connect(b':memory:')
        try:
            db.execute('CREATE TABLE dock(id INTEGER PRIMARY KEY,data BLOB NOT NULL)')
            db.execute('CREATE TABLE profile(id INTEGER PRIMARY KEY,credits INTEGER,activeShip INTEGER)')
            port_store.save(db, self.s)
            self.s = port_store.read(db)
        finally:
            db.close()

    def test_create_rename_and_render(self):
        blank = clan.render(self.s, b'abc')
        self.assertIsInstance(blank, unicode)
        self.assertIn('免费创建军团', blank)
        self.assertIn('name="form" value="abc"', blank)
        params = parse_qs(b'action=create&tag=az&name=%E6%B5%B7%E6%B4%8B&about=two+lines')
        clan.apply(self.s, params)
        self.assertEqual(self.s['localClan']['name'], '海洋')
        self.assertEqual(self.s['localClan']['tag'], 'AZ')
        self.reject('create', name='远航', tag='CHN')
        self.post('edit', name='远航', tag='cn01', about='中文介绍\r\n第二行')
        self.restore()
        view = clan.render(self.s, 'abc')
        self.assertIn('[CN01]', view)
        self.assertIn('远航', view)
        self.assertIn('中文介绍\n第二行', view)
        self.assertIn('OfflinePlayer', view)
        self.assertEqual(view.count('action="/roster"'), view.count('name="form" value="abc"'))
        self.post('edit', name='远航', tag='cn01')
        self.assertIn('暂无军团介绍', clan.render(self.s, 'abc'))

    def test_invalid_identity_and_escaped_content(self):
        self.reject('donate', oil='100')
        for tag in ('', 'A', 'ABCDEF', 'A_B', '中文', 'ßA'):
            self.reject('create', name='远航', tag=tag)
        for name in ('', '　', 'A', 'A' * 33, 'A\x00B', 'A\nB'):
            self.reject('create', name=name, tag='CN')
        self.reject('create', name='远航', tag='CN', about='甲' * 161)
        self.assertRaises(ValueError, clan.apply, self.s, {b'action': [b'create', b'create']})
        self.assertRaises(ValueError, clan.apply, self.s, {b'action': [b'\xff']})
        self.post('create', name='A"><script>B', tag='QQ', about='</textarea><script>bad()')
        self.restore()
        view = clan.render(self.s, '"><script>', '<script>X')
        self.assertNotIn('<script>', view)
        self.assertIn('&lt;script&gt;', view)
        self.assertIn('&quot;', view)

    def test_contributions_upgrade_and_sync(self):
        self.create()
        self.reject('claim')
        self.reject('build', facility='dock', level='0')
        self.reject('build', facility='unknown', level='0')
        self.s['wallet']['credits'] = 99999
        self.reject('donate', oil='1000')
        self.reject('donate', oil='-100')
        self.s['wallet']['credits'] = 100000
        before = deepcopy(self.s)
        self.post('donate', oil='1000')
        self.assertEqual(port_changes.changes(before, self.s), {'moneyCR': -100000})
        self.post('build', facility='dry_dock', level='0')
        self.reject('build', facility='dry_dock', level='0')
        self.post('build', facility='dry_dock', level='1')
        self.reject('build', facility='dry_dock', level='2')
        self.restore()
        local = self.s['localClan']
        self.assertEqual((local['oil'], local['contributed'], local['base']), (200, 1000, {'dry_dock': 2}))
        self.post('claim')
        self.assertEqual(self.s['wallet']['credits'], 20000)

    def test_all_benefits_daily_limit_and_recreation(self):
        self.create()
        self.post('donate', oil='700')
        for code in ('dry_dock', 'design_department', 'academy'):
            self.post('build', facility=code, level='0')
        self.restore()
        before = deepcopy(self.s)
        self.post('claim')
        self.assertEqual(port_changes.changes(before, self.s),
                         {'moneyCR': 10000, 'moneyXP': 100, 'moneyELXP': 500})
        self.restore()
        self.reject('claim')
        self.post('disband', confirmTag='SEA1', confirm='yes')
        self.create()
        self.post('donate', oil='100')
        self.post('build', facility='design', level='0')
        self.reject('claim')
        self.day += 2
        before = deepcopy(self.s)
        self.post('claim')
        self.assertEqual(port_changes.changes(before, self.s), {'moneyXP': 100})

    def test_original_upgrade_tree_and_base_rendering(self):
        self.create()
        self.assertEqual(len(clan.FACILITIES), 9)
        view = clan.render(self.s, 'token')
        self.assertEqual(view.count('class="facility"'), 9)
        self.assertEqual(view.count('name="action" value="build"'), 9)
        self.assertNotIn('<script', view)
        self.assertNotIn('http:', view)
        self.assertNotIn('https:', view)
        self.assertIn('0 石油', view)
        for i in range(8):
            self.post('donate', oil='100000')
        self.assertEqual(sum(len(row['levels']) for row in clan.FACILITIES), 40)
        for building in clan.FACILITIES:
            code = building['code']
            for i, stage in enumerate(building['levels']):
                before = self.s['localClan']['oil']
                self.post('build', facility=code, level=str(i))
                self.assertEqual(before - self.s['localClan']['oil'], stage['cost'])
            self.reject('build', facility=code, level=str(len(building['levels'])))
        self.restore()
        self.assertEqual(self.s['localClan']['oil'], 800000 - 782300)
        self.assertEqual(clan.render(self.s, 'nonce').count('已达最高等级'), 9)
        self.assertEqual(clan.modifier(self.s, 'headquarters'), 50)
        self.assertEqual(clan.modifier(self.s, 'university', 10), 5)
        self.assertEqual(clan.modifier(self.s, 'design_department', 8), 25)
        before = deepcopy(self.s['wallet'])
        self.post('claim')
        self.assertEqual(self.s['wallet']['coal'] - before.get('coal', 0), 150)
        self.assertEqual(self.s['wallet']['steel'] - before.get('steel', 0), 15)

    def test_tier_discounts_and_actual_ship_purchase(self):
        self.assertEqual(clan.purchase_cost(self.s, 6, 10000), 10000)
        self.create()
        self.post('donate', oil='100000')
        for i, prices in enumerate(((9000, 10000, 10000), (9000, 9000, 10000), (9000, 9000, 9000),
                                    (8800, 8800, 8800), (8600, 8600, 8600), (8500, 8500, 8500))):
            self.post('build', facility='shipbuilding_factory', level=str(i))
            self.assertEqual(tuple(clan.purchase_cost(self.s, tier, 10000) for tier in (6, 8, 10)), prices)
        self.restore()
        sid, ship = next((sid, v) for sid, v in port_ships.SHIPS.items()
                         if v['level'] == 6 and v['group'] == 'upgradeable' and v['costCR'] > 0)
        self.s['ships'].append((sid, (False, 0, '', [])))
        self.s['wallet']['credits'] = ship['costCR'] * 85 // 100
        port_ships.apply(self.s, 'BuyShip', dict(shipID=sid))
        self.assertEqual(self.s['wallet']['credits'], 0)
        self.assertTrue(dict(self.s['ships'])[sid][0])
        self.post('disband', confirmTag='sea1', confirm='yes')
        self.assertEqual(clan.purchase_cost(self.s, 6, 10000), 10000)

    def test_confirmation_and_disband_no_refund(self):
        self.create()
        self.reject('disband')
        self.reject('disband', confirmTag='SEA1')
        self.reject('disband', confirm='yes', confirmTag='NEW')
        self.post('donate', oil='100')
        self.restore()
        wallet = deepcopy(self.s['wallet'])
        self.post('disband', confirm='yes', confirmTag='sea1')
        self.restore()
        self.assertNotIn('localClan', self.s)
        self.assertEqual(wallet, self.s['wallet'])
        self.reject('edit', name='新名字', tag='NEW')


if __name__ == '__main__':
    unittest.main()
