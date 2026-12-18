"""Isolation and behavior of the optional interactive carrier target fixture."""
import os
import unittest
from test_arena_duel import ArenaCodec, Duel, HAKURYU, scene


class PracticeTarget(unittest.TestCase):
    def setUp(self):
        self.saved = dict((k,os.environ.get(k)) for k in
                          ('WWS0712_UI_TEST','WWS0712_QA_PASSIVE','WWS0712_QA_VISION','WWS0712_QA_ARMOR_BELT',
                           'WWS0712_FLEET','WWS0712_QA_FLEET'))
        self.addCleanup(self.restore)

    def restore(self):
        for key,value in self.saved.items():
            if value is None:
                os.environ.pop(key,None)
            else:
                os.environ[key] = value

    def make(self,isolated,passive):
        os.environ['WWS0712_UI_TEST'] = isolated
        os.environ['WWS0712_QA_PASSIVE'] = passive
        return Duel(ArenaCodec(),*scene(HAKURYU))

    def test_daily_profile_cannot_enable_passive_enemy(self):
        for isolated,passive in (('0','1'),('1','0'),('0','0')):
            self.assertFalse(self.make(isolated,passive).passive_target)

    def test_fleet_launcher_and_isolated_qa_modes_have_explicit_separate_flags(self):
        from port_arena import fleet_enabled
        os.environ['WWS0712_FLEET']='0'
        os.environ['WWS0712_QA_FLEET']='1'
        os.environ['WWS0712_UI_TEST']='0'
        self.assertFalse(fleet_enabled())
        os.environ['WWS0712_UI_TEST']='1'
        self.assertTrue(fleet_enabled())
        os.environ['WWS0712_UI_TEST']='0'
        os.environ['WWS0712_FLEET']='1'
        self.assertFalse(fleet_enabled())

    def test_static_target_holds_fire_without_changing_health(self):
        d = self.make('1','1')
        d.air.initial(d.w)
        d.initial()
        original = d.bot.position
        for frame in xrange(480):
            d.tick((frame+1)*.125)
        self.assertEqual(d.bot.position,original)
        self.assertEqual(d.salvos,0)
        self.assertEqual(d.hp,d.full)
        self.assertEqual(d.enemy_hp,d.enemy_full)
        self.assertIsNone(d.outcome)

    def test_far_spawn_requires_all_three_fixture_flags(self):
        from arena_effects import spawn_positions
        os.environ['WWS0712_QA_VISION'] = '1'
        self.make('0','1')
        self.assertEqual(spawn_positions(),((-30.,0.,212.),(-30.,0.,-15.)))
        d = self.make('1','1')
        self.assertEqual(d.player.position,(-250.,0.,300.))
        self.assertEqual(d.bot.position,(250.,0.,-300.))
        d.initial()
        self.assertFalse(d.sight.enemy_visible)

    def test_broadside_mirror_target_requires_isolated_passive_fixture(self):
        import math
        from port_arena import opponent
        os.environ['WWS0712_QA_ARMOR_BELT'] = '1'
        ordinary = self.make('0','1')
        self.assertEqual(ordinary.bot.yaw,0.)
        d = self.make('1','1')
        self.assertEqual(d.bot.yaw,math.pi/2.)
        self.assertEqual(opponent(HAKURYU)['sid'],HAKURYU)


if __name__ == '__main__':
    unittest.main()
