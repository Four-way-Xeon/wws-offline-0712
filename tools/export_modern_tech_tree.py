"""Index the locally installed 15.11 technology tree for the 1219756 port.

This exports identifiers, research edges and costs. Native models and ship
definitions stay in their respective clients.
"""
from __future__ import print_function

import argparse
import collections
import gettext
import json
import os
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
from ship_migration_scope import category

BUILD = '15.11.0.13699633'
TREE_GROUPS = ('start', 'upgradeable', 'superShip')
HISTORICAL_SHIPS = {
    'PASA020': 'PASA013', 'PASA026': 'PASA006', 'PASA104': 'PASA004', 'PASA106': 'PASA010',
    'PASA108': 'PASA012', 'PASA110': 'PASA015', 'PJSA104': 'PJSA002',
    'PJSA106': 'PJSA009', 'PJSA108': 'PJSA012', 'PJSA110': 'PJSA017',
    'PASA518': 'PASA508', 'PASA528': 'PASA507', 'PASA598': 'PASA507',
    'PASB528': 'PASB508', 'PASB818': 'PASB508', 'PASB820': 'PASB017', 'PASB918': 'PASB518',
    'PASC599': 'PASC510', 'PASD529': 'PASD709',
    'PBSB918': 'PBSB508', 'PBSD598': 'PBSD517',
    'PFSB599': 'PFSB518', 'PFSB928': 'PFSB508',
    'PGSA518': 'PGSA508', 'PGSA598': 'PGSA508', 'PGSB818': 'PGSB002', 'PGSC890': 'PGSC110',
    'PISB708': 'PISB508', 'PISB908': 'PISB508',
    'PJSA518': 'PJSA507', 'PJSA598': 'PJSA507', 'PJSC718': 'PJSC038',
    'PRSD909': 'PRSD709', 'PZSD598': 'PZSD508',
}


def ship_modules(ship):
    return ((name, row) for name, row in ship['ShipUpgradeInfo'].items()
            if isinstance(row, dict) and 'ucType' in row)


def hull_models(ship):
    result = {}
    for module, upgrade in ship_modules(ship):
        if upgrade['ucType'] != '_Hull':
            continue
        parts = upgrade.get('components', {}).get('hull', [])
        result[module] = sorted({ship[part]['model'] for part in parts if ship[part].get('model')})
    return result


def mount_data(part, params):
    return [dict(node=node, barrels=int(mount['numBarrels']), reload=mount['shotDelay'],
                 ammunition=[params[name]['id'] for name in mount['ammoList']])
            for node, mount in sorted(part.items())
            if isinstance(mount, dict) and mount.get('ammoList') and 'numBarrels' in mount]


def battle_data(ship, params):
    hulls, weapons, abilities = {}, {}, {}
    fields = ('health', 'maxSpeed', 'turningRadius', 'rudderTime', 'visibilityFactor',
              'visibilityFactorByPlane', 'visibilityCoefGKInSmoke', 'draft', 'size', 'armor')
    for module, upgrade in ship_modules(ship):
        components = upgrade.get('components', {})
        if upgrade['ucType'] == '_Hull':
            hull = ship[components['hull'][0]]
            hulls[module] = {key: hull[key] for key in fields if key in hull}
        banks = {}
        for system in ('artillery', 'atba', 'torpedoes', 'pinger', 'depthCharges'):
            parts = []
            for name in components.get(system, []):
                part = ship[name]
                mounts = mount_data(part, params)
                if mounts:
                    parts.append(dict(component=name, range=part.get('maxDist'), mounts=mounts))
            if parts:
                banks[system] = parts
        if banks:
            weapons[module] = banks
    for row in ship.get('ShipAbilities', {}).values():
        if row['abils']:
            abilities[str(row['slot'])] = [dict(id=params[name]['id'], variant=variant)
                                           for name, variant in row['abils']]
    return dict(hulls=hulls, weapons=weapons, abilities=abilities)


def add_assets(tree, modern, historical):
    original_models = set()
    models_by_id = {}
    for ship in historical.values():
        if ship.get('typeinfo', {}).get('type') != 'Ship':
            continue
        models = {path for paths in hull_models(ship).values() for path in paths}
        models_by_id[ship['id']] = models
        original_models.update(models)
    projectiles = {}
    projectile_params = {record['id']: record for record in modern.values()
                         if record.get('typeinfo', {}).get('type') == 'Projectile'}
    for ship in list(tree['ships'].values()) + list(tree['goldShips'].values()):
        definition = modern[ship['name']]
        if (definition['id'], definition['index']) != (ship['id'], ship['name'].split('_', 1)[0]):
            raise ValueError('Ship data and installed catalog disagree: ' + ship['name'])
        hulls = hull_models(definition)
        if not hulls or any(not models for models in hulls.values()):
            raise ValueError('Missing hull model for ' + ship['name'])
        if ship['scope'] == 'gold' and ship['historical']:
            models = {path for paths in hulls.values() for path in paths}
            if not models.issubset(models_by_id[ship['historical']]):
                raise ValueError('Hull path differs from the selected original premium ship: ' + ship['name'])
        ship['models'] = {
            module: [dict(path=path, sharedPath=path in original_models) for path in paths]
            for module, paths in sorted(hulls.items())
        }
        ship['finishes'] = sorted(definition.get('permoflages', []))
        ship['battle'] = battle_data(definition, modern)
        for systems in ship['battle']['weapons'].values():
            for parts in systems.values():
                for part in parts:
                    for mount in part['mounts']:
                        for identity in mount['ammunition']:
                            if identity in projectile_params and identity not in projectiles:
                                ammo = projectile_params[identity]
                                fields = ('name', 'ammoType', 'alphaDamage', 'alphaPiercingHE', 'bulletDiametr',
                                          'bulletMass', 'bulletSpeed', 'bulletAirDrag', 'bulletKrupp',
                                          'bulletWaterDrag', 'bulletDetonator', 'speed', 'maxDist', 'armingTime')
                                projectiles[identity] = {key: ammo[key] for key in fields if key in ammo}
    tree['projectiles'] = projectiles


def export(source, native_ships, native_battle, translations=None):
    if source.get('build') != BUILD or source.get('source') != 'local-installed-GameParams':
        raise ValueError('Expected the locally installed 15.11.0.13699633 catalog')
    items = source['items']
    candidates = {name: row for name, row in items.items()
                  if row.get('typeinfo', {}).get('type') == 'Ship'}
    tree = {name: row for name, row in candidates.items() if row['group'] in TREE_GROUPS}
    early = {name: row for name, row in candidates.items() if row['group'] == 'earlyAccess'}
    known = dict(tree)
    known.update(early)
    scopes = {name: category(row['group'], row['typeinfo']['species'], row['level'],
                             row['ShipUpgradeInfo'].get('costGold', 0), row.get('tags', ()))
              for name, row in candidates.items()}
    gold = {name: row for name, row in candidates.items() if scopes[name] == 'gold'}
    catalog = dict(known)
    catalog.update(gold)
    indexes = {row['index']: name for name, row in catalog.items()}
    if len(catalog) != len(indexes) or len({row['id'] for row in catalog.values()}) != len(catalog):
        raise ValueError('Duplicate ship code or ID in the ship catalog')
    if collections.Counter(row['group'] for row in tree.values()) != {
            'start': 13, 'upgradeable': 382, 'superShip': 23}:
        raise ValueError('Unexpected 15.11 release tree')
    parents = collections.defaultdict(lambda: collections.defaultdict(set))
    result = {}
    native_indexes = {row['index']: sid for sid, row in native_ships.items()}
    gold_ships = {}
    for name, ship in sorted(catalog.items()):
        modules = {}
        upgrade = ship['ShipUpgradeInfo']
        for module_name, row in sorted(ship_modules(ship)):
            unit = items[module_name]
            former = row.get('prev')
            if former and (former not in upgrade or not isinstance(upgrade[former], dict)):
                raise ValueError('Broken module prerequisite for ' + module_name)
            targets = sorted(known[target]['index'] for target in row.get('nextShips', [])
                             if name in known and target in known)
            for target_code in targets:
                parents[target_code][ship['index']].add(unit['id'])
            modules[module_name] = dict(id=unit['id'], kind=row['ucType'], previous=former or '',
                                        next=targets, credits=unit['costCR'], xp=unit['costXP'])
        required = upgrade.get('requiredShip') if name in known else None
        if required:
            if required not in known:
                raise ValueError('Missing ship prerequisite for ' + name)
            parents[ship['index']][known[required]['index']]
        code = ship['index']
        native_id = native_indexes.get(code)
        if native_id:
            old = native_ships[native_id]
            if int(native_id) != ship['id'] or old['nation'] != ship['typeinfo']['nation']:
                raise ValueError('The shared ship ID maps to a different vessel: ' + code)
        elif str(ship['id']) in native_ships:
            raise ValueError('New ship ID collides with the 1219756 catalog: ' + code)
        historical_code = HISTORICAL_SHIPS.get(code)
        historical_id = native_indexes[historical_code] if historical_code else None
        if historical_id:
            base = native_ships[historical_id]
            if (base['species'], base['nation']) != (ship['typeinfo']['species'], ship['typeinfo']['nation']):
                raise ValueError('Incompatible historical ship for ' + code)
        hull_modules = [str(module['id']) for module in modules.values() if module['kind'] == '_Hull']
        fitted = native_battle['health'].get(native_id, {})
        kind = ship['typeinfo']
        title_key = ('IDS_' + code).encode('ascii')
        title = translations.ugettext(title_key) if translations else title_key
        if title == title_key:
            title = name.split('_', 1)[-1].replace('_', ' ')
        output = gold_ships if name in gold else result
        output[code] = dict(id=ship['id'], name=name, title=title, nation=kind['nation'], species=kind['species'],
                            tier=ship['level'], group=ship['group'], credits=upgrade['costCR'], gold=upgrade.get('costGold', 0),
                            scope=scopes[name], xp=upgrade['costXP'], modules=modules, native=int(native_id) if native_id else None,
                            historical=int(historical_id) if historical_id else None,
                            sharedHullModules=sorted(int(module) for module in hull_modules if module in fitted),
                            requiredShip=known[required]['index'] if required else '')
    for code, ship in result.items():
        ship['parents'] = {parent: sorted(units) for parent, units in parents[code].items()}
        for parent in ship['parents']:
            if ship['nation'] != result[parent]['nation'] or ship['tier'] < result[parent]['tier']:
                raise ValueError('Unexpected research edge: %s -> %s' % (parent, code))
        if ship['group'] not in ('start', 'earlyAccess') and not ship['parents']:
            raise ValueError('Missing incoming research edge: ' + code)
    checked = set()

    def validate_branch(code, ancestors):
        if code in ancestors:
            raise ValueError('Circular ship prerequisite: ' + code)
        if code not in checked:
            for parent in result[code]['parents']:
                validate_branch(parent, ancestors | {code})
            checked.add(code)

    for code in result:
        validate_branch(code, set())
    return dict(build=BUILD, ships=result, goldShips=gold_ships)


def read(path):
    with open(path, 'rb') as stream:
        return json.load(stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', help='The installed 15.11 native-port-catalogue.json')
    parser.add_argument('--locale', help='Optional global.mo from the same installation')
    parser.add_argument('--modern-params', help='Full 15.11 GameParams JSON for hull and finish references')
    parser.add_argument('--historical-params', help='Full 0.7.12 GameParams JSON for matching hull paths')
    parser.add_argument('--output', default=os.path.join(ROOT, 'server', 'data', 'modern-tech-tree.json'))
    args = parser.parse_args()
    if bool(args.modern_params) != bool(args.historical_params):
        parser.error('Provide both full GameParams JSON paths to include hull and finish references.')
    base = os.path.join(ROOT, 'server', 'data')
    translations = None
    if args.locale:
        with open(args.locale, 'rb') as stream:
            translations = gettext.GNUTranslations(stream)
    result = export(read(args.source), read(os.path.join(base, 'ships.json')),
                    read(os.path.join(base, 'arena.json')), translations)
    if args.modern_params:
        add_assets(result, read(args.modern_params), read(args.historical_params))
    with open(args.output, 'wb') as stream:
        stream.write((json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii'))
    counts = collections.Counter(ship['group'] for ship in result['ships'].values())
    print('%s: %d released ships, %d early-access ships, %d shared ship IDs' % (
        result['build'], len(result['ships']) - counts['earlyAccess'], counts['earlyAccess'],
        sum(ship['native'] is not None for ship in result['ships'].values())))
    targets = sum(bool(ship['scope']) and ship['group'] != 'earlyAccess' for ship in result['ships'].values())
    print('Migration scope: %d released technology tree ships and %d high-tier gold catalog ships' % (
        targets, len(result['goldShips'])))


if __name__ == '__main__':
    main()
