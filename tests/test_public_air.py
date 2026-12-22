"""Synthetic checks for the carrier formulas, independent of installed catalogs."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import arena_air_model as air


class AirPatternTests(unittest.TestCase):
    def test_random_aim_inside_each_assigned_lane(self):
        rng = random.Random(712)
        for width in (8., 23., 87.):
            for count in range(1, 9):
                for rank in range(count):
                    samples = [air.lane_offset(rng, rank, count, width) for _ in range(100)]
                    middle = (.5*(count-1)-rank)*width/count
                    self.assertLess(min(samples), middle)
                    self.assertGreater(max(samples), middle)
                    self.assertLessEqual(max(abs(x-middle) for x in samples), width/(2*count))

    def test_bomb_counts_are_rounded_per_squadron(self):
        rng = random.Random(12)
        total = 0
        for _ in range(1000):
            points = air.bomb_offsets(rng, 7, (2., 8.), (.4, .3), .6)
            self.assertEqual(len(points), 7)
            self.assertTrue(all((x/2.)**2+(z/8.)**2 <= 1. for x,z in points))
            inner = sum((x/.8)**2+(z/2.4)**2 <= 1. for x,z in points)
            self.assertIn(inner, (4,5))
            total += inner
        self.assertAlmostEqual(total/7000., .6, delta=.009)

    def test_fixed_seed_scales_the_same_drop(self):
        small, big = [air.bomb_offsets(random.Random(1), 9, size, (.5,.5), .33)
                      for size in ((2.,3.),(4.,6.))]
        self.assertEqual([(2*x,2*z) for x,z in small], big)

    def test_no_inner_data_and_single_plane(self):
        self.assertEqual(len(air.bomb_offsets(random.Random(7), 1, (3.,5.), None, 0.)), 1)
        self.assertEqual(air.bomb_offsets(random.Random(7), 0, (3.,5.), None, 0.), [])

    def test_torpedo_clock(self):
        self.assertEqual(air.torpedo_clock(10., 4., 1.3), (17./7, 16./7, 1.3+1./7))
        self.assertEqual(air.torpedo_clock(1., 30., 0.), (0., 0., 0.))


class AirCombatTests(unittest.TestCase):
    def test_contact_rate_and_ammunition_are_independent(self):
        self.assertEqual(air.fighter_contact(.5, .25, 4, .75, 15.), (.25,.05))
        self.assertEqual(air.fighter_contact(.5, 20., 4, .75, 15.), (.5,.1))
        self.assertEqual(air.fighter_contact(.5, 20., 2, .75, 15.), (.5,.05))
        self.assertEqual(air.fighter_contact(-.5, 20., 4, .75, 15.), (0.,0.))

    def test_splitting_elapsed_time_keeps_losses_and_remainder(self):
        def simulate(step):
            group = dict(count=30)
            rng = random.Random(72)
            for i in range(int(20/step)):
                n = air.losses(group,'fight',step*.8,air.FIGHT_RATE,rng)
                group['count'] -= n
            return group
        a,b = simulate(1.),simulate(.125)
        self.assertEqual(a['count'],b['count'])
        self.assertAlmostEqual(a['fight'],b['fight'])

    def test_no_exposure_no_loss_and_no_overkill(self):
        rng = random.Random(1)
        state = dict(count=2)
        self.assertEqual(air.losses(state,'fight',0.,1.,rng),0)
        self.assertNotIn('fight',state)
        self.assertEqual(air.losses(state,'fight',100.,1.,rng),2)


if __name__ == '__main__':
    unittest.main()
