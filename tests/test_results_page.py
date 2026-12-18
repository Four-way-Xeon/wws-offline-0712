# coding: utf-8
"""Render the browser views with synthetic data, without opening a socket."""
import copy
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import arena_results
import native_bootstrap
import native_msgpack
import port_art
import port_clan
import port_store
import port_web


class ResultsPageTests(unittest.TestCase):
    def setUp(self):
        self.state = native_bootstrap.starter(qa=True)

    def page(self, name):
        original = copy.deepcopy(self.state)
        rendered = port_web.render(self.state, name, 'test').decode('utf-8')
        self.assertEqual(self.state, original)
        return rendered

    def finish(self, number, outcome='win', sid=None):
        return arena_results.settle(self.state, dict(
            id=number, sid=sid or self.state['activeShip'], outcome=outcome,
            damage=15000, seconds=185, kills=2))

    def test_navigation_and_empty_page(self):
        self.assertIn('results', port_web.PAGES)
        self.assertNotIn('results', port_web.FORM_PAGES)
        for page in port_web.PAGES:
            html = self.page(page)
            if page == 'roster':
                self.assertNotIn('href="/results"', html)
            else:
                self.assertIn('href="/results"', html)
            if page == 'profile':
                self.assertIn('class="results-link" href="/results"', html)
        results = self.page('results')
        self.assertIn(u'<a href="/results" class="selected">近期战绩</a>', results)
        self.assertIn(u'暂无对局记录', results)
        self.assertIn(u'当前战舰', results)
        self.assertNotIn('<form', results)
        self.assertNotIn('/port.js', results)
        for path in re.findall(r'src="(/art/[^"]+)"', results):
            self.assertIn(path, port_art.ART)

    def test_stats_exclude_early_exit_and_truncated_games(self):
        self.finish(1)
        loss = self.finish(2, 'loss')
        win = self.finish(3)
        for i in range(4, arena_results.HISTORY + 2):
            self.finish(i, 'left', native_bootstrap.SHIPS[0])
        self.state = port_store.restore(native_msgpack.dumps(self.state))
        html = self.page('results')
        self.assertIn(u'<small>最近出战</small><b>伊利</b>', html)
        self.assertIn(arena_results.render(self.state), html)
        self.assertEqual(html.count('<tr><td>'), arena_results.HISTORY)
        for key, count in ((u'已结算', 2), (u'胜场', 1), (u'击沉', 4),
                           (u'银币', loss['credits'] + win['credits']),
                           (u'战舰经验', loss['xp'] + win['xp'])):
            self.assertIn(u'<small>{}</small><b>{:,}</b>'.format(key, count), html)

    def test_combat_details_survive_restore_alongside_older_games(self):
        self.finish(1)
        details = dict(received=30102, mainHits=5, torpedoHits=2, bombHits=3,
                       airDamage=3200, sorties=6, planesDown=1, planesLost=2)
        report = dict(id=2, sid=self.state['activeShip'], outcome='win',
                      damage=15000, seconds=185, kills=2, **details)
        reward = arena_results.settle(self.state, report)
        self.assertEqual(self.finish(2)['duplicate'], True)
        self.state = port_store.restore(native_msgpack.dumps(self.state))
        self.assertEqual(self.state['arenaHistory'][0],reward)
        for field in details:
            self.assertEqual(reward[field],details[field])
            self.assertNotIn(field,self.state['arenaHistory'][1])
        html = self.page('results')
        self.assertEqual(html.count('class="arena-detail"'), 1)
        self.assertIn(u'舰载机伤害 <b>3,200</b>',html)
        self.assertIn(u'承受伤害 <b>30,102</b>',html)
        self.assertIn(u'编队出击 <b>6</b>',html)

    def test_invalid_combat_details_never_apply_rewards(self):
        before = copy.deepcopy(self.state)
        for field,value in (('airDamage',121),('received',-1),('sorties',True),
                            ('planesDown',1.5),('planesLost',2**32),('bombHits',[])):
            report = dict(id=1, sid=self.state['activeShip'], outcome='win',
                          damage=120, seconds=185, kills=1)
            report[field] = value
            self.assertRaises(ValueError,arena_results.settle,self.state,report)
            self.assertEqual(self.state,before)

    def test_clan_describes_functioning_bonuses(self):
        self.assertIn(u'经验收益', self.page('roster'))
        port_clan.apply(self.state, dict(action=['create'], tag=['TEST'], name=['Test Clan']))
        html = self.page('roster')
        self.assertIn(u'海军大学增加战舰经验', html)
        self.assertIn(u'设计局增加全局经验', html)
        self.assertIn(u'海军学院增加指挥官经验', html)
        self.assertNotIn(u'其他原版加成仅供查看', html)


if __name__ == '__main__':
    unittest.main()
