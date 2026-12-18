"""Test native NPC aiming without a display, client or user account."""
import math
import unittest

from test_arena_duel import ArenaCodec, MUSASHI, HAKURYU, scene
from test_arena_fleet import actor, fleet_scene
from arena_effects import BOT, PLAYER, CATALOG, shift
from arena_codec import select
from arena_main_slots import MainSlots, NO_TARGET, shared_target


class MainSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = ArenaCodec()

    def setUp(self):
        self.ship = actor(BOT,0.)
        self.slots = MainSlots(scene(MUSASHI)[0]['guns'])

    def update(self,t,pos,delta=.1,target=PLAYER):
        return self.slots.update(self.w,self.ship,target,pos,delta,t)

    def test_all_modules_have_as_many_anchors_as_client_slots(self):
        for hulls in CATALOG['ships'].values():
            for modules in hulls.values():
                for guns in modules.values():
                    if 'launchers' in guns:
                        continue
                    slots = guns['mainSlots']
                    self.assertEqual(len(slots),guns['count'])
                    for row in slots:
                        self.assertTrue(row[3]>0 and len(row)>=6)
        self.assertEqual(MainSlots(scene(HAKURYU)[0]['guns']).layout,())

    def test_1219756_aim_uses_world_bearing_low_byte_distance_high_byte(self):
        origin = (110.,0.,-120.)
        for yaw,expected in ((0.,128),(math.pi*.5,191),(-math.pi*.5,64)):
            point = shift(origin,yaw,750.5)
            self.assertEqual(shared_target(origin,point),expected | (128<<8))
        self.assertNotEqual(shared_target(origin,(110.,0.,-2000.)),NO_TARGET)
        self.assertEqual(shared_target(origin,(110.,0.,-120.))>>8,0)

    def test_tracks_before_shooting_filters_stern_and_clears_lost_target_once(self):
        point = (0.,0.,300.)
        aim = self.w.property('Vehicle','targetLocalPos',shared_target(self.ship.position,point))
        self.assertEqual(self.update(1.,point),([select(BOT),aim,select()],[]))
        self.assertEqual(self.update(2.,point),([],[0,1]))
        # The same world aim is now behind this hull. Only the rear turret
        # can use it. A change in heading alone needs no duplicate packet.
        self.ship.yaw = math.pi
        self.assertEqual(self.update(3.,point,65.),([],[2]))
        self.assertEqual(self.update(4.,None,target=None),
                         ([select(BOT),self.w.property('Vehicle','targetLocalPos',NO_TARGET),select()],[]))
        self.assertEqual(self.update(5.,None,target=None),([],[]))
        self.assertEqual(self.update(6.,point,target=1002)[1],[])

    def test_slow_turrets_turn_during_reload_and_do_not_instantly_switch_sides(self):
        right,left = (300.,0.,0.),(-300.,0.,0.)
        self.update(0.,right)
        self.assertEqual(self.update(10.,right,10.)[1],[])
        self.assertEqual(self.update(38.,right,28.)[1],[0,1,2])
        out,slots = self.update(38.1,left,target=1002)
        self.assertTrue(out)
        self.assertEqual(slots,[])
        self.assertEqual(self.update(60.,left,21.9,1002)[1],[])
        self.assertEqual(self.update(115.,left,55.,1002)[1],[0,1,2])

    def test_dead_zones_wrapped_full_circle_and_non_contiguous_masks(self):
        self.slots = MainSlots(dict(mainSlots=[[0.,0.,0.,20.,210.,150.],
                                     [0.,0.,0.,20.,0.,0.,[-10.,10.]],
                                     [0.,0.,180.,20.,0.,0.,[-10.,10.]]]))
        point = (0.,0.,300.)
        self.update(0.,point)
        self.assertEqual(self.update(10.,point,10.)[1],[0,2])
        self.assertEqual(self.slots.fire(self.w,self.ship,[0,2]),
                         [select(BOT),self.w.method('Vehicle','shootGuns',[5]),select()])
        self.assertEqual(self.update(20.,(0.,0.,-300.),10.)[1],[1])

    def test_fleet_updates_while_reloading_and_uses_exact_mount_mask_and_origin(self):
        duel = fleet_scene()
        duel.passive_target = False
        state = duel.fleet.ships[1002]
        foe = duel.fleet.ships[BOT]
        state.driver.position = (0.,0.,0.)
        state.driver.yaw = 0.
        state.driver.speed = 0.
        foe.driver.position = (0.,0.,230.)
        foe.driver.speed = 0.
        duel.fleet.ships[2002].hp = 0
        duel.sight.is_spotted = lambda team,other:True
        state.next_shot = 30.
        state.ship = scene(MUSASHI)[0]
        state.main_slots = MainSlots(state.ship['guns'])
        state.torpedoes.launchers = []
        duel.clock = 25.
        packets = duel._npc(state,.1)
        self.assertEqual(len(packets),3)
        self.assertEqual(packets[0],select(state.identity))
        self.assertFalse(state.salvos)
        duel.clock = 29.
        self.assertFalse(duel._npc(state,.1))
        duel.clock = 30.
        events = duel._npc(state,.1)
        self.assertIn(duel.w.method('Vehicle','shootGuns',[3]),events)
        self.assertEqual(state.salvos,1)
        self.assertEqual(len(duel.effects.pending),6)
        self.assertEqual(set(e['origin'][2] for e in duel.effects.pending),
                         set(s[1] for s in state.main_slots.layout[:2]))
        self.assertEqual(state.next_shot,60.)
        foe.driver.position = (230.,0.,0.)
        duel.clock = 31.
        self.assertEqual(len(duel._npc(state,.1)),3)
        self.assertEqual(state.salvos,1)
