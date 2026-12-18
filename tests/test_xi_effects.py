"""Runtime checks for the visuals embedded in the 1219756 overlay (Python 2)."""
import sys
import unittest

import test_xi_controls as controls
from native_xi_effects import VEHICLE

Obj = controls.Obj


class DisplayTests(unittest.TestCase):
    # Reuse the shipped avatar, input and ModsAPI test doubles.
    module = controls.XiClientTests.module.im_func
    setUp = controls.XiClientTests.setUp.im_func
    key = controls.XiClientTests.key.im_func

    def statusFor(self, code, mode, seconds=0, duration=0, active=False, keys='F'):
        msg = '%s|%s|0.0|%s|%s|-1|0|%d|3|0|0|0.0|0|0|0|0.0|%s' % (
            keys, mode, seconds, duration, int(active), code)
        self.player.onChatMessage(0, 'offline_xi', '', msg)

    def stage(self):
        self.nodes, self.detached, self.created = {}, [], []
        def node(name):
            data = Obj(attach=lambda art: None, detach=self.detached.append)
            self.nodes[name] = data
            return data
        def model(path, graph):
            result = Obj(path=path, graph=graph, root=Obj())
            self.created.append(result)
            return result
        class Vec(object):
            def __sub__(self, other): return self
            def __add__(self, other): return self
            def __mul__(self, factor): return self
            def distSqrTo(self, other): return 1.
            def dot(self, axis): return 1.
        class Mat(object):
            def __init__(self, *args): self.translation = Vec()
            def applyToAxis(self, i): return Vec()
            def noop(self, *args): pass
            postMultiply = setScale = setRotateX = setRotateZ = invert = noop
        self.module('Math', Matrix=Mat)
        sys.modules['BigWorld'].Model = model
        sys.modules['BigWorld'].camera = lambda: Obj(invViewMatrix=Mat())
        self.hull = Obj(graph=object(), node=node)
        self.vehicle = Obj(isAlive=True, isDestroyed=False,
                           components=Obj(hull=Obj(compositeModel=self.hull)))
        self.player.getOwnVehicle = lambda: self.vehicle

    def checkCommand(self, code, mode, duration):
        self.statusFor(code, mode, duration, duration)
        self.player._xi_render()

    def test_original_placements_and_ship_graph(self):
        rows = (('PGSB111','atba_firepower',50,6), ('PASB111','survivability',45,4),
                ('PJSB111','main_gun_accuracy',25,6), ('PRSB111','main_gun_dist_accuracy',25,8),
                ('PASC011','he_penetration_boost',40,8), ('PISB011','consumables_reload_boost',60,2))
        for code,mode,duration,count in rows:
            self.stage()
            self.checkCommand(code,mode,duration)
            self.assertEqual(len(self.nodes),count)
            self.assertTrue(all(s.lower().startswith('hp_rage_beam_') for s in self.nodes))
            self.assertEqual(len(self.created),count*2)
            self.assertTrue(all(m.graph is self.hull.graph for m in self.created))
            self.now += .35
            self.player._xi_render()
            self.assertTrue(all(m.visible for m in self.created))
            self.statusFor(code,mode,0,duration)
            self.assertItemsEqual(self.detached,self.created)
            self.assertTrue(all(not m.visible for m in self.created))
            self.assertIsNone(self.player._xi_lights)

    def test_button_alone_repeated_reply_and_expiration(self):
        self.stage()
        self.statusFor('PJSB111','main_gun_accuracy',0,25)
        self.key()
        self.assertEqual(self.actions,[126])
        self.assertFalse(self.created)
        self.checkCommand('PJSB111','main_gun_accuracy',25)
        state = self.player._xi_lights
        deadline = state['until']
        self.now = 1.75
        self.checkCommand('PJSB111','main_gun_accuracy',25)
        self.assertIs(self.player._xi_lights,state)
        self.assertEqual(state['start'],0.)
        self.assertEqual(state['until'],deadline)
        self.assertEqual(len(self.created),12)
        self.now = deadline
        self.player._xi_render()
        self.assertIsNone(self.player._xi_lights)
        self.assertItemsEqual(self.detached,self.created)

    def test_map_zoom_death_and_port(self):
        self.stage()
        self.checkCommand('PGSB111','atba_firepower',50)
        for t,mode in enumerate((1,9,0),1):
            self.now, self.mode = t,mode
            self.player._xi_render()
            self.assertTrue(all(m.visible==(mode==0) for m in self.created))
            self.assertEqual(len(self.created),12)
        self.player.isAlive = False
        self.player._xi_render()
        self.assertIsNone(self.player._xi_lights)
        self.assertItemsEqual(self.detached,self.created)
        self.player.isAlive = True
        self.checkCommand('PISB011','consumables_reload_boost',60)
        self.assertEqual(self.player.onLeaveWorld(),'left')
        self.assertItemsEqual(self.detached,self.created)
        self.assertFalse(self.pending)

    def test_wrong_ship_or_wrong_mode_has_no_lights(self):
        self.stage()
        for code in ('PBSB111','PFSB111','PJSD111','PISB011','UNKNOWN'):
            self.statusFor(code,'atba_firepower',50,50)
            self.assertIsNone(getattr(self.player,'_xi_lights',None))
        self.assertFalse(self.created)

    def test_burst_profiles_and_switch_back(self):
        for code in ('PJSD111','PRSD111','PASD111','PFSC111','PJSC021','PBSC111','PASC111'):
            self.statusFor(code,'burst',active=True,keys=('FG' if code=='PJSD111' else 'F'))
            expected = 2.05 if code in ('PJSD111','PRSD111','PASD111') else 1.
            self.assertEqual(self.player._xi_burst_glow,expected)
            self.statusFor(code,'burst',active=False)
            self.assertEqual(self.player._xi_burst_glow,1.)
        self.statusFor('PWSD111','torpedo',active=True,keys='G')
        self.assertEqual(self.player._xi_burst_glow,1.)
        self.statusFor('PJSD111','burst',active=True,keys='FG')
        self.player.onLeaveWorld()
        self.assertEqual(self.player._xi_burst_glow,1.)

    def test_intensity_only_on_new_player_sprites(self):
        touched,called = [],[]
        def unit():
            return Obj(shootModelNodes=['slot0','slot1'],shooter=Obj(uniqueEffectId=4,
                       effectData={3:Obj(setIntensity=lambda x:touched.append('old'))}))
        class Vehicle(Obj):
            def shootGuns(self,mask):
                called.append(mask)
                sh = self.components.artillery.guns[1].shooter
                for art in ('first','second','smoke'):
                    sh.effectData[sh.uniqueEffectId] = Obj(setIntensity=lambda value,k=art:touched.append((k,value)))
                    sh.uniqueEffectId += 1
                return 'stock'
        controls.run(VEHICLE, Vehicle=Vehicle)
        vehicle = Vehicle(isPlayer=False, components=Obj(artillery=Obj(guns=[unit(),unit()])))
        self.statusFor('PJSD111','burst',active=True,keys='FG')
        self.assertEqual(vehicle.shootGuns(2),'stock')
        self.assertFalse(touched)
        vehicle.isPlayer = True
        self.assertEqual(vehicle.shootGuns(2),'stock')
        self.statusFor('PJSD111','burst',keys='FG')
        self.assertEqual(vehicle.shootGuns(2),'stock')
        self.assertEqual(called,[2,2,2])
        self.assertEqual(touched,[('first',2.05),('second',2.05)])


if __name__ == '__main__':
    unittest.main()
