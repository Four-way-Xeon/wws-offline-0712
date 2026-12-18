"""Reduce the 1219756 GameParams dump to the nine naval base upgrade chains."""
from __future__ import print_function
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, 'inputs', 'research', 'rts-0712-params.full.json')


def extract(data):
    items = {k: v for k, v in data.items() if v.get('typeinfo', {}).get('type') == 'ClanSupply'}
    buildings = []
    for name, b in sorted(items.items()):
        if b['typeinfo']['species'] != 'BuildingType':
            continue
        chain = [m for m in items.values() if m.get('buildingType') == name]
        children = {m['previousModifier']: m for m in chain}
        # PCJM080_Monument_dummy has isDummy=False. The common root has no
        # predecessor, a _dummy suffix and no cost or bonus.
        if len(chain) != len(children) or not children[None]['name'].endswith('_dummy'):
            raise ValueError('Unexpected upgrade chain for ' + name)
        dummy = children[None]
        row = dict(index=b['index'], code=b['type'], bonus=dummy['bonusType'], levels=[])
        prev = dummy
        while prev['name'] in children:
            m = children[prev['name']]
            if m['isDummy'] or m['bonusType'] != row['bonus'] or len(row['levels']) >= len(chain):
                raise ValueError('Invalid modifier ' + m['name'])
            row['levels'].append(dict(index=m['index'], cost=m['cost'], value=m['value'],
                                      low=m['shipLevelMin'], high=m['shipLevelMax']))
            prev = m
        if len(row['levels']) != len(chain) - 1:
            raise ValueError('Incomplete upgrade chain for ' + name)
        buildings.append(row)
    if len(items) != 58 or len(buildings) != 9 or sum(len(b['levels']) for b in buildings) != 40:
        raise ValueError('Expected the 1219756 ClanSupply catalog')
    return buildings


if __name__ == '__main__':
    with open(sys.argv[1] if len(sys.argv) > 1 else SOURCE, 'rb') as f:
        rows = extract(json.load(f))
    with open(os.path.join(ROOT, 'server', 'data', 'clan.json'), 'wb') as f:
        f.write((json.dumps(rows, sort_keys=True, indent=2, separators=(',', ': ')) + '\n').encode('ascii'))
    print('Exported 9 facilities and 40 upgrades')
