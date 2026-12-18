"""Fleet movement through the normal rudder, throttle and objective logic."""
import math
import unittest

from test_arena_fleet import fleet_scene
from test_arena_objectives import Ship
from arena_effects import PLAYER, BOT, distance
from arena_objectives import Objectives, STANDARD, DOMINATION, ARMS_RACE
from arena_navigation import Navigation


class NavigationTests(unittest.TestCase):
    def test_back_and_forth_in_a_cove_is_not_progress(self):
        driver = fleet_scene().bot
        nav = Navigation(driver.identity)
        for tick in xrange(4):
            driver.position = (0.,0.,5.*(tick%2))
            driver.speed = 10. if tick%2 else -10.
            self.assertEqual(nav.stalled(10.*tick,driver),tick==3)

    def test_escape_small_helm_demand_does_not_require_more_than_full_response(self):
        from arena_duel import Driver
        from arena_terrain import for_map
        from BattleDefinitions import map_catalog
        terrain = for_map(map_catalog()['42_Neighbors']['resource'])
        pos = (328.286,0.,-467.297)
        driver = Driver((31.,800.,15.),pos,1.06,1007)
        driver.terrain,driver.shore_clearance = terrain,2.49
        nav = Navigation(driver.identity)
        nav.exit_course = pos,1.047,80.
        nav.exit_drive,nav.last_moving = 1,0.
        driver.rudder = -.18
        self.assertTrue(nav.leave_shore(1.,driver))
        self.assertGreater(driver.throttle,0.)

    def test_escape_real_coves_via_continuous_normal_motion(self):
        from arena_duel import Driver
        from arena_terrain import for_map
        from BattleDefinitions import map_catalog
        for key,x,z,yaw,r in (('47_Sleeping_Giant',-90.,275.,-2.32,2.8),
                              ('42_Neighbors',28.,58.,2.731,2.9),
                              ('42_Neighbors',331.043816,-465.731717,1.047452,2.494744),
                              ('42_Neighbors',-320.,514.,-1.,3.3)):
            spec = map_catalog()[key]
            terrain = for_map(spec['resource'])
            start = x,0.,z
            for motion in ((36.5,610.,4.),(32.,850.,12.),(23.,900.,15.)):
                driver = Driver(motion,start,yaw,1002)
                driver.terrain,driver.bounds,driver.shore_clearance = terrain,spec['playBounds'],r
                nav = Navigation(driver.identity)
                nav.back_off(0.,driver)
                for tick in xrange(1,21*160):
                    if tick%21==1 and not nav.leave_shore(tick/21.,driver):
                        break
                    before = driver.position
                    driver.advance(1./21.)
                    self.assertLess(distance(before,driver.position),.2)
                    self.assertTrue(terrain.water(driver.position,r))
                self.assertIsNone(nav.exit_course)
                self.assertGreater(distance(start,driver.position),16.,(key,x,motion))

    def test_arriving_defender_keeps_underway_inside_the_base(self):
        duel = fleet_scene()
        duel.passive_target = False
        o = duel.objectives = Objectives(STANDARD)
        state = duel.fleet.ships[1002]
        state.driver.position = o.npc_goal(state)
        state.driver.yaw = math.pi*.5
        state.next_shot = 10000.
        for s in duel.fleet.ships.values():
            if s is not state:
                s.driver.position = (500.,0.,-500.)
        start = state.position
        samples = []
        for tick in xrange(1,601):
            duel.clock = tick*.5
            duel._npc(state,.5)
            state.driver.advance(.5)
            if duel.clock>30.:
                samples.append(state.position)
                self.assertGreater(abs(state.speed),1.)
        self.assertGreater(max(distance(start,p) for p in samples),45.)
        inside = [p for p in samples if distance((0.,0.,340.),p)<113.]
        self.assertGreater(len(inside),len(samples)*.75)

    def test_lane_assignment_spreads_even_a_single_spawn_cluster(self):
        o = Objectives(DOMINATION)
        boats = [Ship(team,i) for team in (0,1) for i in xrange(12)]
        for s in boats:
            s.position = (0.,0.,450.*(1.-2.*s.team))
        o.plan_lanes(boats)
        self.assertNotIn(PLAYER,o._lanes)
        for team in (0,1):
            assigned = [o._lanes[s.identity].identity for s in boats if s.team==team and s.identity!=PLAYER]
            self.assertEqual(set(assigned),{0,1,2})
            self.assertLessEqual(max(assigned.count(i) for i in set(assigned)),6)

    def test_pickup_escorts_go_wide_and_replace_a_sunk_runner(self):
        o = Objectives(ARMS_RACE,seed=4)
        boats = [Ship(team,i) for team in (0,1) for i in xrange(12)]
        o.plan_lanes(boats)
        wave = list(o._visible_pickups())
        self.assertEqual(len(wave),2)
        def runners():
            selected = []
            for s in boats:
                if s.team==1 and s.hp:
                    self.assertIsNotNone(o.npc_goal(s))
                    center,radius = o.patrols[s.identity]
                    if radius<90.:
                        selected.append(s)
            return selected
        inside = runners()
        self.assertEqual(len(inside),4)
        self.assertEqual(len(set(o.patrols[s.identity][0] for s in inside)),2)
        inside[0].hp = 0
        o.tick(.5,boats)
        self.assertEqual(len(runners()),4)
        self.assertNotIn(inside[0].identity,o._runners)

    def test_avoidance_uses_allies_and_visible_ships_only(self):
        duel = fleet_scene()
        own,other = [duel.fleet.ships[key] for key in (1002,BOT)]
        other.driver.position = (0.,0.,42.)
        other.driver.speed = 0.
        own.driver.position,own.driver.yaw = (0.,0.,0.),0.
        own.driver.speed = own.maximum*.85
        own.driver.steer,own.driver.throttle = 0.,.85
        nav = own.navigation
        nav.steer(10.,own,[own],[])
        self.assertEqual((own.steer,own.throttle),(0.,.85))
        for allies,seen in (([own],[other]),([own,other],[])):
            own.driver.steer,own.driver.throttle = 0.,.85
            nav.steer(10.,own,allies,seen)
            self.assertNotEqual((own.steer,own.throttle),(0.,.85))

    def test_pinned_hull_reverses_then_recovers_and_passive_fixture_holds(self):
        duel = fleet_scene()
        state = duel.fleet.ships[1002]
        duel.passive_target = False
        state.next_shot = 10000.
        for step in xrange(1,26):
            duel.clock = step
            duel._navigate(state,None,[])
        self.assertLess(state.throttle,0.)
        self.assertEqual(state.position,(100.,0.,100.))
        for step in xrange(26,80):
            duel.clock = step
            duel._navigate(state,None,[])
            state.driver.advance(1.)
        self.assertGreater(state.speed,1.)
        self.assertGreater(distance(state.position,(100.,0.,100.)),10.)
        duel.passive_target = True
        duel._npc(state,.1)
        self.assertEqual((state.steer,state.throttle),(0.,0.))

