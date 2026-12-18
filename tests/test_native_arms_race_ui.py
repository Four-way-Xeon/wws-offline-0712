"""Exercise the old-client Arms Race adapters through their native hooks."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), 'tools'))
from native_arms_race_ui import CAPTURE_POINTS, PLAYERS, ROOM, SHIP, VEHICLES, ZONE_STATE, ZONES


class Values(object):
    def __init__(self, **fields):
        self.__dict__.update(fields)


class RoomName(unittest.TestCase):
    def test_distinct_arms_race_title_keeps_domination_for_normal_games(self):
        modes = Values(names={7:'Domination'}, ids={'Domination':7})
        titles = {7:'GAMEMODE_AWESOME'}
        scope = dict(GameMode=modes, BattleModeNames=titles)
        exec ROOM in scope
        exec ROOM in scope
        self.assertEqual(modes.names, {7:'Domination',15:'ArmsRace'})
        self.assertEqual(modes.ids, {'Domination':7,'ArmsRace':15})
        self.assertEqual(titles,{7:'GAMEMODE_AWESOME',15:'GAMEMODE_OFFLINE_ARMS_RACE'})


class Event(list):
    def __iadd__(self, callback):
        self.append(callback)
        return self

    def __isub__(self, callback):
        self.remove(callback)
        return self

    def __call__(self, *args):
        for callback in self:
            callback(*args)


class VehicleSystem(object):
    def __init__(self, hub, playerVehicleId):
        self._hub = hub

    def fini(self):
        return True


class LiveMaximum(unittest.TestCase):
    def test_absolute_roster_max_refreshes_the_damaged_ship_without_healing(self):
        player = Values(avatarId=2, shipId=1001, shipGameData=Values(maxHealth=97300))
        vehicle = Values(maxHealth=97300)
        calls = []
        health = Values(max=97300, value=70000, evValueChanged=lambda: calls.append('health'))
        entity = Values(has=lambda key: key == 'health', health=health)
        event = Event()
        event.append(calls.append)
        scope = dict(updatePlayers=lambda rows, is_diff: 'native',
                     getPlayer={1: player}.get, BigWorld=Values(entities={1001: vehicle}),
                     gPlayerInfoInitByEntity=event)
        exec PLAYERS in scope
        cls = type('TestVehicleSystem', (VehicleSystem,), {})
        system_scope = dict(VehicleSystem=cls, ComponentClass=Values(avatar='avatar', health='health'),
                            PlayersInfo=Values(getPlayerByVehicleId={1001: player}.get,
                                               gPlayerInfoInitByEntity=event))
        exec VEHICLES in system_scope
        system = cls(Values(getEntityByIndex=lambda key, kind: entity), 1001)

        update = scope['updatePlayers']
        self.assertEqual(update([[(8, 1), (19, 102165)]]), 'native')
        self.assertEqual((player.shipGameData.maxHealth, vehicle.maxHealth, health.max), (102165,) * 3)
        self.assertEqual(health.value, 70000)
        self.assertEqual(calls, [1001, 'health'])
        update([[(8, 1), (19, 102165)], [(8, 1), (7, 1)], [(8, 999), (19, 7)]])
        update([[(8, 1), (19, 500)]], False)
        self.assertEqual(calls, [1001, 'health'])
        self.assertTrue(system.fini())
        self.assertEqual(list(event), [calls.append])

    def test_reappearing_ship_uses_its_latest_battle_maximum(self):
        def native_enter(ship, prerequisites):
            ship.maxHealth = prerequisites
            return 'native'

        calls = []
        registry = {1001: Values(_wws_live_max_health=102165), 1002: Values()}
        cls = type('Vehicle', (object,), {'onEnterWorld': native_enter})
        scope = dict(Vehicle=cls, PlayersInfo=Values(getPlayerByVehicleId=registry.get,
                                                    gPlayerInfoInitByEntity=calls.append))
        exec SHIP in scope
        ship = cls()
        ship.id = 1001
        self.assertEqual(ship.onEnterWorld(97300), 'native')
        self.assertEqual(ship.maxHealth, 102165)
        ship.id = 1002
        self.assertEqual(ship.onEnterWorld(51700), 'native')
        self.assertEqual(ship.maxHealth, 51700)
        self.assertEqual(calls, [1001])


class InteractiveZoneSystem(object):
    def __init__(self, hub, avatar, zones, space):
        self.__interactiveZones = zones
        self.__space = space
        self.__events = {}
        self.avatar = avatar
        self._hub = hub

    def __onZoneAdded(self, zone):
        self.__interactiveZones.append(zone)

    def __onZoneRemoved(self, zone):
        self.__interactiveZones.remove(zone)

    def _getEntity(self, name):
        return self._hub.get(name)

    def fini(self):
        self.avatar.eventSystem.unsubscribeFromEvents(self.__events)
        return True


class ZoneEvents(object):
    def __init__(self):
        self.registered = set()
        self.callbacks = {}

    def registerEvents(self, events):
        self.registered.update(events)

    def subscribeToEvents(self, callbacks):
        if not set(callbacks).issubset(self.registered):
            raise ValueError('Unexpected event listener')
        self.callbacks.update(callbacks)

    def unsubscribeFromEvents(self, callbacks):
        for name in callbacks:
            del self.callbacks[name]

    def onEvent(self, name, zone):
        self.callbacks[name](zone)


class ZoneEntity(Values):
    def add(self, component):
        setattr(self, component.kind, component)

    def safeRemove(self, kind):
        self.__dict__.pop(kind, None)


class ZoneHub(dict):
    def __init__(self, existing, ownership):
        dict.__init__(self, existing)
        self.markers = []
        self.ownership = ownership

    def createEntity(self):
        marker = ZoneEntity()
        self.markers.append(marker)
        return marker

    def createEmptyComponent(self, kind):
        component = Values(kind=kind)
        if kind == 'worldPosition':
            component.getPositionDirect = 'direct'
            component.getYawZero = 'zero'
        if kind == 'mapPosition':
            component.position = Values(x=0, y=0)
        if kind == 'relation':
            component.evChanged = lambda: self.ownership.append(component.value)
        return component

    def removeEntity(self, entity):
        self.markers.remove(entity)


class InteractiveZonesComponent(object):
    def __init__(self, battle_logic, event_system, zones):
        self._battleLogic = battle_logic
        self._eventSystem = event_system
        self.__events = ()

    def getZone(self, name):
        return next(zone for zone in self._battleLogic.state.interactiveZones if zone.name == name)

    def onStateChanged(self, path, previous, current):
        index, field = path
        zone = self._battleLogic.state.interactiveZones[index]
        if field in ('state', 'team0State'):
            zone.state = current
        elif field == 'radius':
            zone.radius = current
        return 'stock'


class WorldRing(unittest.TestCase):
    def replace_module(self, name, module):
        if name in sys.modules:
            self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
        else:
            self.addCleanup(sys.modules.pop, name)
        sys.modules[name] = module

    def test_tactical_ring_updates_radius_and_relation_and_clears_on_exit(self):
        created, destroyed, colors, minimap, ownership = [], [], [], [], []

        def create(position, inner, outer, *settings):
            created.append((position, inner, outer))
            return len(created)

        self.replace_module('Lesta', Values(createCircularRing=create, destroyCircularRing=destroyed.append,
                            setCircularRingDashColor=lambda *args: None,
                            setCircularRingSolidColors=lambda *args: colors.append(args)))
        self.replace_module('PlatformConstants', Values(CapturePointConstants=Values(
                            RELATION_COLOR_MAP={0: ('neutral', 'neutral', 0),
                                                1: ('enemy', 'enemy', 1), 2: ('ally', 'ally', 2)})))
        point_module = Values(CapturePoint='capturePoint')
        self.replace_module('dhcomponents', Values(__path__=[], mc185499c=point_module))
        self.replace_module('dhcomponents.mc185499c', point_module)
        self.replace_module('m66bf247b', Values(CONTROL_POINT_TYPE=Values(MEGABASE=3)))
        cls = type('TestZoneSystem', (InteractiveZoneSystem,), {})
        scope = dict(InteractiveZoneSystem=cls, Relation=Values(neutral=0, enemy=1, allied=2),
                     CapturePointSettings=Values(DASH_WIDTH=1.0),
                     ComponentClass=Values(mapPosition='mapPosition'),
                     ComponentCircle='circle', ComponentMapPosition='mapPosition',
                     ComponentWorldPosition='worldPosition', ComponentRelation='relation',
                     ComponentProgress='progress')
        exec ZONES in scope
        component_cls = type('TestComponent', (InteractiveZonesComponent,), {})
        component_scope = dict(InteractiveZonesComponent=component_cls)
        exec ZONE_STATE in component_scope
        events = ZoneEvents()
        position = (25, 0, 50)
        pickup = Values(name='pickup_0', radius=10, position=position, state=3)
        center = Values(name='arms_race_center', radius=160, position=position, state=1)
        rows = [pickup, center]
        component = component_cls(Values(state=Values(interactiveZones=rows)), events, rows)
        circle = Values(radius=.16, evRadiusChanged=lambda: minimap.append(circle.radius))
        center_entity = ZoneEntity(circle=circle, mapPosition=Values())
        hub = ZoneHub({center.name: center_entity}, ownership)
        system = cls(hub, Values(eventSystem=events), [],
                     Values(fromDistToPercents=lambda radius: radius / 1000.,
                            fromPositionToPercents=lambda pos: (pos[0] / 100., pos[2] / 100.)))
        system._InteractiveZoneSystem__onZoneAdded(pickup)
        system._InteractiveZoneSystem__onZoneAdded(center)
        self.assertFalse(hasattr(center_entity, 'mapPosition'))
        self.assertTrue(hasattr(hub.markers[0], 'mapPosition'))
        self.assertEqual(hub.markers[0].capturePoint.id, 1063)
        self.assertFalse(hub.markers[0].capturePoint.visible)
        self.assertEqual(hub.markers[0].worldPosition.source, position)
        later_pickup = Values(name='pickup_1', radius=12, position=position, state=1)
        rows.insert(1, later_pickup)
        system._InteractiveZoneSystem__onZoneAdded(later_pickup)
        self.assertEqual(component.onStateChanged((2, 'radius'), 160, 148), 'stock')
        self.assertFalse(hasattr(hub.markers[0], 'mapPosition'))
        self.assertTrue(hasattr(hub.markers[1], 'mapPosition'))
        self.assertEqual(hub.markers[1].capturePoint.id, 1058)
        coords = hub.markers[1].mapPosition.position
        self.assertEqual((coords.x, coords.y), (.25, .5))
        component.onStateChanged((1, 'team0State'), 1, 3)
        component.onStateChanged((2, 'team1State'), 1, 3)
        component.onStateChanged((2, 'team0State'), 1, 2)
        component.onStateChanged((2, 'team0State'), 2, 3)
        component.onStateChanged((2, 'team0State'), 3, 1)
        component.onStateChanged((2, 'radius'), 148, 147)
        self.assertEqual(len(hub.markers), 2)
        self.assertEqual(created, [(position, 0.0, 160), (position, 0.0, 148), (position, 0.0, 147)])
        self.assertEqual(minimap, [.148, .147])
        self.assertEqual(ownership, [1, 2, 0])
        self.assertEqual(colors, [(1, 'neutral', 'neutral'), (2, 'neutral', 'neutral'), (2, 'enemy', 'enemy'),
                                  (2, 'ally', 'ally'), (2, 'neutral', 'neutral'), (3, 'neutral', 'neutral')])
        self.assertEqual(destroyed, [1, 2])
        system._InteractiveZoneSystem__onZoneRemoved(center)
        self.assertFalse(hasattr(hub.markers[1], 'mapPosition'))
        self.assertTrue(system.fini())
        self.assertEqual(destroyed, [1, 2, 3])
        self.assertFalse(hub.markers)
        self.assertFalse(events.callbacks)

    def test_minimap_points_skip_stock_capture_gameplay_hooks(self):
        calls = []

        class CapturePointSystem(object):
            def _getComponent(self, entity):
                return entity.capturePoint

            def add(self, entity):
                calls.append(('add', entity.capturePoint.id))

            def remove(self, entity):
                calls.append(('remove', entity.capturePoint.id))

            def updateComponent(self, entity, component):
                calls.append(('update', component.id))

        scope = dict(CapturePointSystem=CapturePointSystem)
        exec CAPTURE_POINTS in scope
        system = CapturePointSystem()
        for point in (Values(id=0), Values(id=1058)):
            entity = Values(capturePoint=point)
            system.add(entity)
            system.updateComponent(entity, point)
            system.remove(entity)
        self.assertEqual(calls, [('add', 0), ('update', 0), ('remove', 0)])

if __name__ == '__main__':
    unittest.main()
