"""Native hull waterline contacts and the corresponding battle results."""
import math
import unittest

from test_arena_afterbattle import Battle, results, unpack
from arena_effects import BOT, PLAYER
from arena_fleet import FleetDuel


def face(first,second):
    first.yaw,second.yaw = 0.,math.pi
    first.position = (0.,0.,0.)
    first_bow = max(z for x,z in first.collider.polygon())
    second_bow = min(z for x,z in second.collider.polygon())
    second.position = (0.,0.,first_bow-second_bow+.15)
    for driver in (first,second):
        driver.steer = driver.rudder = 0.
        driver.throttle = 1.
        driver.speed = driver.maximum


class HullContactTests(unittest.TestCase):
    def test_oblique_bow_against_side_slides_even_when_aimed_at_the_centre(self):
        from arena_collision import _sweep
        d = Battle().duel
        a,b = d.player,d.bot
        b.collider.team = a.collider.team
        for degrees,helm in ((20,1.),(40,1.),(60,1.),(70,-.5),(80,-.5)):
            a.yaw,b.yaw = math.radians(degrees),0.
            a.throttle,a.speed = 1.,a.maximum
            a.position = (0.,0.,0.)
            right,left = max(a.collider.polygon()),min(b.collider.polygon())
            b.position = (right[0]-left[0]+.035,0.,right[1]-left[1])
            b.throttle = b.speed = 0.
            d.ship_contacts.touching.clear()
            touched = False
            for tick in xrange(120):
                if tick==10:
                    a.throttle = helm
                old = {a.identity:a.position,b.identity:b.position}
                a.advance(.25)
                b.advance(.25)
                self.assertFalse(d.ship_contacts.resolve([a.collider,b.collider],old,.25))
                if d.ship_contacts.touching:
                    touched = True
                    offset = b.position[0]-a.position[0],b.position[2]-a.position[2]
                    self.assertFalse(_sweep(a.collider.polygon(),b.collider.polygon(),offset,(0.,0.)))
            self.assertTrue(touched,degrees)
            self.assertFalse(d.ship_contacts.touching,degrees)
            self.assertGreater(a.speed*helm,0.)
            self.assertGreater(abs(a.position[2]) if helm>0 else -a.position[0],4.)

    def test_following_a_moving_stern_preserves_the_leaders_speed_and_can_peel_off(self):
        d = Battle().duel
        a,b = d.player,d.bot
        b.collider.team = a.collider.team
        a.yaw = b.yaw = 0.
        a.throttle,a.speed = 1.,a.maximum
        b.throttle,b.speed = 14./b.maximum,14.
        a.position = (0.,0.,0.)
        separation = max(z for x,z in a.collider.polygon())-min(z for x,z in b.collider.polygon())
        b.position = (0.,0.,separation+.03)
        for tick in xrange(20):
            old = {a.identity:a.position,b.identity:b.position}
            if tick==10:
                a.throttle = -.5
            a.advance(.25)
            b.advance(.25)
            self.assertFalse(d.ship_contacts.resolve([a.collider,b.collider],old,.25))
            self.assertAlmostEqual(b.speed,14.)
            self.assertGreaterEqual(b.position[2]-a.position[2],separation-.001)
            if tick<10:
                self.assertAlmostEqual(a.speed,b.speed)
            else:
                self.assertFalse(d.ship_contacts.touching)
        self.assertGreater(b.position[2]-a.position[2],separation+.3)

    def test_glancing_allied_contact_keeps_parallel_motion_across_ticks(self):
        d = Battle().duel
        a,b = d.player,d.bot
        a.yaw = b.yaw = 0.
        width = max(x for x,z in a.collider.polygon())-min(x for x,z in b.collider.polygon())
        a.position = (0.,0.,0.)
        b.position = (width+.15,0.,0.)
        a.speed,b.speed,b.collider.team = 15.,0.,0
        for tick in range(8):
            prev = {PLAYER:a.position,BOT:b.position}
            x,y,z = a.position
            a.position = (x+.25,y,z+1.)
            self.assertEqual(d.ship_contacts.resolve([a.collider,b.collider],prev,.5),[])
            self.assertGreater(a.position[2],z+.85)
        self.assertGreater(a.speed,12.)
        self.assertLess(a.position[0],1.)
        self.assertEqual(b.position,(width+.15,0.,0.))

    def test_contact_from_very_small_stationary_overlap_opens_a_gap(self):
        d = Battle().duel
        a,b = d.player,d.bot
        a.yaw = b.yaw = 0.
        width = max(x for x,z in a.collider.polygon())-min(x for x,z in b.collider.polygon())
        a.position = (0.,0.,0.)
        b.position = (width-.025,0.,0.)
        a.speed = b.speed = 0.
        prev = {PLAYER:a.position,BOT:b.position}
        self.assertEqual(d.ship_contacts.resolve([a.collider,b.collider],prev,.5),[])
        gap = b.position[0]-a.position[0]
        self.assertGreater(gap,width-.025)
        self.assertLess(gap,width+.2)

    def test_duel_head_on_ram_sinks_both_and_keeps_both_native_credits(self):
        battle = Battle()
        d = battle.duel
        d._steer_bot = lambda: None
        d.hp,d.enemy_hp = 1000,1500
        face(d.player,d.bot)
        frames = d.tick(.5)
        self.assertEqual((d.outcome,d.hp,d.enemy_hp),('draw',0,0))
        self.assertEqual(d.player.speed,0.)
        self.assertEqual(d.bot.speed,0.)
        self.assertIn(d.w.method('Avatar','receiveVehicleDeath',[BOT,PLAYER,0]),frames)
        self.assertIn(d.w.method('Avatar','receiveVehicleDeath',[PLAYER,BOT,0]),frames)
        self.assertEqual((d.damage,d.stats['received']),(1500,1000))
        self.assertEqual(d.stats['mainHits'],0)
        players = results.build(battle,battle.finish('draw'))[5]
        own,enemy = (unpack('player',players[key]) for key in (1,-2))
        self.assertEqual(own['damage_ram'],enemy['received_damage_ram'])
        self.assertEqual(enemy['damage_ram'],own['received_damage_ram'])
        self.assertEqual((own['damage_ram'],enemy['damage_ram']),(1500,1000))
        self.assertEqual((own['killer_db_id'],enemy['killer_db_id']),(-2,1))

    def test_allied_contact_stops_hulls_but_parallel_hulls_pass_with_clear_water(self):
        battle = Battle()
        extras = [dict(id=1002,avatar=4,account=-3,name=':Ally:',team=0,ship=battle.bot,
                       position=(0.,0.,0.),yaw=0.)]
        d = FleetDuel(battle.duel.w,battle.ship,battle.bot,battle.duel.air,extras,armored=False)
        d.passive_target = True
        d._npc = lambda state, delta: []
        d.bot.position = (200.,0.,200.)
        ally = d.fleet.ships[1002]
        d.player.yaw = ally.driver.yaw = 0.
        d.player.position = (0.,0.,0.)
        clearance = max(x for x,z in d.player.collider.polygon())-min(x for x,z in ally.collider.polygon())
        ally.driver.position = (clearance+.15,0.,0.)
        d.player.throttle,d.player.speed = 1.,d.player.maximum
        d.tick(.5)
        self.assertGreater(d.player.position[2],0.)
        self.assertFalse(d.ship_contacts.touching)

        face(d.player,ally.driver)
        d.tick(1.)
        self.assertEqual((d.player.speed,ally.speed),(0.,0.))
        self.assertEqual((d.hp,ally.hp),(d.full,ally.full))
        self.assertIn((PLAYER,1002),d.ship_contacts.touching)
        self.assertFalse(d.fleet.damage)
        d.player.throttle,ally.driver.throttle = -.5,-.5
        d.tick(1.5)
        self.assertFalse(d.ship_contacts.touching)
        self.assertLess(d.player.speed,0.)

    def test_final_fleet_ram_records_two_kills_before_settling_draw(self):
        battle = Battle()
        d = FleetDuel(battle.duel.w,battle.ship,battle.bot,battle.duel.air,[],armored=False)
        d._npc = lambda state, delta: []
        battle.duel = d
        d.hp = d.fleet.ships[PLAYER].hp = 1000
        d.enemy_hp = d.fleet.ships[BOT].hp = 1500
        face(d.player,d.bot)
        d.tick(.5)
        self.assertEqual((d.outcome,d.hp,d.enemy_hp),('draw',0,0))
        self.assertEqual((d.fleet.kills[PLAYER],d.fleet.kills[BOT]),(1,1))
        players = results.build(battle,battle.finish('draw'))[5]
        mine,bot = (unpack('player',players[key]) for key in (1,-2))
        self.assertEqual((mine['killer_db_id'],bot['killer_db_id']),(-2,1))
        self.assertEqual((mine['damage_ram'],bot['received_damage_ram']),(1500,1500))
        self.assertEqual((mine['received_damage_ram'],bot['damage_ram']),(1000,1000))
