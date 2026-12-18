"""Load the installed WoWS entity contracts and encode method argument payloads.

Entity ids follow entities.xml. Native exposed method ids and packet framing are
deliberately not guessed. Unsupported codecs fail explicitly.
"""
import json
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NUMBERS = {'INT8': 'b', 'UINT8': 'B', 'INT16': 'h', 'UINT16': 'H', 'INT32': 'i',
           'UINT32': 'I', 'INT64': 'q', 'UINT64': 'Q', 'FLOAT': 'f', 'FLOAT32': 'f', 'FLOAT64': 'd'}


def packed_length(length):
    if not isinstance(length, int) or not 0 <= length <= 0xffffff:
        raise ValueError('Invalid Mercury packed length')
    return bytes([length]) if length < 255 else b'\xff' + length.to_bytes(3, 'little')


def type_spec(node):
    kind = (node.text or '').strip()
    result = {'kind': kind}
    if kind in {'ARRAY', 'TUPLE'}:
        result['element'] = type_spec(node.find('of'))
        if node.findtext('size'):
            result['size'] = int(node.findtext('size'))
    if kind == 'FIXED_DICT':
        result['fields'] = [{'name': field.tag, 'type': type_spec(field.find('Type'))}
                            for field in node.find('Properties')]
        result['allow_none'] = node.findtext('AllowNone', '').strip().lower() == 'true'
    if kind == 'USER_TYPE':
        wire = node.find('Type')
        result['wire_type'] = type_spec(wire) if wire is not None else None
        result['implemented_by'] = node.findtext('implementedBy', '').strip()
    return result


class NativeSchema:
    def __init__(self, source=None):
        self.source = source or ROOT / 'schema-source/scripts'
        self.aliases = {node.tag: type_spec(node) for node in ET.parse(self.source / 'entity_defs/alias.xml').getroot()}
        self.entities = {}
        declarations = ET.parse(self.source / 'entities.xml').getroot().find('ClientServerEntities')
        for index, declaration in enumerate(declarations, start=1):
            self.entities[declaration.tag] = self.read_entity(declaration.tag, index)
        self.components = {}
        # 1219756 declares all entity methods directly or through interfaces.
        if not (self.source / 'components.xml').exists():
            return
        for index, declaration in enumerate(ET.parse(self.source / 'components.xml').getroot(), start=1):
            name = declaration.tag
            path = self.source / 'component_defs' / (name + '.def')
            contract = self.read_entity(name, None, path)
            contract['declaration_index'] = index
            contract['wire_component_id'] = None
            contract['of_entities'] = [node.tag for node in ET.parse(path).getroot().findall('ofEntity/*')]
            self.components[name] = contract

    def read_entity(self, name, entity_id, definition=None):
        result = {'name': name, 'entity_id': entity_id, 'native_method_ids_verified': False,
                  'properties': [], 'client_methods': [], 'base_methods': [], 'cell_methods': []}
        active = set()

        def merge(path):
            path = path.resolve()
            if path in active:
                raise ValueError('Interface inheritance cycle')
            active.add(path)
            tree = ET.parse(path).getroot()
            if tree.findtext('Parent'):
                merge(self.source / 'entity_defs' / (tree.findtext('Parent').strip() + '.def'))
            for interface in tree.findall('Implements/Interface'):
                merge(self.source / 'entity_defs/interfaces' / (interface.text.strip() + '.def'))
            for prop in tree.findall('Properties/*'):
                result['properties'].append({'name': prop.tag, 'type': type_spec(prop.find('Type')),
                                             'flags': prop.findtext('Flags', '').strip(),
                                             'default_text': prop.findtext('Default')})
            for section, key in [('ClientMethods', 'client_methods'), ('BaseMethods', 'base_methods'), ('CellMethods', 'cell_methods')]:
                for method in tree.findall(section + '/*'):
                    args = list(method.findall('Arg'))
                    named = method.find('Args')
                    if named is not None:
                        args = list(named)
                    result[key].append({'name': method.tag,
                                        'args': [{'name': node.tag if node.tag != 'Arg' else str(index), 'type': type_spec(node)}
                                                 for index, node in enumerate(args)],
                                        'exposed': method.find('Exposed') is not None,
                                        'return_values': [{'name': node.tag, 'type': type_spec(node)} for node in method.findall('ReturnValues/*')],
                                        'variable_header': int((method.findtext('VariableLengthHeaderSize') or '').strip() or '1'),
                                        'wire_id': None})
            active.remove(path)

        merge(definition or self.source / 'entity_defs' / (name + '.def'))
        return result

    def encode(self, spec, value, seen=()):
        kind = spec['kind']
        if kind in self.aliases:
            if kind in seen:
                raise ValueError('Type alias cycle')
            return self.encode(self.aliases[kind], value, seen + (kind,))
        if kind in NUMBERS:
            return struct.pack('<' + NUMBERS[kind], value)
        if kind in {'STRING', 'UNICODE_STRING', 'BLOB'}:
            if kind == 'BLOB' and not isinstance(value, bytes):
                raise TypeError('BLOB requires bytes')
            data = value if isinstance(value, bytes) else value.encode('utf-8')
            return packed_length(len(data)) + data
        if kind in {'ARRAY', 'TUPLE'}:
            if not isinstance(value, (list, tuple)):
                raise TypeError('Sequence required')
            if 'size' in spec and len(value) != spec['size']:
                raise ValueError('Fixed array size mismatch')
            prefix = b'' if 'size' in spec else packed_length(len(value))
            return prefix + b''.join(self.encode(spec['element'], item, seen) for item in value)
        if kind == 'FIXED_DICT':
            if value is None and spec['allow_none']:
                return b'\x00'
            if not isinstance(value, dict):
                raise TypeError('Dictionary required')
            expected = {field['name'] for field in spec['fields']}
            if set(value) != expected:
                raise ValueError('Fixed dictionary fields mismatch')
            prefix = b'\x01' if spec['allow_none'] else b''
            return prefix + b''.join(self.encode(field['type'], value[field['name']], seen) for field in spec['fields'])
        if kind.startswith('VECTOR') and kind in {'VECTOR2', 'VECTOR3', 'VECTOR4'}:
            count = int(kind[-1])
            if len(value) != count:
                raise ValueError('Vector component count mismatch')
            return struct.pack('<' + 'f' * count, *value)
        # A USER_TYPE requires the named converter. Do not silently send the raw value.
        raise NotImplementedError('Native codec not implemented: ' + kind)

    def decode(self, spec, payload):
        """Decode one exact payload, with bounded allocations and no code execution."""
        data = memoryview(payload)
        offset = 0

        def take(count):
            nonlocal offset
            if count < 0 or offset + count > len(data):
                raise ValueError('Truncated native payload')
            result = data[offset:offset + count]
            offset += count
            return result

        def length():
            first = take(1)[0]
            return first if first < 255 else int.from_bytes(take(3), 'little')

        def read(current, seen=(), depth=0):
            if depth > 64:
                raise ValueError('Native type nesting limit')
            kind = current['kind']
            if kind in self.aliases:
                if kind in seen:
                    raise ValueError('Type alias cycle')
                return read(self.aliases[kind], seen + (kind,), depth + 1)
            if kind in NUMBERS:
                fmt = '<' + NUMBERS[kind]
                return struct.unpack(fmt, take(struct.calcsize(fmt)))[0]
            if kind in {'STRING', 'UNICODE_STRING', 'BLOB'}:
                value = bytes(take(length()))
                # STRING is a Python 2 byte string and can contain arbitrary bytes.
                return value.decode('utf-8') if kind == 'UNICODE_STRING' else value
            if kind in {'ARRAY', 'TUPLE'}:
                count = current['size'] if 'size' in current else length()
                if count > 100000:
                    raise ValueError('Native sequence length limit')
                values = [read(current['element'], seen, depth + 1) for _ in range(count)]
                return tuple(values) if kind == 'TUPLE' else values
            if kind == 'FIXED_DICT':
                if current['allow_none']:
                    flag = take(1)[0]
                    if flag == 0:
                        return None
                    if flag != 1:
                        raise ValueError('Invalid optional dictionary marker')
                return {field['name']: read(field['type'], seen, depth + 1) for field in current['fields']}
            if kind in {'VECTOR2', 'VECTOR3', 'VECTOR4'}:
                count = int(kind[-1])
                return tuple(struct.unpack('<' + 'f' * count, take(count * 4)))
            raise NotImplementedError('Native codec not implemented: ' + kind)

        value = read(spec)
        if offset != len(data):
            raise ValueError('Trailing bytes after native payload')
        return value

    def method_contract(self, owner, method, direction='client', component=False):
        if direction not in {'client', 'base', 'cell'}:
            raise ValueError('Unknown method direction')
        methods = (self.components if component else self.entities)[owner][direction + '_methods']
        matches = [item for item in methods if item['name'] == method]
        if len(matches) != 1:
            raise ValueError('Method is missing or ambiguous')
        return matches[0]

    def encode_method(self, owner, method, args, direction='client', component=False):
        contract = self.method_contract(owner, method, direction, component)
        if len(args) != len(contract['args']):
            raise ValueError('Method argument count mismatch')
        return b''.join(self.encode(spec['type'], value) for spec, value in zip(contract['args'], args))

    def encode_client_method(self, entity, method, args):
        return self.encode_method(entity, method, args)

    def decode_method(self, owner, method, payload, direction='client', component=False):
        contract = self.method_contract(owner, method, direction, component)
        # Treat arguments as one fixed tuple so individual values cannot swallow a
        # neighbour's bytes, and the last value must consume the payload exactly.
        spec = {'kind': 'FIXED_DICT', 'allow_none': False,
                'fields': [{'name': str(index), 'type': arg['type']} for index, arg in enumerate(contract['args'])]}
        values = self.decode(spec, payload)
        return [values[str(index)] for index in range(len(contract['args']))]

    def export(self):
        result = {'build': '0.7.12.1219756', 'aliases': self.aliases, 'entities': self.entities,
                  'components': self.components, 'component_contracts_loaded': bool(self.components),
                  'native_wire_adapter_verified': False,
                  'notes': 'Declared entity order, component contracts and argument types only; component dispatch and exposed method ids still require native verification.'}
        output = ROOT / 'data/native-schema.json'
        output.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(json.dumps({'entities': len(self.entities), 'aliases': len(self.aliases),
                          'components': len(self.components),
                          'account_entity_id': self.entities['Account']['entity_id'],
                          'account_client_methods': len(self.entities['Account']['client_methods']),
                          'native_wire_adapter_verified': False}))


if __name__ == '__main__':
    NativeSchema().export()

