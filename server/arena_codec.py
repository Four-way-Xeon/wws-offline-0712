"""Data-only Python 2.7 writer for the local 0.7.12.1219756 scene schema.

The schema owns field order, types and lengths. The scene envelope, client
property numbering and overflow slots follow the local LiveWorldWire reference
and need confirmation with the 1219756 client. No game imports or I/O beyond
reading native-schema.json are needed.
"""
import ast
import binascii
import json
import os
import struct

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'native-schema.json')
NUMBERS = dict(INT8='b', UINT8='B', INT16='h', UINT16='H', INT32='i', UINT32='I',
               INT64='q', UINT64='Q', FLOAT='f', FLOAT32='f', FLOAT64='d')
VECTORS = {'VECTOR2': 2, 'VECTOR3': 3, 'VECTOR4': 4}
CELL = ('ALL_CLIENTS', 'OWN_CLIENT', 'CELL_PUBLIC_AND_OWN')
VISIBLE = CELL + ('BASE_AND_CLIENT',)


def packed_length(length):
    if type(length) not in (int, long) or not 0 <= length <= 0xffffff:
        raise ValueError('Invalid native packed length')
    return chr(length) if length < 255 else '\xff' + struct.pack('<I', length)[:3]


def message(id, data='', fixed=False):
    if type(id) not in (int, long) or not 0 <= id < 255:
        raise ValueError('Invalid message ID')
    if not isinstance(data, str) or type(fixed) is not bool:
        raise TypeError('Expected binary payload and a boolean fixed-size flag')
    return dict(id=id, data=binascii.hexlify(data), fixed=fixed)


def select(entity=None):
    """Select a scene entity, or reset the target to the player's Avatar."""
    return message(26, fixed=True) if entity is None else message(25, struct.pack('<I',entity), True)


def _framed(identifier, data, width):
    if width not in (0, 1, 2, 3, 4):
        raise ValueError('Unsupported length header')
    result = message(identifier, data, width == 0)
    result['lengthBytes'] = width
    return result


def _vector(n, value):
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise ValueError('Vector component count mismatch')
    return struct.pack('<%df' % n, *value)


class ArenaCodec(object):
    def __init__(self):
        with open(SCHEMA, 'rb') as f:
            schema = json.load(f)
        if schema['build'] != '0.7.12.1219756' or schema['components']:
            raise ValueError('Expected the component-free 1219756 schema')
        self.entities = schema['entities']
        self.aliases = schema['aliases']
        self.components = schema['components']
        self._properties = {}
        self._methods = {}

    def _resolve(self, spec):
        seen = set()
        while spec['kind'] in self.aliases:
            name = spec['kind']
            if name in seen:
                raise ValueError('Cyclic type alias')
            seen.add(name)
            spec = self.aliases[name]
        return spec

    def fixed_size(self, spec):
        """Match build_native_methods.fixed_size, including optional dictionaries."""
        spec = self._resolve(spec)
        kind = spec['kind']
        if kind in NUMBERS:
            return struct.calcsize('<' + NUMBERS[kind])
        if kind in VECTORS:
            return VECTORS[kind] * 4
        if kind in ('ARRAY', 'TUPLE') and 'size' in spec:
            size = self.fixed_size(spec['element'])
            return size * spec['size'] if size >= 0 else -1
        if kind == 'FIXED_DICT' and not spec['allow_none']:
            return self._fields_size(spec['fields'])
        return -1

    def _fields_size(self, fields):
        sizes = [self.fixed_size(f['type']) for f in fields]
        return -1 if -1 in sizes else sum(sizes)

    def default(self, spec):
        spec = self._resolve(spec)
        kind = spec['kind']
        if kind in NUMBERS:
            return 0.0 if NUMBERS[kind] in ('f', 'd') else 0
        if kind in VECTORS:
            return [0.0] * VECTORS[kind]
        if kind in ('STRING', 'UNICODE_STRING', 'BLOB'):
            return ''
        if kind in ('ARRAY', 'TUPLE'):
            return [self.default(spec['element']) for _ in xrange(spec.get('size', 0))]
        if kind == 'FIXED_DICT':
            if spec['allow_none']:
                return None
            return {f['name']: self.default(f['type']) for f in spec['fields']}
        raise NotImplementedError('No default for ' + kind)

    def property_default(self, row):
        raw = (row.get('default_text') or '').strip()
        if not raw:
            return self.default(row['type'])
        try:
            return ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            raise ValueError('Unsupported property default for ' + row['name'])

    def encode(self, spec, value):
        spec = self._resolve(spec)
        kind = spec['kind']
        if kind in NUMBERS:
            return struct.pack('<' + NUMBERS[kind], value)
        if kind in VECTORS:
            return _vector(VECTORS[kind], value)
        if kind in ('STRING', 'UNICODE_STRING', 'BLOB'):
            if isinstance(value, unicode) and kind != 'BLOB':
                value = value.encode('utf-8')
            if not isinstance(value, str):
                raise TypeError('Expected bytes for ' + kind)
            return packed_length(len(value)) + value
        if kind in ('ARRAY', 'TUPLE'):
            if not isinstance(value, (tuple, list)):
                raise TypeError('Expected a sequence')
            if 'size' in spec and len(value) != spec['size']:
                raise ValueError('Fixed array size mismatch')
            prefix = '' if 'size' in spec else packed_length(len(value))
            return prefix + ''.join(self.encode(spec['element'], x) for x in value)
        if kind == 'FIXED_DICT':
            if spec['allow_none'] and value is None:
                return '\x00'
            if not isinstance(value, dict) or set(value) != {f['name'] for f in spec['fields']}:
                raise ValueError('Fixed dictionary fields mismatch')
            prefix = '\x01' if spec['allow_none'] else ''
            return prefix + ''.join(self.encode(f['type'], value[f['name']]) for f in spec['fields'])
        raise NotImplementedError('No native encoding for ' + kind)

    def properties(self, entity):
        if entity not in self._properties:
            rows = [p for p in self.entities[entity]['properties'] if p['flags'] in VISIBLE]
            def order(row):
                size = self.fixed_size(row['type'])
                return size if size >= 0 else 100000
            self._properties[entity] = sorted(rows, key=order)
        return self._properties[entity]

    def property(self, entity, name, value):
        for i, prop in enumerate(self.properties(entity)):
            if prop['name'] == name:
                data = self.encode(prop['type'], value)
                return _framed(162 + i, data, 0 if self.fixed_size(prop['type']) >= 0 else 1)
        raise ValueError('Unknown client property %s.%s' % (entity, name))

    def nested_state(self,entity,previous,path,value,slice_end=None):
        """Encode a BigWorld nested setter using the old live array lengths."""
        fields = self.properties(entity)
        prop = next(i for i,row in enumerate(fields) if row['name']=='state')
        bits = [(1,1),((len(fields)-1).bit_length(),prop)]
        spec = self._resolve(fields[prop]['type'])
        current = previous
        for depth,step in enumerate(path):
            sliced = slice_end is not None and depth==len(path)-1
            descend = depth<len(path)-1
            if spec['kind']=='FIXED_DICT':
                rows = spec['fields']
                index = next(i for i,row in enumerate(rows) if row['name']==step)
                count,child = len(rows),rows[index]['type']
            else:
                count,child = len(current),spec['element']
                index = step
            bits.append((1,int(descend)))
            width = (count if sliced else count-1).bit_length()
            bits.append((width,index))
            if sliced:
                bits.append((width,slice_end))
            elif descend:
                current = current[step]
                spec = self._resolve(child)
        number,size = 0,0
        for width,index in bits:
            number = (number<<width)|index
            size += width
        padding = (-size)%8
        number <<= padding
        header = ''.join(chr((number>>i)&255) for i in xrange(size+padding-8,-1,-8))
        # 1219756 registrations immediately before updateEntity (0x43).
        if slice_end is not None:
            return message(0x42,header+''.join(self.encode(child,item) for item in value))
        return message(0x41,header+self.encode(child,value))

    def _client_methods(self, entity):
        if entity not in self._methods:
            seen, rows = set(), []
            for row in self.entities[entity]['client_methods']:
                if row['name'] in seen:
                    continue
                seen.add(row['name'])
                size = self._fields_size(row['args'])
                sort_key = size if size >= 0 else 100000 + row['variable_header']
                rows.append((sort_key, row, size))
            rows.sort(key=lambda item: item[0])
            self._methods[entity] = {row['name']: (i, row, size)
                                     for i, (_, row, size) in enumerate(rows)}
        return self._methods[entity]

    def method(self, entity, name, args):
        table = self._client_methods(entity)
        if name not in table:
            raise ValueError('Unknown client method %s.%s' % (entity, name))
        index, row, size = table[name]
        if len(args) != len(row['args']):
            raise ValueError('Wrong argument count for %s.%s' % (entity, name))
        data = ''.join(self.encode(field['type'], value) for field, value in zip(row['args'], args))
        # 68..161 are client methods. Each shared slot reserves one byte for
        # the sub-index. Use the reference Variable8 envelope for shared slots.
        shared = max(0, (len(table) - 94 + 254) // 255)
        direct = 94 - shared
        if index < direct:
            return _framed(68 + index, data, 0 if size >= 0 else row['variable_header'])
        slot, sub = divmod(index - direct, 256)
        return _framed(68 + direct + slot, chr(sub) + data, 1)

    def _value(self, row, supplied):
        value = supplied[row['name']] if row['name'] in supplied else self.property_default(row)
        return self.encode(row['type'], value)

    @staticmethod
    def _validate(rows, values):
        extra = set(values) - {p['name'] for p in rows}
        if extra:
            raise ValueError('Not a property of this entity slice: ' + ', '.join(sorted(extra)))

    def cell(self, space, position, values):
        # CreateCellPlayer uses declaration order, unlike indexed updates.
        rows = [p for p in self.entities['Avatar']['properties'] if p['flags'] in CELL]
        self._validate(rows, values)
        head = struct.pack('<IHI', space, 0, 0) + _vector(3, position) + struct.pack('<4f', 1., 0., 0., 0.)
        # The 1219756 base-player payload omits the static-component count.
        # Use the same convention here until a native cell test confirms it.
        return message(6, head + ''.join(self._value(p, values) for p in rows))

    def entity(self, entity, entity_id, alias, position, yaw, values):
        rows = [(i, row) for i, row in enumerate(self.properties(entity)) if row['flags'] == 'ALL_CLIENTS']
        self._validate([row for _, row in rows], values)
        body = '\x00' + struct.pack('<IH', entity_id, self.entities[entity]['entity_id'])
        body += '\x00\x0abw.default' + _vector(3, position) + struct.pack('<3f', yaw, 0., 0.)
        body += chr(len(rows)) + ''.join(chr(i) + self._value(row, values) for i, row in rows)
        return [message(16, struct.pack('<IB', entity_id, alias), True), message(12, body)]

    def geometry(self, space, name='spaces/00_CO_ocean'):
        if isinstance(name,unicode):
            name=name.encode('ascii')
        identity = [float(i in (0, 5, 10, 15)) for i in range(16)]
        data = struct.pack('<IIHH', space, 1, 0, 0) + packed_length(len(name)) + name
        return message(9, data + struct.pack('<16f', *identity) + '\x00')
