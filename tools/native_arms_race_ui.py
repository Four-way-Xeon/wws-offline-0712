"""1219756 client integration for Arms Race loading, health and objective UI."""

# The pre-battle UI reads GameMode from the room announcement. Use a distinct
# label without altering the native scenario list or renaming Domination.
ROOM = '''
if 15 not in BattleModeNames and 15 not in GameMode.names:
    GameMode.names[15] = 'ArmsRace'
    GameMode.ids['ArmsRace'] = 15
    BattleModeNames[15] = 'GAMEMODE_OFFLINE_ARMS_RACE'
'''

# GameRoom already carries the absolute maxHealth field. The older client
# copies it into the live health views only when a ship first appears.
PLAYERS = '''
_wws_update_players_original = updatePlayers
_wws_player_id_field = 8
_wws_max_health_field = 19


def _wws_update_players(playersList, isDiff=True):
    result = _wws_update_players_original(playersList, isDiff)
    if not isDiff:
        return result
    for fields in playersList:
        values = dict(fields)
        if _wws_max_health_field not in values:
            continue
        player = getPlayer(values.get(_wws_player_id_field))
        maximum = values[_wws_max_health_field]
        if player is None or maximum <= 0:
            continue
        player._wws_live_max_health = maximum
        game_data = player.shipGameData
        if game_data.maxHealth == maximum:
            continue
        game_data.maxHealth = maximum
        vehicle = BigWorld.entities.get(player.shipId)
        if vehicle is not None:
            vehicle.maxHealth = maximum
        gPlayerInfoInitByEntity(player.shipId)
    return result


updatePlayers = _wws_update_players
'''

# A previously hidden ship can recompute its original maximum when its
# visible entity returns. Its per-battle PlayerInfo outlives that entity.
SHIP = '''
_wws_enter_world_original = Vehicle.onEnterWorld


def _wws_enter_world(self, prerequisites):
    result = _wws_enter_world_original(self, prerequisites)
    player = PlayersInfo.getPlayerByVehicleId(self.id)
    maximum = getattr(player, '_wws_live_max_health', None)
    if maximum is not None and self.maxHealth != maximum:
        self.maxHealth = maximum
        PlayersInfo.gPlayerInfoInitByEntity(self.id)
    return result


Vehicle.onEnterWorld = _wws_enter_world
'''

# The native player-info event refreshes Flash ship markers. The data-hub
# Health component used by the own-ship panel has its own maximum and event.
VEHICLES = '''
_wws_vehicle_init_original = VehicleSystem.__init__
_wws_vehicle_fini_original = VehicleSystem.fini


def _wws_refresh_health(self, vehicle_id):
    player = PlayersInfo.getPlayerByVehicleId(vehicle_id)
    if player is None:
        return
    entity = self._hub.getEntityByIndex(player.avatarId, ComponentClass.avatar)
    if entity is not None and entity.has(ComponentClass.health):
        health = entity.health
        maximum = player.shipGameData.maxHealth
        if maximum and health.max != maximum:
            health.max = maximum
            health.evValueChanged()


def _wws_vehicle_init(self, hub, playerVehicleId):
    _wws_vehicle_init_original(self, hub, playerVehicleId)
    PlayersInfo.gPlayerInfoInitByEntity += self._wws_refresh_health


def _wws_vehicle_fini(self):
    PlayersInfo.gPlayerInfoInitByEntity -= self._wws_refresh_health
    return _wws_vehicle_fini_original(self)


VehicleSystem._wws_refresh_health = _wws_refresh_health
VehicleSystem.__init__ = _wws_vehicle_init
VehicleSystem.fini = _wws_vehicle_fini
'''

# The stock component decodes array indices but keeps zones keyed by name.
# Publish the actual decision zone after its native state has changed.
_CENTER_EVENT = '''
_wws_center_name = 'arms_race_center'
_wws_center_changed = 'OfflineArmsRace.onCenterChanged'
'''

_MINIMAP_IDS = '''
# Reserve IDs above the stock battle control-point indices for minimap graphics.
_wws_minimap_id_base = 1000
'''

CAPTURE_POINTS = _MINIMAP_IDS + '''
_wws_capture_add = CapturePointSystem.add
_wws_capture_remove = CapturePointSystem.remove
_wws_capture_update = CapturePointSystem.updateComponent


def _wws_capture_add_server_point(self, entity):
    if self._getComponent(entity).id < _wws_minimap_id_base:
        return _wws_capture_add(self, entity)


def _wws_capture_remove_server_point(self, entity):
    if self._getComponent(entity).id < _wws_minimap_id_base:
        return _wws_capture_remove(self, entity)

def _wws_capture_update_server_point(self, entity, component):
    if self._getComponent(entity).id < _wws_minimap_id_base:
        return _wws_capture_update(self, entity, component)


CapturePointSystem.add = _wws_capture_add_server_point
CapturePointSystem.remove = _wws_capture_remove_server_point
CapturePointSystem.updateComponent = _wws_capture_update_server_point
'''

ZONE_STATE = _CENTER_EVENT + '''
_wws_zone_component_init = InteractiveZonesComponent.__init__
_wws_zone_component_change = InteractiveZonesComponent.onStateChanged


def _wws_zone_init(self, battle_logic, event_system, zones):
    _wws_zone_component_init(self, battle_logic, event_system, zones)
    events = (_wws_center_changed,)
    self._eventSystem.registerEvents(events)
    self._InteractiveZonesComponent__events += events


def _wws_zone_change(self, path, previous, current):
    result = _wws_zone_component_change(self, path, previous, current)
    if path[1] in ('radius', 'team0State', 'team1State', 'state'):
        state = self._battleLogic.state.interactiveZones[path[0]]
        if state.name == _wws_center_name:
            self._eventSystem.onEvent(_wws_center_changed, self.getZone(state.name))
    return result


InteractiveZonesComponent.__init__ = _wws_zone_init
InteractiveZonesComponent.onStateChanged = _wws_zone_change
'''

# Reuse the stock world-ring renderer whose solid mode is active on the
# tactical map. Consume the changed zone itself so pickup insertion order
# cannot change which ring is resized or coloured.
ZONES = _CENTER_EVENT + _MINIMAP_IDS + '''
from dhcomponents.mc185499c import CapturePoint as _wws_minimap_point
from m66bf247b import CONTROL_POINT_TYPE as _wws_point_types
from PlatformConstants import CapturePointConstants as _wws_ring_constants
import Lesta as _wws_ring_renderer
import math as _wws_ring_math

_wws_center_relations = {1: Relation.neutral, 2: Relation.enemy, 3: Relation.allied}
# Stock MapCapturePointItem rasterizes the radius at scale 196 with 2x oversampling.
_wws_minimap_raster_scale = 392
_wws_zone_system_init = InteractiveZoneSystem.__init__
_wws_zone_add_original = InteractiveZoneSystem._InteractiveZoneSystem__onZoneAdded
_wws_zone_remove_original = InteractiveZoneSystem._InteractiveZoneSystem__onZoneRemoved
_wws_zone_fini_original = InteractiveZoneSystem.fini


def _wws_remove_center_ring(system):
    old = getattr(system, '_wws_center_ring', None)
    if old is not None:
        system._wws_center_ring = None
        _wws_ring_renderer.destroyCircularRing(old[0])


def _wws_sync_center_ring(system, zone):
    if zone.name != _wws_center_name:
        return
    relation = _wws_center_relations.get(zone.state)
    if relation is None or zone.radius <= 0:
        _wws_remove_center_ring(system)
        return
    old = getattr(system, '_wws_center_ring', None)
    if old is not None and old[1:] == (zone.radius, relation):
        return
    if old is None or old[1] != zone.radius:
        _wws_remove_center_ring(system)
        ring = _wws_ring_renderer.createCircularRing(zone.position, 0.0,
            zone.radius, 2.0 * _wws_ring_math.pi, CapturePointSettings.DASH_WIDTH, 1, True)
    else:
        ring = old[0]
    system._wws_center_ring = (ring, zone.radius, relation)
    start, finish, dashed = _wws_ring_constants.RELATION_COLOR_MAP[relation]
    _wws_ring_renderer.setCircularRingDashColor(ring, dashed)
    _wws_ring_renderer.setCircularRingSolidColors(ring, start, finish)


def _wws_zone_add(self, zone):
    result = _wws_zone_add_original(self, zone)
    if zone.name == _wws_center_name:
        self._wws_zone_update(zone)
    return result


def _wws_zone_remove(self, zone):
    if zone.name == _wws_center_name:
        _wws_hide_minimap_center(self)
        _wws_remove_center_ring(self)
    return _wws_zone_remove_original(self, zone)


def _wws_hide_minimap_center(system):
    active = system._wws_minimap_active
    if active is not None:
        active.safeRemove(ComponentClass.mapPosition)
        system._wws_minimap_active = None


def _wws_sync_minimap_center(system, zone, size):
    relation = _wws_center_relations.get(zone.state)
    if relation is None or size <= 0:
        _wws_hide_minimap_center(system)
        return
    # The native minimap caches these non-interactive circles by ID until
    # battle teardown. Reuse a circle for each distinct rendered radius.
    raster_radius = int(size * _wws_minimap_raster_scale + .5)
    marker = system._wws_minimap_by_radius.get(raster_radius)
    if marker is None:
        hub = system._hub
        marker = hub.createEntity()
        point = hub.createEmptyComponent(_wws_minimap_point)
        point.id = _wws_minimap_id_base + raster_radius
        point.type = _wws_point_types.MEGABASE
        point.visible = False
        circle = hub.createEmptyComponent(ComponentCircle)
        circle.radius = size
        position = hub.createEmptyComponent(ComponentWorldPosition)
        position.source = zone.position
        position.getPosition = position.getPositionDirect
        position.getYaw = position.getYawZero
        progress = hub.createEmptyComponent(ComponentProgress)
        progress.min, progress.max, progress.value = 0, 1, 0
        owner = hub.createEmptyComponent(ComponentRelation)
        owner.value = relation
        for component in (point, circle, position, progress, owner):
            marker.add(component)
        system._wws_minimap_by_radius[raster_radius] = marker
    elif marker.relation.value != relation:
        marker.relation.value = relation
        marker.relation.evChanged()
    if marker is not system._wws_minimap_active:
        _wws_hide_minimap_center(system)
        map_position = system._hub.createEmptyComponent(ComponentMapPosition)
        space = system._InteractiveZoneSystem__space
        map_position.position.x, map_position.position.y = space.fromPositionToPercents(zone.position)
        marker.add(map_position)
        system._wws_minimap_active = marker


def _wws_zone_update(self, zone):
    entity = self._getEntity(zone.name)
    if entity is not None:
        entity.safeRemove(ComponentClass.mapPosition)
        circle = entity.circle
        size = self._InteractiveZoneSystem__space.fromDistToPercents(zone.radius)
        if circle.radius != size:
            circle.radius = size
            circle.evRadiusChanged()
        _wws_sync_minimap_center(self, zone, size)
    _wws_sync_center_ring(self, zone)


def _wws_zone_init(self, hub, avatar, zones, space):
    self._wws_minimap_by_radius = {}
    self._wws_minimap_active = None
    _wws_zone_system_init(self, hub, avatar, zones, space)
    events = {_wws_center_changed: self._wws_zone_update}
    avatar.eventSystem.subscribeToEvents(events)
    self._InteractiveZoneSystem__events.update(events)


def _wws_zone_fini(self):
    _wws_hide_minimap_center(self)
    for marker in self._wws_minimap_by_radius.itervalues():
        self._hub.removeEntity(marker)
    self._wws_minimap_by_radius.clear()
    _wws_remove_center_ring(self)
    return _wws_zone_fini_original(self)


InteractiveZoneSystem.__init__ = _wws_zone_init
InteractiveZoneSystem._wws_zone_update = _wws_zone_update
InteractiveZoneSystem._InteractiveZoneSystem__onZoneAdded = _wws_zone_add
InteractiveZoneSystem._InteractiveZoneSystem__onZoneRemoved = _wws_zone_remove
InteractiveZoneSystem.fini = _wws_zone_fini
'''

PATCHES = {
    'scripts/BattleDefinitions.pyc': ROOM,
    'scripts/Vehicle.pyc': SHIP,
    'scripts/m45cf06d5.pyc': PLAYERS,
    'scripts/m40262a03/m54eadb4d.pyc': VEHICLES,
    'scripts/m40262a03/m27dba667.pyc': CAPTURE_POINTS,
    'scripts/m40262a03/InteractiveZoneSystem.pyc': ZONES,
    'scripts/mecf4e686/InteractiveZonesComponent.pyc': ZONE_STATE,
}
