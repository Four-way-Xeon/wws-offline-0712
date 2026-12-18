"""Synthetic gunnery cases. No login, game files or saved profile needed."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import arena_ballistics as shell
import arena_dispersion as spread


class GunneryTests(unittest.TestCase):
    ammo = dict(bulletMass=400., bulletDiametr=.3, bulletAirDrag=.32, bulletSpeed=800.)
    profile = dict(taperDist=50., minRadius=1., idealRadius=5., idealDistance=200.,
                   delim=.5, radiusOnDelim=.5, radiusOnZero=.25, radiusOnMax=.8,
                   normal=True, sigma=1.8)

    def test_height_transform_round_trip_above_and_below_water(self):
        for h in (-12., -1., 0., 1., 15.):
            self.assertAlmostEqual(h, shell._visual_height(shell._physical_height(h)))

    def test_invalid_shot_is_rejected(self):
        self.assertIsNone(shell.solve_shell(self.ammo, 0., 1., 0.))
        self.assertIsNone(shell.solve_shell(dict(self.ammo, bulletMass=0.), 80., 1., 0.))

    def test_trajectory_reaches_target_and_time_tracks_distance(self):
        arc = shell.solve_shell(self.ammo, 200., 1., 0.)
        self.assertIsNotNone(arc)
        self.assertAlmostEqual(arc.height_at_distance(200.), 0., delta=.002)
        self.assertGreater(arc.height_at_distance(100.), 1.)
        for distance in (0., 50., 100., 190., 200.):
            t = arc.seconds_at_distance(distance)
            self.assertAlmostEqual(arc.distance_at_time(t), distance)
            self.assertAlmostEqual(arc.at_time(t).height, arc.height_at_distance(distance))

    def test_taper_and_max_range(self):
        self.assertEqual(spread.ellipse(self.profile, 0., 200.), (0., 0.))
        self.assertEqual(spread.ellipse(self.profile, 100., 200.), (3., 1.5))
        self.assertEqual(spread.ellipse(self.profile, 300., 200.), (5., 4.))
        self.assertEqual(spread.ellipse(self.profile, 25., 200.)[0], 1.)

    def test_salvo_stays_in_ellipse(self):
        rng = random.Random(1219756)
        for normal in (True, False):
            for _ in range(256):
                x, y = spread.point(rng, (4., 2.), dict(self.profile, normal=normal))
                self.assertLessEqual((x/4.)**2 + (y/2.)**2, 1.)


if __name__ == '__main__':
    unittest.main()
