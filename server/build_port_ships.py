"""Export just the port fields from the local 1219756 parameter dump."""
from __future__ import print_function
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ROOT, '..', 'inputs', 'research', 'rts-0712-params.full.json')


def export(params):
    ships = {}
    for name, ship in params.items():
        kind = ship.get('typeinfo', {})
        if kind.get('type') != 'Ship':
            continue
        upgrades = ship['ShipUpgradeInfo']
        modules = {}
        for key, spec in upgrades.items():
            if not isinstance(spec, dict) or 'ucType' not in spec:
                continue
            unit = params[key]
            prev = spec.get('prev')
            modules[str(unit['id'])] = dict(
                name=key, type=spec['ucType'], costCR=unit['costCR'], costXP=unit['costXP'],
                prev=params[prev]['id'] if prev else 0,
                # A retired branch refers to a ship absent from this client.
                nextShips=[params[n]['id'] for n in spec.get('nextShips', []) if n in params])
        abilities = [[] for _ in range(5)]
        for slot in ship.get('ShipAbilities', {}).values():
            abilities[slot['slot']] = [params[a[0]]['id'] for a in slot['abils']]
        sid = str(ship['id'])
        if sid in ships:
            raise ValueError('Duplicate ship ID ' + sid)
        ships[sid] = dict(name=name, index=ship['index'], nation=kind['nation'],
                          species=kind['species'], level=ship['level'], group=ship['group'],
                          costCR=upgrades.get('costCR', 0), costXP=upgrades.get('costXP', 0),
                          costGold=upgrades.get('costGold', 0), modules=modules,
                          maxEquippedFlags=ship.get('maxEquippedFlags', 0),
                          permoflages=[params[n]['id'] for n in ship.get('permoflages', [])],
                          abilities=abilities)
    return ships


if __name__ == '__main__':
    with io.open(sys.argv[1] if len(sys.argv) > 1 else SOURCE, encoding='utf-8') as f:
        ships = export(json.load(f))
    if len(ships) != 410 or ships['4293834736']['index'] != 'PASC001':
        raise ValueError('Expected the 0.7.12.1219756 ship catalog')
    with open(os.path.join(ROOT, 'data', 'ships.json'), 'wb') as f:
        rows = [json.dumps(k) + ':' + json.dumps(ships[k], sort_keys=True, separators=(',', ':'))
                for k in sorted(ships)]
        f.write(('{\n' + ',\n'.join(rows) + '\n}\n').encode('ascii'))
    print('Exported', len(ships), 'ships')
