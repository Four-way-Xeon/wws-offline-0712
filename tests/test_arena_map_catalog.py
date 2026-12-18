from collections import Counter
import json
import math
import os
import unittest


PATH = os.path.join(os.path.dirname(__file__), '..', 'server', 'data', 'arena_maps.json')


class MapCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PATH, 'rb') as source:
            data = json.load(source)
        cls.build = data['build']
        cls.maps = data['maps']

    def test_non_dock_geometry_and_artwork(self):
        self.assertEqual(self.build, 1219756)
        self.assertEqual(len(self.maps), 41)
        for key, row in self.maps.items():
            self.assertEqual(row['key'], key)
            self.assertEqual(row['resource'], 'spaces/' + key)
            self.assertEqual(row['artwork']['minimap'], row['resource'] + '/minimap.png')
            self.assertEqual(row['artwork']['minimapWater'], row['resource'] + '/minimap_water.png')
            xmin, zmin, xmax, zmax = row['playBounds']
            txmin, tzmin, txmax, tzmax = row['terrainBounds']
            self.assertTrue(txmin <= xmin < xmax <= txmax, key)
            self.assertTrue(tzmin <= zmin < zmax <= tzmax, key)
            if row['defaultWeatherId']:
                self.assertIn(row['defaultWeatherId'], row['weather'].values())

    def test_islands_signed_chunk_coordinates_and_authored_layout(self):
        islands = self.maps['34_OC_islands']
        self.assertEqual(islands['playBounds'], [-400, -400, 400, 400])
        self.assertEqual(islands['terrainBounds'], [-600, -600, 600, 600])
        self.assertEqual(Counter(s['team'] for s in islands['spawns']), {0: 15, 1: 15})
        self.assertEqual(len({tuple(s['position']) for s in islands['spawns']}), 30)
        standard = islands['layouts']['standard']
        self.assertEqual([(p['position'], p['team'], p['radius'], p['captureTime']) for p in standard],
                         [([150.0, 0.0, 74.9999], 0, 100.0, 180), ([-150.0, 0.0, -75.0], 1, 100.0, 180)])
        domination = islands['layouts']['domination']
        self.assertEqual([p['position'] for p in domination], [[0, 0, -160], [0, 0, 0], [0, 0, 160]])
        self.assertTrue(all(p['radius'] == 80 and p['captureTime'] == 45 for p in domination))

    def test_arms_race_candidates_come_from_powerup_objects(self):
        for key in ('18_NE_ice_islands', '44_Path_warrior'):
            row = self.maps[key]
            candidates = row['layouts']['arms_race']
            self.assertEqual(len(candidates), 34)
            positions = {tuple(c['position']) for c in candidates}
            self.assertEqual(len(positions), len(candidates))
            self.assertTrue(all(c['tag'] == 'PowerUP' and c['radius'] == 40 for c in candidates))
            self.assertEqual(sum(z > 0 and (x, y, -z) in positions for x, y, z in positions), 14)

    def test_random_rotation_covers_every_numbered_map(self):
        special_scenes = {'i01_tutorial', 'r01_military_navigation', 's01_NavalBase',
                          's02_Naval_Defense', 's03_Labyrinth', 's05_Dunkirk', 's06_Atoll',
                          's07_Advance', 's09_LePVE', 's10_USS_CL'}
        self.assertEqual({key for key, row in self.maps.items() if not row['rotation']},
                         special_scenes)
        for key, row in self.maps.items():
            for mode, band in row['rotation'].items():
                self.assertTrue(1 <= band[0] <= band[1] <= 11, (key, mode))
                self.assertIn(mode, row['layouts'], key)
                if mode == 'standard':
                    self.assertEqual([p['team'] for p in row['layouts'][mode]], [0, 1], key)
                if mode == 'domination':
                    self.assertIn(len(row['layouts'][mode]), (3, 4), key)
        for key in ('33_new_tierra', '34_OC_islands'):
            self.assertEqual(self.maps[key]['rotation']['domination'], [1, 3])
        north_lights = self.maps['35_NE_north_winter']['layouts']['domination']
        self.assertEqual(Counter(p['team'] for p in north_lights), {-1: 2, 0: 1, 1: 1})

    def test_arms_race_pool_and_capture_center(self):
        authored = {'18_NE_ice_islands', '37_Ridge', '44_Path_warrior'}
        generated = {'16_OC_bees_to_honey', '22_tierra_del_fuego', '45_Zigzag', '47_Sleeping_Giant'}
        self.assertEqual({key for key, row in self.maps.items() if 'arms_race' in row['rotation']},
                         authored | generated)
        for key in authored | generated:
            row = self.maps[key]
            self.assertEqual(row['rotation']['arms_race'], [9, 11], key)
            self.assertEqual(bool(row['layouts']['arms_race']), key in authored, key)
            center = row['armsRaceCenter']
            xmin, zmin, xmax, zmax = row['playBounds']
            x, _, z = center['position']
            self.assertGreater(center['radius'], 0, key)
            self.assertTrue(xmin + center['radius'] <= x <= xmax - center['radius'], key)
            self.assertTrue(zmin + center['radius'] <= z <= zmax - center['radius'], key)

    def test_capture_layout_circles_do_not_overlap(self):
        for key, row in self.maps.items():
            for mode in ('standard', 'domination'):
                points = row['layouts'].get(mode, [])
                for index, first in enumerate(points):
                    x, _, z = first['position']
                    for second in points[index + 1:]:
                        sx, _, sz = second['position']
                        # Native transform rounding can leave nominally tangent circles <1 mm apart.
                        self.assertGreaterEqual(math.hypot(x - sx, z - sz) + 0.001,
                                                first['radius'] + second['radius'], (key, mode))


if __name__ == '__main__':
    unittest.main()
