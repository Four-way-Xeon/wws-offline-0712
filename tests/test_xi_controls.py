"""Run the shipped XI bridges against minimal 1219756 objects in Python 2."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import native_supership_controls as xi


class Obj(object):
    def __init__(self, **fields):
        self.__dict__.update(fields)


def run(code, **env):
    exec compile(code, 'xi-under-test', 'exec') in env
    return env


class XiClientTests(unittest.TestCase):
    def module(self, name, **fields):
        if name in sys.modules:
            self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
        else:
            self.addCleanup(sys.modules.pop, name)
        m = types.ModuleType(name)
        m.__dict__.update(fields)
        sys.modules[name] = m
        return m

    def setUp(self):
        self.actions, self.events, self.chat, self.views = [], [], [], []
        self.now = 0.
        self.block = self.repeat = self.alt = False
        self.pointer = False
        self.down = True
        self.mode = 0
        self.screen = (1920, 1080)
        self.module('GUI', screenResolution=lambda: self.screen)
        self.module('Keys', KEY_F=33, KEY_G=34, KEY_LALT=56, KEY_RALT=184, KEY_LCONTROL=29, KEY_RCONTROL=157)
        self.pending = {}
        def callback(dt, fn):
            self.pending[1] = fn
            return 1
        self.module('BigWorld', time=lambda: self.now, player=lambda: self.player,
                    isKeyDown=lambda code: self.alt if code in (56,184) else self.pointer,
                    callback=callback, cancelCallback=self.pending.pop)
        self.module('Components', WeaponType=Obj(ARTILLERY=0, TORPEDO=2))
        self.camera = Obj(CameraMode=Obj(TacticalMap=9),
                                  get=lambda: Obj(getModeIndex=lambda: self.mode,
                                                  isBinocular=lambda: self.mode==1,
                                                  handleKeyEvent=lambda event: False))
        self.bound = []
        self.api = Obj(g_flashAPICtrl=Obj(callExternal=lambda *args: self.views.append(args),
                                        addExternalCallback=lambda *args:self.bound.append(args)))
        self.module('ModsShell', API_v_1_0=self.api)

        class Player(Obj):
            def onLeaveWorld(self):
                return 'left'
            def onChatMessage(self, *args):
                return 'stock chat'

        class Input(Obj):
            INPUT_SECTION = 'ship'

            def handleKeyEvent(self, event):
                return 'stock key'

        run(xi.AVATAR, PlayerAvatar=Player, Camera=self.camera, onBattleChatMessage=lambda *args: self.chat.append(args))
        run(xi.SHIP, ShipInput=Input, Camera=self.camera)
        self.player = Player(cell=Obj(useConsumable=self.actions.append),
                             selectedWeapon=0, isAlive=True, battleStarted=True)
        self.main = Obj(avatar=self.player)
        self.handler = Input(_main=self.main, _windowManager=Obj(handleKeyEvent=lambda event: self.block),
                             processCommandMapping=lambda *args: self.events.append(args))
        self.status = 'FG|burst|0.0|0|0|-1|0|1|3|0|51|51.5|0|12.0|0|40.0|PJSD111'

    def key(self, code=33):
        event = Obj(key=code, isKeyDown=lambda: self.down, isRepeatedEvent=lambda: self.repeat)
        return self.handler.handleKeyEvent(event)

    def test_stock_chat_torpedoes_and_spectator_keep_stock_keys(self):
        self.assertEqual(self.key(), 'stock key')
        self.assertEqual(self.player.onChatMessage(7, 'battle_team', 'F', ''), 'stock chat')
        self.assertEqual(self.player.onChatMessage(7, 'offline_xi', 'F', 'F'), 'stock chat')
        self.player.onChatMessage(0, 'offline_xi', 'XI', self.status)
        self.assertEqual(len(self.chat), 1)
        self.player.selectedWeapon = 2
        self.assertEqual(self.key(), 'stock key')
        self.player.selectedWeapon = 0
        self.player.battleStarted = False
        self.assertEqual(self.key(), 'stock key')
        self.player.battleStarted = True
        self.player.isAlive = False
        self.assertEqual(self.key(34), 'stock key')
        self.assertFalse(self.actions)

    def test_chat_focus_repeat_and_double_dispatch(self):
        self.player.onChatMessage(0, 'offline_xi', '', self.status)
        self.assertFalse(self.chat)
        self.block = True
        self.key()
        self.block, self.repeat = False, True
        self.key()
        self.repeat, self.down = False, False
        self.key()
        self.assertFalse(self.actions)
        self.down = True
        self.key()
        self.key()
        self.key(34)
        self.key(34)
        self.assertEqual(self.actions, [126, 125])
        self.now = .16
        self.key()
        self.assertEqual(self.actions, [126, 125, 126])
        self.assertEqual(self.key(65), 'stock key')

    def test_hud_state_visibility_and_cleanup(self):
        calls = []

        class Battle(object):
            def __init__(self, main):
                self.main = main

            def __setInterfaceVisibility(self, shown):
                calls.append(shown)

            def __updateAliveDrawer(self, dt):
                return dt

            def onBecomeTop(self, result):
                return result

            def onLostTop(self):
                return 'menu'

        run(xi.BATTLE, Battle=Battle)
        obj = Battle(self.main)
        self.assertEqual(obj._Battle__updateAliveDrawer(.02),.02)
        def tick():
            self.pending.pop(1)()
        self.assertFalse(self.pending)
        self.assertFalse(self.views)
        self.player.onChatMessage(0, 'offline_xi', '', self.status)
        tick()
        tick()
        self.assertEqual(self.views, [('OfflineXI', 'offlineXI.state',
                                      [self.status, 0, True, False, False, 1920, 1080, False])])
        self.player.battleStarted = False
        tick()
        self.assertFalse(self.views[-1][-1][2])
        self.player.battleStarted = True
        tick()
        self.assertTrue(self.views[-1][-1][2])
        self.assertEqual(obj.onLostTop(), 'menu')
        tick()
        self.assertFalse(self.views[-1][-1][2])
        self.assertEqual(obj.onBecomeTop('ready'), 'ready')
        tick()
        self.assertTrue(self.views[-1][-1][2])
        self.screen = (1280, 720)
        self.alt = True
        self.mode = 1
        tick()
        self.assertEqual(self.views[-1][-1][2:], [True, True, True, 1280, 720, False])
        obj._Battle__setInterfaceVisibility(False)
        tick()
        self.assertFalse(self.views[-1][-1][2])
        self.mode = 9
        self.pointer = True
        obj._Battle__setInterfaceVisibility(True)
        tick()
        self.assertTrue(self.views[-1][-1][2])
        self.assertEqual(self.views[-1][-1][7:], [False,0,True])
        self.bound[0][1](0,'F')
        self.assertFalse(self.actions)
        self.mode = 0
        self.pointer = False
        self.player.selectedWeapon = 2
        tick()
        self.assertEqual(self.views[-1][-1][1:3], [2, True])
        self.assertEqual(len(self.views[-1][-1]),8)
        self.assertEqual(self.player.onLeaveWorld(), 'left')
        self.assertFalse(self.pending)
        self.assertEqual(self.views[-1][-1][0], '')
        self.assertEqual(calls, [False, True])

    def test_countdown_has_slots_but_cannot_activate_and_postgame_is_hidden(self):
        self.player.battleStarted = False
        self.pointer = True
        self.player.onChatMessage(0, 'offline_xi', 'intro', self.status)
        self.pending.pop(1)()
        self.assertFalse(self.views[-1][-1][2])
        self.player._offline_xi_top = True
        self.pending.pop(1)()
        self.assertTrue(self.views[-1][-1][2])
        self.assertFalse(self.chat)
        self.assertEqual(self.key(), 'stock key')
        self.bound[0][1](0,'G')
        self.assertFalse(self.actions)
        self.player.battleStarted = True
        self.pending.pop(1)()
        self.player._offline_xi_top = False
        self.assertEqual(self.key(), 'stock key')
        self.player._offline_xi_top = True
        self.assertTrue(self.key())
        self.assertEqual(self.actions,[126])
        self.player.battleStarted = False
        self.pending.pop(1)()
        self.assertFalse(self.views[-1][-1][2])
        self.assertEqual(self.player.onLeaveWorld(), 'left')
        self.assertFalse(self.pending)

    def test_modified_ammo_preserves_native_timer_and_queued_slot(self):
        state = Obj(timeRemain=7.3, percent=.25)
        screen = Obj(_GunsController__gunsInfo={0:state})
        self.player._offline_xi_row=Obj(_Battle__gunsController=screen)
        battery = Obj(selectedAmmoIndex=0)
        self.player.getOwnVehicle=lambda: Obj(components=Obj(artillery=battery))
        self.player.onChatMessage(0, 'offline_xi', '', self.status)
        self.pending.pop(1)()
        self.assertEqual(len(self.views[-1][-1]),8)
        mode=self.status.replace('PJSD111','PJSC021').replace('FG|','F|')
        self.player.onChatMessage(0,'offline_xi','',mode)
        def expect(mask):
            self.pending.pop(1)()
            self.assertEqual(self.views[-1][-1][8],mask)
        expect(2)
        battery.selectedAmmoIndex=1
        expect(1)
        state.timeRemain, state.percent = 0.,1.
        expect(3)
        self.player.isPreparatoryReload=True
        self.player.reloadIndex=0
        expect(2)
        self.player.selectedWeapon=2
        expect(0)
        self.player.selectedWeapon=0
        self.player.isPreparatoryReload=False
        expect(3)
        self.player.onChatMessage(0,'offline_xi','',mode.replace('|1|3|','|0|3|'))
        expect(0)
        self.player.onLeaveWorld()
        self.assertIsNone(self.player._offline_xi_row)
        self.assertFalse(self.actions)

    def test_switch_uses_existing_native_countdown_only_during_reload(self):
        def show(status):
            self.player.onChatMessage(0, 'offline_xi', '', status)
            self.pending.pop(1)()
            self.assertEqual(self.views[-1][-1][0], status)
            return self.views[-1][-1][8:]
        waiting = self.status.replace('|0|40.0|','|40|40.0|')
        self.assertEqual(show(waiting), [])  # battle window still loading
        states = {2: Obj(timeRemain=39.88, percent=.003)}
        controller = Obj(_GunsController__gunsInfo=states)
        self.player._offline_xi_row = Obj(_Battle__gunsController=controller)
        self.assertEqual(show(waiting), [0,False,39.8])
        states[2].timeRemain = 6.48
        self.player._offline_xi_draw_timer()
        self.assertEqual(self.views[-1][-1][10],6.4)
        count = len(self.views)
        states[2].timeRemain = 6.41
        self.player._offline_xi_draw_timer()
        self.assertEqual(len(self.views),count)
        self.mode = 9
        states[2].timeRemain = 2.31
        self.assertEqual(show(waiting), [0,True,2.3])
        self.mode = 0
        self.assertEqual(show(self.status), [])  # initial client load is independent
        states[2].timeRemain = 0.
        self.assertEqual(show(waiting), [0,False,0.])
        self.assertFalse(self.actions)

    def test_slots_follow_the_native_free_cursor_action(self):
        # A remapped free-cursor key must work. Ctrl in a text field must not.
        cursor = Obj(active=True, held=True)
        cursor.getAllFlags = lambda: ([False,cursor.held], [True,not cursor.held])
        self.module('mccdca58d.mad603723.m94052a8c',
                    CursorFlags=Obj(CTRL_DOWN=1), g_cursorDelegator=cursor)
        self.player.onChatMessage(0,'offline_xi','',self.status)
        self.pending.pop(1)()
        self.assertTrue(self.views[-1][-1][7])
        press = self.bound[0][1]
        press(0,'F')
        cursor.held = False
        self.pointer = True
        press(0,'F')  # event queued before release, delivered before next HUD tick
        self.pending.pop(1)()
        self.assertFalse(self.views[-1][-1][7])
        cursor.held, cursor.active = True, False
        self.pending.pop(1)()
        self.assertFalse(self.views[-1][-1][7])
        cursor.active = True
        self.mode = 9
        self.pending.pop(1)()
        self.assertFalse(self.views[-1][-1][7])
        self.assertEqual(self.actions, [126])

    def test_slot_click_requires_active_view_free_cursor_and_supported_key(self):
        self.player.onChatMessage(0, 'offline_xi', '', self.status)
        self.pending.pop(1)()
        cmd,press,owner = self.bound[0]
        self.assertEqual((cmd,owner), ('offlineXI.press','OfflineXI'))
        press(0,'F')
        self.assertFalse(self.actions)
        self.pointer = True
        self.pending.pop(1)()
        self.player.onChatMessage(0, 'offline_xi', 'm', self.status)
        self.assertFalse(self.chat)
        self.assertEqual(len(self.bound), 1)
        press(0,'F')
        press('G')
        press('R')
        self.player.selectedWeapon = 2
        press(0,'F')
        self.player._offline_xi_top = False
        press(0,'G')
        self.player.onLeaveWorld()
        press(0,'G')
        self.assertEqual(self.actions, [126,125])

    def test_view_ids_round_trip_only_for_issued_extra_slots(self):
        class Controller(object):
            def onEvent(self, name, data):
                return data

        class Row(object):
            pass

        class DockContext(object):
            def __getShipParamsForModernization(self, params, mod):
                return mod

        game = Obj()
        run(xi.MODERNIZATION_VIEW, AS_ModernizationInfo=Row, GameParams=game)
        run(xi.MODERNIZATION_REQUESTS, ModernizationController=Controller, GameParams=game)
        run(xi.MODERNIZATION_PREVIEW, DockContext=DockContext, GameParams=game)
        handler = Controller().onEvent
        preview = DockContext()._DockContext__getShipParamsForModernization
        seen = set()
        for slot in (0, 6, 7):
            row = Row()
            row.slotId, row.modId, row.modNumericId = slot, 4269985712, 4269985712
            row.slotsNum = 8
            seen.add(row.modId)
            event = dict(slotId=slot, modId=row.modId)
            for name in ('request.modernizationClicked', 'request.actionTypeChanged'):
                self.assertEqual(handler(name, event)['modId'], row.modNumericId)
            self.assertEqual(preview(None, row.modId), row.modNumericId)
            self.assertEqual(event['modId'], row.modId)
            if slot:
                event['slotId'] = 13 - slot
                self.assertIs(handler('request.modernizationClicked', event), event)
        self.assertEqual(len(seen), 3)
        original = dict(slotId=6, modId=123)
        self.assertIs(handler('request.modernizationClicked', original), original)
