"""Integrate modern ship identities that have original 1219756 hulls."""
from __future__ import print_function

import argparse
import copy
import ctypes
import hashlib
import json
import os
import sys
import tempfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, 'server')
DATA = os.path.join(SERVER, 'data')
sys.path.insert(0, SERVER)
import ship_extensions


def read_data(file):
    with open(os.path.join(DATA, file), 'rb') as stream:
        return json.load(stream)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def prepare():
    catalogue = read_data('modern-tech-tree.json')
    tree = catalogue['ships']
    gold = catalogue['goldShips']
    stock = read_data('ships.json')
    stock_items = read_data('items.json')
    old_arena = read_data('arena.json')
    old_battle = read_data('arena_battle.json')
    decks = read_data('arena_air.json')
    candidates = {code: entry for code, entry in tree.items() if entry['historical']}
    candidates.update((code, entry) for code, entry in gold.items() if entry['historical'])
    records, port, air, items = {}, {}, {}, {}
    arena, battle = {'health': {}, 'motion': {}}, {}
    successors = {}
    for child, entry in sorted(candidates.items()):
        for parent, costs in entry.get('parents', {}).items():
            if parent not in candidates:
                continue
            original = stock[str(candidates[parent]['historical'])]
            kinds = {module['kind'] for module in tree[parent]['modules'].values() if module['id'] in costs}
            options = [(bool(module['prev']), mid) for mid, module in original['modules'].items()
                       if module['type'] in kinds]
            if options:
                mid = min(options)[1]
                successors.setdefault((parent, mid), []).append(child)
    for code, entry in sorted(candidates.items()):
        original = str(entry['historical'])
        sid = str(entry['id'])
        ship = copy.deepcopy(stock[original])
        special = code in gold
        group = 'special' if special else 'upgradeable'
        level = entry['tier'] if special else ship['level']
        if special and (not ship_extensions.is_gold_base(ship) or
                        (ship['species'] != 'AirCarrier' and ship['level'] != level) or
                        not any(model['sharedPath'] for hull in entry['models'].values() for model in hull)):
            raise ValueError('Expected a compatible original hull and loadout for ' + code)
        next_ships = {}
        for mid, module in ship['modules'].items():
            targets = [candidates[child] for child in successors.get((code, mid), ())]
            module['nextShips'] = [target['id'] for target in targets]
            next_ships[module['name']] = [target['name'] for target in targets]
        costs = dict(costCR=entry['credits'], costXP=entry['xp'])
        if special:
            costs['costGold'] = entry['gold']
        records[entry['name']] = dict(id=entry['id'], index=code, name=entry['name'],
                                     level=level, group=group, groupCustom={},
                                     typeinfo=dict(nation=entry['nation'], species=entry['species'], type='Ship'),
                                     **{'$base': ship['name'],
                                        '$nextShips': next_ships,
                                        '$researchCosts': costs})
        ship.update(costs, name=entry['name'], index=code, group=group, level=level)
        port[sid] = ship
        items[sid] = stock_items[original]
        if ship['species'] == 'AirCarrier':
            air[sid] = decks[original]
        for field, rows in arena.items():
            rows[sid] = old_arena[field][original]
        for field in ship_extensions.BATTLE_FIELDS + ('catapults',):
            old = old_battle[field]
            if original in old:
                battle.setdefault(field, {})[sid] = old[original]
    client = encode(dict(schema=1, build=1219756, records=records))
    package = dict(schema=1, build=1219756, clientSha256=hashlib.sha256(client).hexdigest(),
                   port=port, air=air, arena=arena, battle=battle, items=items, assets={})
    return client, package


def install(refresh=False):
    client, package = prepare()
    client_path, server_path = ship_extensions.CLIENT_DATA, ship_extensions.SERVER_DATA
    previous = {}
    for path in (client_path, server_path):
        if os.path.isfile(path):
            with open(path, 'rb') as stream:
                previous[path] = stream.read()
    if previous:
        if not refresh or len(previous)!=2:
            raise ValueError('A supplemental ship package already exists')
        former = json.loads(previous[server_path])
        if (not set(former['port']).issubset(package['port']) or
                former['clientSha256'] != hashlib.sha256(previous[client_path]).hexdigest() or
                any(former['assets'].get(sid) for sid in former['port'])):
            raise ValueError('The existing package contains a different set of ships')
    updates = ((client_path, client), (server_path, encode(package)))
    staged, applied = [], []
    try:
        for path, payload in updates:
            folder = os.path.dirname(path)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
                staged.append(stream.name)
                stream.write(payload)
        ship_extensions.validate(package, staged[0])
        for source, (path, unused) in zip(staged, updates):
            if not ctypes.windll.kernel32.MoveFileExW(unicode(source), unicode(path), 1):
                raise ctypes.WinError()
            applied.append(path)
    except Exception:
        for path in reversed(applied):
            if path in previous:
                with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), delete=False) as stream:
                    staged.append(stream.name)
                    stream.write(previous[path])
                if not ctypes.windll.kernel32.MoveFileExW(unicode(stream.name), unicode(path), 1):
                    raise ctypes.WinError()
            elif os.path.isfile(path):
                os.remove(path)
        raise
    finally:
        for path in staged:
            if os.path.isfile(path):
                os.remove(path)
    print('Installed %d original hulls, including %d RTS carriers' % (len(package['port']), len(package['air'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Update the generated historical RTS carrier package')
    install(parser.parse_args().refresh)
