"""The 1219756 camera hook runs only once per live local player."""
import os
import sys
import unittest

sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'tools'))
from native_slot_controls import OPENING_VIEW


class ViewTests(unittest.TestCase):
    def setUp(self):
        class Player(object):
            battleStarted = True
        class Game(object):
            active = Player()
            def player(self):
                return self.active
        class Tags(object):
            Artillery,ArtilleryGroup,Torpedoes,TorpedoesGroup = 1,2,3,4
            wpnGroupTags = (2,4)
            @staticmethod
            def group2common(tag):
                return tag-1
        class Params(object):
            isInited = isAlive = isOwnShip = True
            isCountDown = isObserveMode = False
        class Camera(object):
            currentTag = 1
            carrier = binocular = False
            class keyMileStones(object):
                tpsFar = 180.
            def isCarrier(self):
                return self.carrier
            def isBinocular(self):
                return self.binocular
            def setKeyState(self,key):
                events.append(key)
            def setCurrentTrajectory(self,path,tag,key,animate):
                events.append((path,tag,key,animate))
        class Selector(object):
            snakeTail = Camera()
            def update(self,p,dt):
                events.append('native')
                return 11
            def findTrajectory(self,tag):
                return 'path%d'%tag
        self.game,self.params,self.selector = Game(),Params(),Selector()
        self.camera = self.selector.snakeTail
        self.camera.transitionManager = self.camera
        events = self.events = []
        scope = dict(BigWorld=self.game,TrajectoryTags=Tags,TrajectorySelector=Selector)
        exec compile(OPENING_VIEW,'opening-under-test','exec') in scope

    def frame(self):
        self.assertEqual(self.selector.update(self.params,.03),11)

    def test_waits_for_spawn_then_preserves_manual_zoom_until_next_player(self):
        self.params.isCountDown = True
        self.frame()
        self.params.isCountDown = False
        self.game.active.battleStarted = False
        self.frame()
        self.game.active.battleStarted = True
        self.frame()
        self.camera.currentTag = 4
        self.frame()
        self.assertEqual(self.events,['native']*3+[180.,'native'])
        self.game.active = type(self.game.active)()
        self.frame()
        self.assertEqual(self.events[-1],('path3',3,180.,False))

    def test_group_uses_common_path_without_a_zoom_animation(self):
        self.camera.currentTag = 2
        self.frame()
        self.frame()
        self.assertEqual(self.events,['native',('path1',1,180.,False),'native'])

    def test_dead_spectator_uninitialized_carrier_and_binocular_are_untouched(self):
        for key in ('isInited','isAlive','isOwnShip','isObserveMode'):
            setattr(self.params,key,not getattr(self.params,key))
            self.frame()
            setattr(self.params,key,not getattr(self.params,key))
        self.camera.currentTag = 7
        self.frame()
        self.camera.currentTag = 1
        for key in ('carrier','binocular'):
            self.game.active = type(self.game.active)()
            setattr(self.camera,key,True)
            self.frame()
            setattr(self.camera,key,False)
            self.frame()
        self.assertEqual(self.events,['native']*9)
