"""Extract 1219756 roster, deck timers and flight data from local GameParams."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def export(params):
    result = {}
    for ship in params.values():
        info = ship.get('typeinfo', {})
        if info.get('type') != 'Ship' or info['species'] != 'AirCarrier':
            continue
        data = dict(decks={}, groups={}, icons={})
        for name, part in ship['ShipUpgradeInfo'].items():
            if not isinstance(part, dict) or 'ucType' not in part:
                continue
            key = str(params[name]['id'])
            for field, refs in part.get('components', {}).items():
                if field not in ('airArmament', 'flightControl', 'fighter', 'diveBomber', 'torpedoBomber'):
                    continue
                ref, = refs
                spec = ship[ref]
                if field == 'airArmament':
                    data['decks'][key] = [spec['planesReserveCapacity'], spec['launchPrepareTime']]
                elif field == 'flightControl':
                    roster, weights = spec['squadrons'], spec['planesReserveAssignment']
                    data['groups'][key] = [roster, {s: weights[s] for s, _ in roster}]
                else:
                    plane = params[spec['planeType']]
                    data['icons'][key] = [plane['typeinfo']['species'], plane['id'],
                                          plane['launchPrepareTime'], plane['launchDelayTime'],
                                          plane['launchMeetingTime'], plane['flightHeight'],
                                          plane['flightRadius'], plane['speedSpinAround']]
        if data['groups']:
            result[str(ship['id'])] = data
    if len(result['4277122768']['groups']) != 3:
        raise ValueError('Expected the local 1219756 GameParams')
    return result


if __name__ == '__main__':
    source = os.path.join(ROOT, 'inputs', 'research', 'rts-0712-params.full.json')
    with open(source, 'rb') as stream:
        catalog = export(json.load(stream))
    target = os.path.join(ROOT, 'server', 'data', 'arena_air.json')
    with open(target, 'wb') as stream:
        stream.write(json.dumps(catalog, sort_keys=True, separators=(',', ':')).encode('ascii'))
