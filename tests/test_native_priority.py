"""Exercise the exact Avatar extension used by the 1219756 client."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import native_slot_controls


class PriorityClicks(unittest.TestCase):
    def setUp(self):
        events = self.events = []
        self.native = native = []
        for name in ('Components', 'BigWorld'):
            if name in sys.modules:
                self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
            else:
                self.addCleanup(sys.modules.pop, name)
            sys.modules[name] = types.ModuleType(name)

        class Kind(object):
            ATBA, AIRDEFENSE = 1, 4
        sys.modules['Components'].WeaponType = Kind

        class Locks(object):
            LOCK_NONE, LOCK_TARGET = 0, 3

        class Ray(object):
            class EntityType(object):
                SHIP, BUILDING, PLANE = 0, 1, 2

        class Selection(object):
            selected = {0: (3, 2001)}

            def getLockType(self, kind):
                return self.selected.get(kind, (0, 0))[0]

            def getTargetId(self, kind):
                return self.selected.get(kind, (0, 0))[1]

            def commandLock(self, kind, lock, key):
                events.append((kind, lock, key))
                self.selected[kind] = lock, key

        class Player(object):
            targeting = Selection()
            cacheGunsState = shootGuns = shootGunsSalvo = shootTorpedoes = None
            def onChatMessage(self,*args):
                return 'chat'

            def setPriorTarget(self, priorTarget):
                native.append(priorTarget)
                if priorTarget is not None:
                    kind = Kind.AIRDEFENSE if priorTarget[1] == Ray.EntityType.PLANE else Kind.ATBA
                    self.targeting.commandLock(kind, Locks.LOCK_TARGET, priorTarget[0])
                return 'native'

        scope = dict(PlayerAvatar=Player, Raycast=Ray, WeaponLocks=Locks)
        exec compile(native_slot_controls.AVATAR, 'priority-under-test', 'exec') in scope
        self.player = Player()

    def test_click_same_ship_twice_clears_only_secondary_priority(self):
        self.player.setPriorTarget((2002, 0, object()))
        self.player.setPriorTarget((2002, 0, object()))
        self.assertEqual(self.events, [(1, 3, 2002), (1, 0, 0)])
        self.assertEqual(self.player.targeting.getTargetId(0), 2001)
        self.assertEqual(len(self.native), 1)

    def test_switch_then_cancel_then_reselect(self):
        for key in (2002, 2001, 2001, 2002):
            self.player.setPriorTarget((key, 0, None))
        self.assertEqual(self.events, [(1, 3, 2002), (1, 3, 2001), (1, 0, 0), (1, 3, 2002)])

    def test_blocked_priority_is_cleared_once_without_dropping_a_new_selection(self):
        p = self.player
        p.setPriorTarget((2002,0,None))
        self.assertEqual(p.onChatMessage(3,'offline_atba_clear','','2002'),'chat')
        p.onChatMessage(0,'offline_atba_clear','','2001')
        self.assertEqual(p.targeting.getTargetId(1),2002)
        p.onChatMessage(0,'offline_atba_clear','','2002')
        p.onChatMessage(0,'offline_atba_clear','','2002')
        self.assertEqual(self.events,[(1,3,2002),(1,0,0)])
        self.assertEqual(p.targeting.getTargetId(0),2001)

    def test_non_ship_clicks_keep_original_behavior(self):
        for value in [(2002, 0, None), (2002, 2, None), (2002, 1, None), None]:
            self.assertEqual(self.player.setPriorTarget(value), 'native')
        self.assertEqual(len(self.native), 4)
        self.assertEqual(self.player.targeting.getTargetId(4), 2002)
