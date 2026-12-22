"""Small synthetic waterlines. No client, catalog, or replay is required."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT,'server'),os.path.join(ROOT,'tools')]
from arena_air_coast import AirCoast, _cuts, _cell_hit
from arena_terrain_export import air_waterline, decimetres


def plane(cells,columns):
    """One test tile, constant along z and piecewise linear along x."""
    row = [columns.get(x,-25000) for x in range(cells+1)]
    return [cells,air_waterline(row*(cells+1),cells)]


class SyntheticCoastTests(unittest.TestCase):
    def test_decimetres_keep_python2_rounding_and_old_clamp(self):
        for n,k in ((49,0),(50,1),(250,3),(1250,13),(-50,-1),(-250,-3),(-2190,-20)):
            self.assertEqual(decimetres(n),k)

    def test_integer_cuts_include_reverse_and_stationary_segments(self):
        self.assertEqual(_cuts(0.,-1.,0.,0.),[0.,1.])
        self.assertEqual(_cuts(.5,-1.,-2.,0.),[0.,.25,.75,1.])
        self.assertEqual(_cuts(-1.,.2,1.,.1),[0.,1.])

    def test_diagonal_ridge_is_detected_between_water_endpoints(self):
        args = (2.,-2.,-2.,2.,0.,1.,1.,-1.,0.)
        self.assertAlmostEqual(_cell_hit(*(args+(False,))),.25)
        self.assertIsNone(_cell_hit(*(args+(True,))))
        self.assertAlmostEqual(_cell_hit(-2.,2.,2.,-2.,0.,0.,1.,1.,0.,True),.25)
        self.assertIsNone(_cell_hit(1.,-3.,-3.,1.,0.,1.,.1,-.1,0.,False))
        self.assertEqual(_cell_hit(2.,-2.,-2.,2.,0.,0.,0.,0.,0.,False),0.)

    def test_shallow_tiles_preserve_aircraft_depth(self):
        coast = AirCoast({'0,0':plane(128,{32:-250,33:-250})})
        point = (25.,-.14,3.)
        deep = (25.,-.39,3.)
        self.assertIsNone(coast.contact(point,point))
        self.assertEqual(coast.contact(deep,deep),deep)
        self.assertIsNone(coast.contact((0.,-.14,0.),(80.,-.14,0.)))

    def test_signed_tiles_go_both_ways_and_never_skip_a_thin_island(self):
        coast = AirCoast({'-1,-1':plane(256,{128:4000})})
        lo,hi = (-201.,-.14,-20.),(15.,-.14,-20.)
        offset = 100./256.*(4.+.14)/(4.+20.)
        for sign,(a,b) in enumerate(((lo,hi),(hi,lo))):
            x,y,z = coast.contact(a,b)
            self.assertAlmostEqual(x,-50.+(-1 if not sign else 1)*offset)
            self.assertEqual((y,z),(-.14,-20.))
        self.assertIsNone(coast.contact((-10.,-.14,-20.),hi))
        self.assertEqual(coast.contact((-50.,-.14,-20.),lo),(-50.,-.14,-20.))

    def test_exact_chunk_edge_and_empty_ocean(self):
        tile = plane(128,{0:0,128:0})
        coast = AirCoast({'-1,0':tile,'0,0':tile})
        x,y,z = coast.contact((-10.,0.,8.),(10.,0.,8.))
        self.assertAlmostEqual(x,0.,places=12)
        self.assertEqual((y,z),(0.,8.))
        self.assertEqual(coast.contact((0.,0.,8.),(0.,0.,30.)),(0.,0.,8.))
        self.assertIsNone(AirCoast({}).contact((-200.,0.,0.),(300.,0.,0.)))

    def test_lru_is_bounded_and_reloaded_tiles_keep_their_values(self):
        tile = plane(128,{64:4000})
        coast = AirCoast(dict(('%d,0'%k,tile) for k in range(18)))
        for k in list(range(18))+[0]:
            p = (100.*k+50.,-.14,30.)
            self.assertEqual(coast.contact(p,p),p)
        self.assertLessEqual(len(coast.cache),12)
        self.assertIn((0,0),coast.cache)

    def test_wrong_dimensions_do_not_silently_open_the_shore(self):
        point = (0.,0.,0.)
        for tile in ([127,''],[128,air_waterline([1]*9,2)]):
            self.assertRaises(ValueError,AirCoast({'0,0':tile}).contact,point,point)


if __name__=='__main__':
    unittest.main()
