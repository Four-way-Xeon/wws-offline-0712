"""Native visible/hidden messages, aircraft spotting and AI information limits."""
import struct
import unittest

from test_arena_duel import ArenaCodec,Duel,HAKURYU,scene
from test_arena_orders import order
from arena_air import (ASSIGN_ORDER,ATTACK_SHIP,ATTACK_GROUND,ATTACK_PLANE,ENEMY_PLANE,
                       POINT,FLY,READY,SAMPLE_INTERVAL,_node,_path)
from arena_effects import BOT,PLAYER,minimap
from arena_consumables import RADAR, SMOKE, SONAR


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.w = ArenaCodec()
        self.d = Duel(self.w,*scene(HAKURYU))
        self.d.initial()
        self.d.air.initial(self.w)
        self.d.sight.profiles = {PLAYER:dict(ship=5.,plane=4.),BOT:dict(ship=5.,plane=4.)}
        self.d.player.position = (0.,0.,0.)
        self.d.bot.position = (0.,0.,300.)

    def test_hidden_contact_does_not_publish_current_position(self):
        d = self.d
        d.goal = BOT
        packets = d.vision()
        self.assertFalse(d.sight.enemy_visible)
        self.assertEqual(d.goal,0)
        self.assertIn(self.w.method('Avatar','startDissapearing',[BOT]),packets)
        self.assertIn(self.w.property('Vehicle','uiEnabled',0),packets)
        self.assertIn(self.w.method('Avatar','onVisibilityChanged',[0]),packets)
        # Decode the sentinel directly: a hidden target never carries its x/z.
        data = packets[-1]['data'].decode('hex')
        self.assertEqual(struct.unpack('<II',data[-9:-1]),(BOT,1<<31))
        again = d.vision()
        self.assertNotIn(self.w.method('Avatar','startDissapearing',[BOT]),again)

    def test_fitted_active_sensor_reveals_ship_only_within_range_and_duration(self):
        from test_arena_duel import AirWing, cell, native_ship, opponent
        from port_ships import _unfitted
        sid = 4273911792  # Des Moines fitted with Surveillance Radar or Hydroacoustic Search.
        for kind,slot,ability in ((RADAR,2,4274167728),(SONAR,1,4285702064)):
            row = _unfitted(True)
            row[3][2] = ([0]*slot+[ability],0)
            ship = native_ship(dict(ships=[(sid,row)],crews=(0,[],({},))),sid)
            d = Duel(self.w,ship,opponent(sid),AirWing(sid,row))
            d.clock = 10.
            d.player.position = (0.,0.,0.)
            d.sight.profiles[BOT] = dict(ship=1.,plane=0.)
            spec = ship['consumables'][kind]
            d.bot.position = (0.,0.,spec['distShip']+1.)
            token = self.w.method('Vehicle','consumableUsed',[kind,spec['workTime']])
            self.assertIn(token,d.handle(21,cell('B',kind)))
            self.assertFalse(d.sight.flags(d.bot,d.player,[]))
            d.bot.position = (0.,0.,spec['distShip']-1.)
            self.assertEqual(d.sight.flags(d.bot,d.player,[]),4)
            self.assertIn(self.w.method('Avatar','startAppearing',[BOT]),d.vision())
            d.clock += spec['workTime']
            self.assertIn(self.w.method('Avatar','startDissapearing',[BOT]),d.vision())
            self.assertFalse(d.handle(21,cell('B',kind)))

    def test_smoke_hides_ship_until_radar_or_proximity(self):
        d = self.d
        smoke = dict(radius=20.,height=15.,workTime=0.,startDelayTime=2.,
                     lifeTime=10.,spawnPointEffect='',livePointEffect='')
        d.sight.profiles[BOT].update(ship=12.,smoke=2.,gunSmoke=8.)
        d.smoke.start(BOT,0.,d.bot.position,smoke)
        self.assertEqual(d.sight.flags(d.bot,d.player,[]),1)
        d.clock = 2.
        d.smoke.tick(d.clock,{BOT:d.bot.position})
        self.assertFalse(d.sight.flags(d.bot,d.player,[]))
        group = dict(d.air.groups[0],state=FLY,pos=d.bot.position)
        self.assertFalse(d.sight.flags(d.bot,d.player,[group]))
        d.consumables.items[RADAR] = dict(distShip=330.)
        d.consumables.ends[RADAR] = 3.
        self.assertEqual(d.sight.flags(d.bot,d.player,[]),4)
        d.clock = 3.
        d.player.position = (0.,0.,245.)
        self.assertTrue(d.sight.flags(d.bot,d.player,[]) & 8)

    def test_hydro_reveals_enemy_torpedo_once_at_its_live_position(self):
        from arena_effects import packets
        d = self.d
        d.effects.torpedo_visible = d.sight.torpedo_visible
        d.bot.position = (0.,0.,300.)
        item = 4293280464
        pending = d.effects.trails(0.,BOT,(0.,0.,120.),3.14159265359,item,10.,0.,1,100,0.,'ship',200.)
        self.assertFalse(pending)
        d.consumables.items[SONAR] = dict(distShip=0.,distTorpedo=100.)
        d.consumables.ends[SONAR] = 5.
        self.assertFalse(d.effects.resolve(1.,d.player,d.bot)[0])
        event = d.effects.pending[0]
        position = tuple(p+v*3. for p,v in zip(event['point'],event['vector']))
        expected = packets(self.w,trails=[dict(event['trail'],pos=position)])
        self.assertEqual(d.effects.resolve(3.,d.player,d.bot)[0],expected)
        self.assertFalse(d.effects.resolve(4.,d.player,d.bot)[0])

    def test_aircraft_reveal_and_landing_loses_contact(self):
        d,a = self.d,self.d.air
        d.vision()
        g = a.groups[0]
        g.update(state=FLY,pos=(0.,20.,280.))
        packets = d.vision()
        self.assertTrue(d.sight.enemy_visible)
        self.assertIn(self.w.method('Avatar','startAppearing',[BOT]),packets)
        marker = packets.index(self.w.property('Vehicle','uiEnabled',1))
        # Discovery must create native MapPosition before ShipMarker.show.
        self.assertIn(self.w.method('Avatar','updateMinimapVisionInfo',
                      [[minimap(d.player),minimap(d.bot)],[]]),packets[:marker])
        self.assertEqual(d.sight.own_flags,0)
        g['state'] = READY
        packets = d.vision()
        self.assertFalse(d.sight.enemy_visible)
        self.assertIn(self.w.method('Avatar','startDissapearing',[BOT]),packets)

    def test_bot_cannot_shoot_unspotted_player_but_enemy_aircraft_can_spot(self):
        d,a = self.d,self.d.air
        d.clock = 40.
        self.assertFalse(d._bot_fire())
        self.assertEqual(d.salvos,0)
        g = a.groups[0]
        a.patrol = dict(plane_id=(1<<32)|BOT,icon=g['icon'],pos=(0.,20.,10.),count=3)
        d.vision()
        self.assertEqual(d.sight.own_flags,2)
        self.assertTrue(d._bot_fire())
        # A new sighting first drives the native aim. A gun already facing
        # aft will become ready before the forward turrets can traverse.
        self.assertEqual(d.salvos,0)
        for i in xrange(80):
            d.clock += .1
            d._bot_fire()
            if d.salvos:
                break
        self.assertEqual(d.salvos,1)

    def test_automatic_order_rejects_hidden_ship_manual_point_remains_valid(self):
        d,a = self.d,self.d.air
        d.vision()
        self.assertFalse(a.handle(self.w,ASSIGN_ORDER,order(2,ATTACK_SHIP)))
        self.assertTrue(a.handle(self.w,ASSIGN_ORDER,order(2,ATTACK_GROUND,POINT,0,0.,300.,0)))

    def test_bot_search_uses_last_contact_instead_of_current_hidden_position(self):
        d = self.d
        d.player.position = (0.,0.,200.)
        d.vision()
        self.assertEqual(d.sight.last_player,(0.,0.,200.))
        d.player.position = (500.,0.,0.)
        d.vision()
        targets = []
        d.bot.point_at = targets.append
        d.clock = 40.
        d._steer_bot()
        self.assertEqual(targets,[(0.,0.,200.)])

    def test_actual_shot_reveals_until_native_weather_bloom_expires(self):
        d = self.d
        d.sight.profiles[BOT].update(gunPlane=4.)
        d.clock = 30.
        self.assertFalse(d.sight.flags(d.bot,d.player,[]))
        d.sight.fired(BOT)
        self.assertTrue(d.sight.flags(d.bot,d.player,[]))
        d.clock = 50.01
        self.assertFalse(d.sight.flags(d.bot,d.player,[]))
        # Merely aiming or holding a weapon after bloom ends cannot reveal it.
        d.goal = BOT
        self.assertFalse(d.sight.flags(d.bot,d.player,[]))

    def test_fire_bloom_uses_fitted_hull_additions_and_excludes_flood(self):
        d = self.d
        d.sight.profiles[BOT].update(fireShip=2.,firePlane=3.)
        d.enemy_fires.until[0] = 10.
        self.assertEqual(d.sight.limits(d.bot),(7.,7.))
        d.clock = 11.
        d.enemy_fires.flood_until = 30.
        self.assertEqual(d.sight.limits(d.bot),(5.,4.))

    def test_unseen_patrol_paths_are_private_and_reacquisition_preserves_strength(self):
        d,a = self.d,self.d.air
        g = a.groups[0]
        patrol = dict(plane_id=(1<<32)|BOT,icon=g['icon'],pos=(500.,g['height'],500.),
                      yaw=0.,team=1,loaded=False,count=2,published=False)
        a.patrol = patrol
        out = []
        a._sync_patrol_visibility(self.w,out)
        _path(self.w,out,patrol,(510.,g['height'],500.),.5)
        self.assertFalse(out)
        self.assertEqual(patrol['pos'][0],510.)
        self.assertFalse(a.handle(self.w,ASSIGN_ORDER,order(0,ATTACK_PLANE,ENEMY_PLANE,patrol['plane_id'])))
        pos,yaw = patrol['pos'],patrol['yaw']
        g.update(state=FLY,pos=(500.,g['height'],500.))
        a._sync_patrol_visibility(self.w,out)
        self.assertTrue(patrol['published'])
        self.assertTrue(patrol['registered'])
        self.assertEqual(patrol['count'],2)
        self.assertEqual((patrol['pos'],patrol['yaw']),(pos,yaw))
        self.assertIn(self.w.method('Avatar','receive_updateSquadron',[
            patrol['plane_id'],0.,[_node(pos,yaw),_node(pos,yaw,SAMPLE_INTERVAL)]]),out)
        out = []
        a._sync_patrol_visibility(self.w,out)
        self.assertFalse(out)
        g['state'] = READY
        out = []
        a._sync_patrol_visibility(self.w,out)
        self.assertIn(self.w.method('Avatar','receive_removeSquadron',[patrol['plane_id']]),out)
        self.assertFalse(patrol['registered'])
        self.assertEqual(patrol['count'],2)
        out = []
        a._sync_patrol_visibility(self.w,out)
        self.assertFalse(out)
