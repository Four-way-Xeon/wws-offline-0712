"""Integration regressions for the imported XI profiles. No on-disk accounts."""
import unittest

from test_arena_duel import ArenaCodec, Duel, cell, scene, SHIPS
from arena_ballistics import _elevation_cache
from arena_superships import SPECIAL, ALTERNATE, needs_armor_rules
from port_ships import SUPERSHIPS

CODES = {SHIPS[key]['index']: key for key in SUPERSHIPS}


@unittest.skipUnless(CODES, 'requires the XI package')
class XiActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = ArenaCodec()

    def duel(self, code):
        return Duel(self.w, *scene(CODES[code]))

    def test_nose_wave_uses_a_single_centered_native_anchor(self):
        import json
        import os
        import xml.etree.ElementTree as ET
        from ship_extensions import SERVER_DATA, CLIENT
        with open(SERVER_DATA,'rb') as f:
            assets = json.load(f)['assets']
        for code,sid in CODES.items():
            placements = []
            for path in assets[str(sid)]:
                if not path.endswith('_ports.visual'):
                    continue
                root = ET.parse(os.path.join(CLIENT,*path.split('/')))
                for node in root.iter('node'):
                    if node.findtext('identifier')=='HP_NoseWave_Speed':
                        self.assertTrue(path.endswith('_MidFront_ports.visual'),code)
                        placements.append(tuple(map(float,node.findtext('transform/row3').split())))
            self.assertEqual(placements,[(0.,0.,0.)],code)

    def test_xi_profile_counts_and_ability_isolation(self):
        self.assertEqual(len(CODES), 23)
        counts = dict(burst=0, instructions=0, alternate=0, passive=0, combined=0)
        for code in CODES:
            d = self.duel(code)
            a = d.xi
            for which in ('burst', 'instructions', 'alternate'):
                counts[which] += bool(getattr(a, which))
            counts['passive'] += not a.keys
            counts['combined'] += a.keys == 'FG'
            self.assertEqual(bool(a.initial()), bool(a.keys), code)
            self.assertEqual(len(a._hud().split('|')), 17)
            self.assertEqual(a._hud().split('|')[16], code)
            self.assertEqual(a.tick(), [])
            if not a.keys:
                self.assertEqual(a.change(SPECIAL), [])
                self.assertEqual(a.change(ALTERNATE), [])
        self.assertEqual(counts, dict(burst=7, instructions=6, alternate=2,
                                      passive=9, combined=1))
        required = {code for code, sid in CODES.items() if needs_armor_rules(sid)}
        self.assertEqual(required, {'PFSC111', 'PBSC111', 'PASC011', 'PRSD111'})
        self.assertFalse(needs_armor_rules(None))

    def test_conde_effects_and_hud_on_same_seed(self):
        aim = (90., 0., -50.)

        def sample(burst):
            _elevation_cache.clear()
            d = self.duel('PFSC111')
            self.assertTrue(d.effects.armored)
            d.effects.dispersion_rng.seed(717)
            d.cursor[0] = aim
            if burst:
                d.handle(21, cell('B', SPECIAL))
                d.handle(21, cell('B', SPECIAL))
                self.assertTrue(d.xi.burst_selected)
            d.handle(15, cell())
            self.assertEqual(len(d.effects.pending), 12)
            return d

        self.addCleanup(_elevation_cache.clear)
        base, boosted = sample(False), sample(True)
        for before, after in zip(base.effects.pending, boosted.effects.pending):
            self.assertEqual(before['boosted']['alphaPiercingHE'], 40.)
            self.assertEqual(after['boosted']['alphaPiercingHE'], 50.)
            for i in (0, 2):
                self.assertAlmostEqual((before['point'][i] - aim[i]) * .8,
                                       after['point'][i] - aim[i], 5)
        a = boosted.xi
        self.assertEqual(a.secondary_modifiers(), {'GSPenetrationCoeffHE': 1.25})
        self.assertEqual(a._hud().split('|')[7:12], ['1', '2', '1', '52', '51.5'])
        boosted.clock = 1.49
        a.tick()
        self.assertEqual(len(boosted.effects.pending), 12)
        a.change(SPECIAL)
        self.assertTrue(a.burst_selected)
        boosted.clock = 1.5
        a.tick()
        self.assertEqual(len(boosted.effects.pending), 24)
        self.assertEqual(boosted.gun_ready, [51.5] * 3)
        self.assertEqual(a._hud().split('|')[9:11], ['0', '50'])
        boosted.clock = 2.
        a.change(SPECIAL)
        self.assertFalse(a.burst_selected)
        self.assertFalse(a.secondary_modifiers())
        self.assertEqual(boosted.gun_ready, [51.5] * 3)
        fresh = self.duel('PFSC111').xi
        self.assertFalse(fresh.burst_selected)
        self.assertEqual(fresh._hud().split('|')[9:12], ['0', '0', '0.0'])

    def test_all_burst_timers_cancel_on_death(self):
        for code in CODES:
            d = self.duel(code)
            a = d.xi
            if not a.burst:
                continue
            a.change(SPECIAL)
            d.cursor[0] = (90., 0., -50.)
            d.handle(15, cell())
            self.assertEqual(len(a.pending), a.burst['shotsCount'] - 1, code)
            count = len(d.effects.pending)
            d.hp, d.clock = 0, 100.
            self.assertFalse(a.tick())
            self.assertFalse(a.pending)
            self.assertEqual(len(d.effects.pending), count)
            self.assertFalse(a.change(SPECIAL))

    def test_all_instruction_profiles_gain_decay_activate_and_expire(self):
        for code in CODES:
            d = self.duel(code)
            a = d.xi
            if not a.instructions:
                continue
            a.change(SPECIAL)
            self.assertFalse(a.modifiers())
            d.stats['mainHits'] += 1
            a.tick()
            self.assertAlmostEqual(a.progress, a.gains['main_gun_hit'])
            if 'atba_hit' in a.gains:
                d.stats['secondaryHits'] += 2
                a.tick()
                self.assertAlmostEqual(a.progress, a.gains['main_gun_hit'] + 2*a.gains['atba_hit'])
            if 'default' in a.gains:
                d.effects.potential = a.potential_step * 3
                a.tick()
                self.assertAlmostEqual(a.progress, a.gains['main_gun_hit'] + 3*a.gains['default'])
            before = a.progress
            d.clock = a.decay_at
            a.tick()
            self.assertAlmostEqual(a.progress, max(0., before - a.instructions['decrementCount']))
            d.stats['mainHits'] += 100
            a.tick()
            self.assertEqual(a.progress, 100.)
            a.change(SPECIAL)
            self.assertEqual(a.progress, 0.)
            self.assertEqual(a.modifiers(), a.instructions['modifiers'])
            self.assertEqual(int(a._hud().split('|')[3]), a.instructions['boostDuration'])
            d.stats['mainHits'] += 50
            d.clock = a.ends - .1
            a.tick()
            self.assertEqual(a.progress, 0.)
            self.assertEqual(a._hud().split('|')[3], '1')
            d.clock = a.ends
            a.tick()
            self.assertFalse(a.modifiers())
            self.assertEqual(a.progress, 0.)
            self.assertEqual((d.player.instruction_speed, d.air.instruction_aa), (1., 1.))

    def test_two_g_profiles_and_independent_f(self):
        for code, keys, near, far in (('PWSD111', 'G', 15., 8.), ('PJSD111', 'FG', 12., 20.)):
            d = self.duel(code)
            a = d.xi
            self.assertEqual(a.keys, keys)
            self.assertEqual(float(a._hud().split('|')[13]), near)
            d.handle(21, cell('B', ALTERNATE))
            self.assertEqual(a.tube_index, 1)
            self.assertEqual(float(a._hud().split('|')[13]), far)
            self.assertEqual(a.change(ALTERNATE), [])
            a.change(SPECIAL)
            self.assertEqual(a.burst_selected, 'F' in keys)
            d.clock = .2
            a.change(ALTERNATE)
            self.assertEqual(a.tube_index, 0)
            self.assertTrue(d.tube_ready)
            for time in d.tube_ready:
                self.assertAlmostEqual(time, d.clock + d.torp_reload * d.player.reload_factor)
