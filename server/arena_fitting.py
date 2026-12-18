"""Read equipped items and commanders for the 1219756 battle configuration."""
from collections import defaultdict
import struct

from arena_effects import CATALOG
import arena_skills
from port_items import ITEMS, modernization_slots, modernization_allowed
from port_ships import SHIPS, _installed


# ShipConfig 56/36-37 uses the order of UNIT_TYPE_NAMES (m95445475, filter
# ITEM_TYPE_NAMES by the suffix 'Unit'), mapped to Defaults.ucType.
_TYPES = ('_Hull', '_Artillery', '_Torpedoes', '_Suo', '_Engine',
          '_FlightControl', '_Fighter', '_TorpedoBomber', '_DiveBomber')
_FINISHES = ('Camouflage', 'Permoflage', 'Skin')
_WORK_TIME = {'smokeGenerator':'smokeGeneratorWorkTime', 'sonar':'sonarSearchWorkTime',
              'rls':'rlsSearchWorkTime', 'scout':'scoutWorkTime','crashCrew':'crashCrewWorkTime',
              'speedBoosters':'speedBoosterWorkTime','airDefenseDisp':'airDefenseDispWorkTime'}


def _require(condition):
    if not condition:
        raise ValueError('Invalid 1219756 dock fitting')


def _kind(key):
    _require(key in ITEMS)
    return ITEMS[key]['kind']


def _counted(out, ids):
    out.append(len(ids))
    out.extend(ids)


def _fitting_modifiers(ship_data):
    modernizations, exterior, _, ensigns = ship_data[3]
    factors = defaultdict(lambda: 1.)
    # Native ShipConfig.getModernizations aggregates fitted upgrades,
    # then equipped exteriors and ensigns. Saved colors and purchase masks
    # do not modify the ship.
    for slots in (modernizations, exterior[0], ensigns):
        for key in slots:
            for name,value in CATALOG['fittingModifiers'].get(str(key), {}).items():
                factors[name] *= value
    return factors


def apply_fitting(stats, modules, ship_data, motion):
    """Build battle-owned copies. Fitted bonuses never leak to another ship."""
    f = _fitting_modifiers(ship_data)
    guns = stats['guns']
    if guns:
        reach,sigma = guns.get('fireControl',{}).get(str(modules.get('_Suo')),(1.,1.))
        stats['guns'] = dict(guns, distance=guns['distance']*reach*f['GMMaxDist'],
                             sigmaFactor=sigma, radiusFactor=f['GMIdealRadius'],
                             reloadFactor=f['GMShotDelay'])
    if stats['tubes']:
        stats['tubes'] = dict(stats['tubes'],reloadFactor=f['GTShotDelay'])
    stats['secondaries'] = [dict(g, distance=g['distance']*f['GSMaxDist'],
                                 radiusFactor=f['GSIdealRadius'],delay=g['delay']*f['GSShotDelay'])
                            for g in stats['secondaries']]
    stats['targetShift'] = f['shootShift']
    stats['auras'] = [radius*f['AAMaxDist'] for radius in stats['auras']]
    stats['aa'] = [dict(zone,range=zone['range']*f['AAMaxDist'],strength=zone['strength']*f['AAAura'])
                   for zone in stats['aa']]
    stats['fire'] = [[node[0]*f['burnProb'],node[1],node[2]*f['burnTime']] for node in stats['fire']]
    flood = list(stats['flood'])
    if len(flood)==3:
        flood[0] *= f['floodProb']
        flood[2] *= f['floodTime']
        stats['flood'] = flood
    stats['acceleration'] = (f['engineForwardUpTime'],f['engineBackwardUpTime'])
    stats['vision'] = (f['visionTorpedoCoeff'],f['visionXRayShipCoeff'])
    return [motion[0]*f['speedCoef'],motion[1],motion[2]*f['SGRudderTime']]


def concealment(sid, ship_data, visibility, crew=None, profile=None, skills=None):
    """Return fitted concealment and the native compact commander fields."""
    if profile is None:
        profile = arena_skills.compact_crew(sid,crew)
    if skills is None:
        skills = arena_skills.resolve(profile)
    crew_factor = arena_skills.visibility_factor(skills, SHIPS[sid]['species'])
    factors = _fitting_modifiers(ship_data)
    result = dict(visibility)
    result['ship'] *= factors['visibilityDistCoeff']*factors['visibilityFactor']*crew_factor
    result['plane'] *= factors['visibilityDistCoeff']*factors['visibilityFactorByPlane']*crew_factor
    return result,profile


def sensor_consumables(ship_data, fitted):
    """Apply the installed timing modifiers to already selected consumables."""
    factors = _fitting_modifiers(ship_data)
    results = dict(fitted)
    for kind,spec in fitted.items():
        consumable = spec['consumableType']
        if consumable in _WORK_TIME:
            updated = dict(spec,workTime=spec['workTime']*factors[_WORK_TIME[consumable]])
            if consumable == 'smokeGenerator':
                updated['lifeTime'] *= factors['smokeGeneratorLifeTime']
            results[kind] = updated
    return results


def compact(sid, ship_data):
    """Return the inner raw BLOB. ArenaCodec adds the length and outer shipId."""
    _require(sid in SHIPS)
    ship = SHIPS[sid]
    owned, xp, packed, systems = ship_data
    _require(owned and isinstance(packed, str))
    fitted = _installed(ship, packed)
    _require(set(fitted).issubset(_TYPES))
    words = [len(_TYPES)] + [fitted.get(kind, 0) for kind in _TYPES]

    # m61dc8260 33/1, 33/7-9: four ordered systems. For preallocated
    # systems 15/17 reads a prefix of existing slots. Preserve explicit
    # holes and let the client's own defaults fill unsaved trailing slots.
    mods, exterior, abilities, ensigns = systems
    count = modernization_slots(ship)
    _require(len(mods) <= count)
    for i, key in enumerate(mods):
        if key == 0:
            continue
        if count == 8:
            _require(key not in mods[:i] and modernization_allowed(ship, i, key))
        else:
            _require(_kind(key) == 'Modernization' and ITEMS[key]['slot'] == i)
    _counted(words, mods)

    # 23/7-8: dynamically allocated signals and finish, then the entire
    # colour map. An unequipped finish can still have a saved preference.
    ids, mask, pairs = exterior
    _require(len(set(ids)) == len(ids))
    flags = 0
    for key in ids:
        kind = _kind(key)
        _require(kind in _FINISHES or kind == 'Flags')
        if kind == 'Flags':
            flags += 1
        elif kind != 'Camouflage':
            _require(key in ship['permoflages'])
    _require(flags <= ship['maxEquippedFlags'] and len(ids) - flags <= 1)
    _counted(words, ids)
    words.append(mask)
    colors = dict(pairs)
    words.append(len(colors))
    for key, color in sorted(colors.items()):
        _require(_kind(key) in _FINISHES and color in (0, 1))
        words.extend((key, color))

    ids, mask = abilities
    width = sum(bool(options) for options in ship['abilities'])
    _require(len(ids) <= width)
    for i, key in enumerate(ids):
        _require(key == 0 or key in ship['abilities'][i])
    _counted(words, ids)
    words.append(mask)

    # 31/3-4: ensigns have a count but no purchase mask.
    _require(all(_kind(key) == 'Ensign' for key in ensigns))
    _counted(words, ensigns)
    _require(all(type(n) in (int, long) and 0 <= n <= 0xffffffff for n in words))
    return struct.pack('<%dI' % len(words), *words)
