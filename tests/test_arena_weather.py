"""Local global-weather scheduling, native messages and fleet sight tests."""
import struct
import unittest

from test_arena_duel import scene,MUSASHI,HAKURYU
from test_arena_fleet import fleet_scene
from arena_air import FLY
from arena_codec import ArenaCodec,select
from arena_consumables import RADAR,SONAR
from arena_effects import PLAYER,BOT,minimap
from arena_weather import Forecast,PRESETS,CYCLONE_MAPS,choose,params
from port_arena import world,map_catalog,LOGIC,DURATION

FAIR = PRESETS['Cloudy']['id']
BAD = PRESETS['Storm_Logic']
PEAK = (1.,BAD['sea'],BAD['air'])


class WeatherCycle(unittest.TestCase):
    def test_presets_match_native_graphics_and_map_rotation(self):
        found = set()
        for key,spec in sorted(map_catalog().items()):
            if not spec['rotation']:
                continue
            eligible = key in CYCLONE_MAPS
            adverse = False
            for seed in xrange(100):
                forecast = choose(spec,9,seed,DURATION)
                self.assertIn(forecast.initial,[p['id'] for p in PRESETS.values()
                                  if not p['adverse'] and p['graphics'] in spec['weather']])
                if forecast.cyclone:
                    self.assertTrue(eligible)
                    self.assertIn(forecast.cyclone['graphics'],spec['weather'])
                    self.assertTrue(300<=forecast.end-forecast.start<=420)
                    found.add(forecast.cyclone['graphics'])
                    adverse = True
                self.assertIsNone(choose(spec,6,seed,DURATION).cyclone)
            self.assertEqual(adverse,eligible,key)
        self.assertEqual(found,{'Snow','Rain','Storm'})

    def test_original_global_ids_are_not_repeated_as_local_effects(self):
        ship,bot,air = scene(MUSASHI)
        w = ArenaCodec()
        snow = PRESETS['Snowstorm']['id']
        weather = Forecast(FAIR,DURATION,opening=snow)
        initial = world(w,ship,bot,1,map_spec=map_catalog()['18_NE_ice_islands'],forecast=weather)
        payload = initial[6]['data'].decode('hex')
        self.assertEqual(payload.count(struct.pack('<I',snow)),1)
        self.assertNotIn(struct.pack('<I',FAIR),payload)
        msg = weather.update(w,LOGIC,None,1)
        self.assertEqual((msg[0],msg[-1]),(select(LOGIC),select()))
        self.assertIn(struct.pack('<IIhh',snow,FAIR,0,30),msg[1]['data'].decode('hex'))
        self.assertFalse(weather.update(w,LOGIC,None,15))
        self.assertTrue(weather.update(w,LOGIC,None,30))
        self.assertIsNone(weather.limits(10))

    def test_normal_schedule_sends_once_and_recovers_after_time_skip(self):
        d = fleet_scene()
        w,s = d.w,d.sight
        f = Forecast(FAIR,DURATION,cyclone=BAD)
        step = lambda t:f.update(w,LOGIC,d,t)
        self.assertFalse(step(119))
        self.assertIn(struct.pack('<Ih',BAD['id'],420),step(120)[1]['data'].decode('hex'))
        self.assertFalse(step(120))
        self.assertFalse(step(419))
        self.assertIsNone(s.weather)
        self.assertIn(struct.pack('<IIhh',FAIR,BAD['id'],420,450),step(420)[1]['data'].decode('hex'))
        step(435)
        self.assertAlmostEqual(s.weather[1],(2000.+BAD['sea'])*.5)
        self.assertIn(w.property('Avatar','weatherParams',params(w,PEAK)),step(450))
        self.assertEqual(s.weather,PEAK)
        self.assertFalse(step(454))
        self.assertTrue(step(660))
        self.assertTrue(step(780))
        step(797)
        self.assertGreater(s.weather[1],BAD['sea'])
        self.assertIn(w.property('Avatar','weatherParams',params(w)),step(812))
        self.assertIsNone(s.weather)
        self.assertFalse(step(1000))

    def test_time_jump_does_not_replay_expired_native_transitions(self):
        d = fleet_scene()
        f = Forecast(FAIR,DURATION,cyclone=BAD)
        msg = f.update(d.w,LOGIC,d,500)
        self.assertEqual(sum(m['id']==65 for m in msg),1)
        self.assertEqual(d.sight.weather,PEAK)
        self.assertIn(struct.pack('<IIhh',BAD['id'],BAD['id'],450,780),msg[1]['data'].decode('hex'))
        msg = f.update(d.w,LOGIC,d,1100)
        self.assertIn(struct.pack('<IIhh',FAIR,FAIR,810,1200),msg[1]['data'].decode('hex'))
        self.assertIsNone(d.sight.weather)

    def test_result_records_actual_initial_preset(self):
        import arena_afterbattle
        from test_arena_afterbattle import Battle,unpack
        b = Battle()
        b.map_spec = map_catalog()['18_NE_ice_islands']
        b.weather = Forecast(FAIR,DURATION,opening=PRESETS['Snowstorm']['id'])
        common = unpack('common',arena_afterbattle.build(b,b.finish('draw'))[3])
        self.assertEqual(common['weather_preset_id'],b.weather.initial)
        self.assertNotEqual(common['weather_preset_id'],b.map_spec['defaultWeatherId'])


class CycloneSight(unittest.TestCase):
    def setUp(self):
        self.d = d = fleet_scene()
        own,ally,enemy,other = [d.fleet.ships[key] for key in (PLAYER,1002,BOT,2002)]
        self.own,self.ally,self.enemy,self.other = own,ally,enemy,other
        for state,gap in ((own,0.),(ally,140.),(enemy,310.),(other,620.)):
            state.driver.position = (0.,0.,gap)
            state.ship = dict(state.ship,visibility=dict(ship=16.,plane=9.))
            d.sight.profiles[state.identity] = state.ship['visibility']
        d.sight.set_weather(PEAK)

    def test_shared_contact_on_minimap_cannot_be_locked_or_targeted(self):
        d,s = self.d,self.d.sight
        d.goal = d.secondary_goal = BOT
        d.vision(True)
        self.assertTrue(s.is_spotted(0,self.enemy))
        self.assertTrue(s.in_view(self.ally,self.enemy))
        self.assertFalse(s.in_view(self.own,self.enemy))
        self.assertFalse(self.enemy.visible)
        self.assertFalse(d.air_contacts()[BOT]['visible'])
        self.assertEqual((d.goal,d.secondary_goal),(0,0))
        data = d.w.method('Avatar','updateMinimapVisionInfo',
                          [[minimap(self.own),minimap(self.ally),minimap(self.enemy),
                            dict(vehicleID=2002,packedData=1<<31)],[]])
        self.assertIn(data,d.vision())
        s.set_weather(None)
        self.assertIn(d.w.method('Avatar','startAppearing',[BOT]),d.vision())
        self.assertTrue(self.enemy.visible)

    def test_fire_bloom_cannot_override_weather_but_own_search_can(self):
        d,s = self.d,self.d.sight
        s.fired(BOT)
        self.assertAlmostEqual(s.limits(self.enemy)[0],7.999992)
        self.assertFalse(s.flags(self.enemy,self.own,[]))
        for kind in (RADAR,SONAR):
            d.consumables.items[kind] = dict(distShip=330.)
            d.consumables.ends[kind] = 5.
            self.assertTrue(s.in_view(self.own,self.enemy))
            self.assertTrue(s.flags(self.enemy,self.own,[])&4)
            d.consumables.ends[kind] = -1.
            self.assertFalse(s.in_view(self.own,self.enemy))
        self.ally.driver.position = (0.,0.,0.)
        self.assertFalse(s.is_spotted(0,self.enemy))
        self.enemy.driver.position = (0.,0.,266.)
        self.assertTrue(s.is_spotted(0,self.enemy))

    def test_bot_is_not_allowed_to_use_a_distant_teammates_lock(self):
        d = self.d
        d.passive_target = False
        d.clock = 50.
        self.enemy.driver.position = (0.,0.,-450.)
        self.other.driver.position = (0.,0.,-140.)
        self.assertTrue(d.sight.is_spotted(1,self.own))
        d._npc(self.enemy,.1)
        self.assertFalse(self.enemy.last_seen)
        self.assertEqual(self.enemy.salvos,0)
        d.sight.set_weather(None)
        d._npc(self.enemy,.1)
        self.assertIn(PLAYER,self.enemy.last_seen)

    def test_original_plane_limit_and_own_plane_exception(self):
        d = fleet_scene(HAKURYU)
        s = d.sight
        s.set_weather(PEAK)
        own,enemy = d.fleet.ships[PLAYER],d.fleet.ships[BOT]
        own.driver.position = (0.,0.,0.)
        enemy.driver.position = (0.,0.,400.)
        enemy.ship = dict(enemy.ship,visibility=dict(ship=16.,plane=14.))
        group = d.air.groups[0]
        group.update(state=FLY,pos=(0.,20.,290.))
        self.assertFalse(s.in_view(own,enemy))
        group.update(pos=(0.,20.,305.))
        self.assertTrue(s.in_view(own,enemy))
        self.assertFalse(s.in_view(d.fleet.ships[1002],enemy))
