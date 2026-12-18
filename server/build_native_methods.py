"""Build the installed client's method tables, including static components.

Entity methods are size sorted first. Components then append their own size
sorted methods in declaration order. A method name is scoped to its component;
two components exposing rejectInvite/chooseSide still occupy separate slots.
Wire indices are candidates pending verification with build 1219756.
"""
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NUMBERS = dict(INT8='b', UINT8='B', INT16='h', UINT16='H', INT32='i', UINT32='I',
               INT64='q', UINT64='Q', FLOAT='f', FLOAT32='f', FLOAT64='d')


def fixed_size(spec, aliases):
    kind = spec['kind']
    if kind in aliases:
        return fixed_size(aliases[kind], aliases)
    if kind in NUMBERS:
        return struct.calcsize('<' + NUMBERS[kind])
    if kind in ('VECTOR2', 'VECTOR3', 'VECTOR4'):
        return int(kind[-1]) * 4
    if kind in ('ARRAY', 'TUPLE') and 'size' in spec:
        size = fixed_size(spec['element'], aliases)
        return size * spec['size'] if size >= 0 else -1
    if kind == 'FIXED_DICT' and not spec['allow_none']:
        sizes = [fixed_size(f['type'], aliases) for f in spec['fields']]
        return sum(sizes) if all(n >= 0 for n in sizes) else -1
    return -1


def method_table(schema, entity, direction):
    components = sorted((c for c in schema['components'].values() if entity in c['of_entities']),
                        key=lambda c: c['declaration_index'])
    result = []
    for owner in [schema['entities'][entity]] + components:
        seen = set()
        rows = []
        for method in owner[direction + '_methods']:
            if direction != 'client' and not method['exposed']:
                continue
            if method['name'] in seen:
                continue
            seen.add(method['name'])
            sizes = [fixed_size(a['type'], schema['aliases']) for a in method['args']]
            size = sum(sizes) if all(n >= 0 for n in sizes) else -1
            rows.append(dict(method, owner=owner['name'], fixed_size=size))
        result.extend(sorted(rows, key=lambda m: m['fixed_size'] if m['fixed_size'] >= 0 else 100000 + m['variable_header']))
    return [dict(m, exposed_index=i) for i, m in enumerate(result)]


if __name__ == '__main__':
    schema = json.loads((ROOT / 'data/native-schema.json').read_text())
    rows = method_table(schema, 'Account', 'base')
    direct = 119 if len(rows) > 120 else 120
    rows = [dict(m, wire_id=135 + m['exposed_index'] if m['exposed_index'] < direct else 254,
                 sub_id=None if m['exposed_index'] < direct else m['exposed_index'] - direct)
            for m in rows]
    assert schema['build'] == '0.7.12.1219756' and not schema['components']
    (ROOT / 'data/native-port-methods.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
    print('Exported %d native Account methods with overflow addressing' % len(rows))

