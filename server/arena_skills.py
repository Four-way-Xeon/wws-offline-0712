"""Resolve the assigned 1219756 commander once per battle. Python 2.7."""
import json
import os

from port_ships import SHIPS

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'arena_skills.json'), 'rb') as f:
    DATA = json.load(f)

_VISIBILITY = dict(AirCarrier='aircraftCarrierCoefficient', Battleship='battleshipCoefficient',
                   Cruiser='cruiserCoefficient', Destroyer='destroyerCoefficient',
                   Submarine='submarineCoefficient')


def compact_crew(sid, crew):
    effectiveness, learned, params = 1., 0, 0
    if crew:
        params = crew[1]
        for skill in crew[5]:
            if 1 <= skill <= 64:
                learned |= 1 << (skill-1)
        if SHIPS[sid]['group'] in ('start','upgradeable') and (crew[6]!=sid or crew[8]>crew[9]):
            effectiveness = .5
    return dict(effectiveness=effectiveness, learnedSkills=learned, paramsId=params)


def resolve(profile):
    mask = profile['learnedSkills']
    if not mask:
        return {}
    overrides = DATA['overrides'].get(str(profile['paramsId']), {})
    factor = profile['effectiveness']
    skills = {}
    for key, base in DATA['default'].iteritems():
        skill = int(key)
        if not mask & (1 << (skill-1)):
            continue
        row = overrides.get(key, base)
        if factor < 1. and row['turnOffOnRetraining']:
            continue
        active = {}
        for field, value in row.iteritems():
            if field in ('isEpic','turnOffOnRetraining'):
                continue
            # Coefficients scale the departure from one. Flat bonuses scale
            # the departure from zero. Do not round fractional tier bonuses.
            neutral = 1. if 'Coefficient' in field or field.endswith('Coef') else 0.
            if field == 'fightersEfficiencyCoefficient':
                neutral = 0.
            active[field] = value if factor == 1. else neutral+(value-neutral)*factor
        skills[skill] = active
    return skills


def visibility_factor(skills, species):
    return skills.get(12,{}).get(_VISIBILITY.get(species),1.)


def reload_bonus(skills, hp, maximum):
    # CrewModifiers.getLastChanceReloadCoefficient runs on the client at
    # the beginning of a reload. Never multiply the wire modifier by it.
    value = skills.get(23)
    if value and maximum:
        missing = max(0.,1.-hp/float(maximum))
        return max(0.,1.-missing*value['timeStep']/value['hpStep'])
    return 1.


def fire_probability(skills, item, catalog):
    key = str(item)
    base = catalog['projectiles'].get(key,0.)
    if not skills or not base:
        return base
    ammo = catalog['shells'].get(key)
    if not ammo and key not in catalog['bombs']:
        return base
    chance = base+skills.get(8,{}).get('probabilityBonus',0.)
    if ammo and ammo['ammoType']=='HE' and 33 in skills:
        size = 'Small' if ammo['bulletDiametr']<=.139 else 'Big'
        chance += skills[33]['chanceToSetOnFireBonus'+size]
    return max(0.,chance)


def _battery(gun, skills, small):
    if small:
        gun['distance'] *= skills.get(9,{}).get('smallGunRangeCoefficient',1.)
        field = 'reloadFactor' if 'mainSlots' in gun else 'delay'
        gun[field] *= skills.get(1,{}).get('smallGunReloadCoefficient',1.)
    if 33 in skills:
        gun['heFactor'] = skills[33]['thresholdPenetrationCoefficient'+('Small' if small else 'Big')]


def configure(ship, modules, skills):
    """Update battle-owned copies only. Item and skill effects multiply once."""
    sid = ship['sid']
    tier = SHIPS[sid]['level']
    hull = DATA['hulls']['%s/%s' % (sid,modules['_Hull'])]
    primary = hull['guns'].get(str(modules.get('_Artillery')), {})
    tubes = hull['tubes'].get(str(modules.get('_Torpedoes')), {})
    ship['skills'] = skills
    ship['systems'] = dict(engine=hull['engine'].get(str(modules.get('_Engine')), {}),
                           rudder=hull['rudder'], guns=primary.get('locations',()),
                           tubes=tubes.get('locations',()))
    if not skills:
        return ship
    ship['hp'] += int(skills.get(25,{}).get('healthPerLevel',0)*tier)
    guns = ship['guns']
    if guns:
        small = primary['small']
        _battery(guns,skills,small)
        if 3 in skills:
            bonus = skills[3]['smallGunBonus' if small else 'bigGunBonus']
            guns['mainSlots'] = [slot[:3]+[slot[3]+bonus]+slot[4:] for slot in guns['mainSlots']]
    if ship['tubes']:
        bank = ship['tubes']
        bank['reloadFactor'] *= skills.get(4,{}).get('launcherCoefficient',1.)
        if 24 in skills:
            bonus = skills[24]
            bank['ammo'] = [[item,speed+bonus['torpedoSpeedBonus'],limit*bonus['torpedoRangeCoefficient'],arming]
                            for item,speed,limit,arming in bank['ammo']]
    for i,gun in enumerate(ship['secondaries']):
        _battery(gun,skills,hull['secondary'][i])
        if 26 in skills:
            gun['radiusFactor'] *= skills[26]['atbaIdealRadiusHi' if tier>=7 else 'atbaIdealRadiusLo']
    strength = skills.get(1,{}).get('airDefenceEfficiencyCoefficient',1.)
    reach = skills.get(9,{}).get('airDefenceRangeCoefficient',1.)
    eligible = primary.get('aa',[])+hull['aa']
    ship['auras'] = [radius*reach for radius in ship['auras']]
    for i,zone in enumerate(ship['aa']):
        zone['strength'] *= strength
        zone['range'] *= reach
        if 27 in skills:
            zone['manual'] = 1.+eligible[i]*(skills[27]['airDefenceSelectedTargetCoefficient']-1.)
    detect = skills.get(7,{}).get('rangeCoefficient',1.)
    ship['vision'] = (ship['vision'][0]*detect,ship['vision'][1])
    repair = skills.get(2,{}).get('critTimeCoefficient',1.)
    for node in ship['fire']:
        node[0] *= skills.get(14,{}).get('probabilityCoefficient',1.)
        node[2] *= repair
    if len(ship['flood'])==3:
        ship['flood'][2] *= repair
    for kind,spec in ship['consumables'].items():
        item = ship['consumables'][kind] = dict(spec)
        if spec['numConsumables']>0:
            item['numConsumables'] += int(skills.get(17,{}).get('additionalConsumables',0))
        item['reloadTime'] *= skills.get(13,{}).get('reloadCoefficient',1.)
        if spec['consumableType']=='crashCrew':
            item['reloadTime'] *= skills.get(5,{}).get('reloadCoefficient',1.)
        elif spec['consumableType']=='smokeGenerator':
            item['radius'] *= skills.get(30,{}).get('radiusCoefficient',1.)
        elif spec['consumableType']=='sonar':
            item['distTorpedo'] *= detect
    return ship
