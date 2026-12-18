"""Offline byte fixtures for the 1219756 scene writer. Python 2.7, no client."""
import binascii
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server'))
from arena_codec import ArenaCodec, message, packed_length


def payload(msg):
    return binascii.unhexlify(msg['data'])


class ArenaCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wire = ArenaCodec()

    def test_packed_lengths_and_utf8(self):
        self.assertEqual(message(9), {'id': 9, 'fixed': False, 'data': ''})
        self.assertEqual(message(16, '\x00\xfe', True)['data'], '00fe')
        self.assertEqual(packed_length(254), '\xfe')
        self.assertEqual(packed_length(255), '\xff\xff\x00\x00')
        self.assertEqual(packed_length(0x123456), '\xff\x56\x34\x12')
        for n in (-1, 0x1000000):
            self.assertRaises(ValueError, packed_length, n)
        self.assertEqual(self.wire.encode(dict(kind='STRING'), u'\u6e2f'), '\x03\xe6\xb8\xaf')
        self.assertRaises(TypeError, self.wire.encode, dict(kind='BLOB'), u'text')

    def test_nullable_and_fixed_collections(self):
        spec = dict(kind='SHIP_CONFIG')
        self.assertIsNone(self.wire.default(spec))
        self.assertEqual(self.wire.encode(spec, None), '\0')
        config = dict(cd='\xff', shipId=0xfedcba98)
        self.assertEqual(self.wire.encode(spec, config), '\1\x98\xba\xdc\xfe\1\xff')
        self.assertRaises(ValueError, self.wire.encode, spec, dict(config, unknown=True))
        self.assertRaises(ValueError, self.wire.encode, spec, dict(cd=''))
        array = dict(kind='TUPLE', size=2, element=dict(kind='VECTOR2'))
        value = self.wire.default(array)
        value[0][0] = 5.
        self.assertEqual(self.wire.encode(array, value), struct.pack('<4f', 5., 0., 0., 0.))
        self.assertRaises(ValueError, self.wire.encode, array, value[:1])
        self.assertRaises(ValueError, self.wire.encode, array['element'], [1, 2, 3])

    def test_client_methods(self):
        fixed = self.wire.method('Account', 'onGameRoomStateInit', [-1, 2, 3, 4])
        self.assertEqual(fixed, dict(id=115, lengthBytes=0, fixed=True, data='ffff020003000400'))
        self.assertEqual(self.wire.method('Avatar', 'onWorldStateReceived', []),
                         dict(id=70, lengthBytes=0, fixed=True, data=''))
        state = dict(playersStates='p', buildingsInfo='x', teamBuildTypeId=-1, arenaUniqueId=1 << 40)
        packet = self.wire.method('Avatar', 'onArenaStateReceived', [state])
        self.assertEqual((packet['id'], packet['lengthBytes'], packet['fixed']), (152, 1, False))
        self.assertEqual(payload(packet), struct.pack('<qb', 1 << 40, -1) + '\1p\1x')
        large = self.wire.method('Vehicle', 'receiveHitLocationsInitialState', [[1], [2]])
        self.assertEqual(large, dict(id=118, lengthBytes=2, fixed=False, data='01010102000000'))
        overflow = self.wire.method('Avatar', 'onGameRoomStateChanged', ['z'])
        self.assertEqual(overflow, dict(id=161, lengthBytes=1, fixed=False, data='07017a'))
        self.assertRaises(ValueError, self.wire.method, 'Avatar', 'onWorldStateReceived', [0])
        self.assertRaises(ValueError, self.wire.method, 'Avatar', 'undefined', [])

    def test_indexed_updates(self):
        self.assertEqual(self.wire.property('BattleLogic', 'timeLeft', 300),
                         dict(id=166, data='2c01', lengthBytes=0, fixed=True))
        self.assertEqual(self.wire.property('BattleLogic', 'debugText', []),
                         dict(id=168, data='00', lengthBytes=1, fixed=False))
        self.assertEqual(self.wire.property('Avatar', 'ownShipId', 1001)['id'], 169)
        self.assertRaises(ValueError, self.wire.property, 'Avatar', 'undefined', 0)

    def test_cell_declaration_order(self):
        values = dict(ownShipId=123, vehiclePosition=(3., 2., 1.), teamId=1)
        packet = self.wire.cell(42, (1., 2., 3.), values)
        self.assertEqual((packet['id'], packet['fixed']), (6, False))
        data = payload(packet)
        self.assertEqual(len(data), 160)
        self.assertTrue(data.startswith(struct.pack('<IHI7fIB3fbB', 42, 0, 0, 1., 2., 3.,
                                                    1., 0., 0., 0., 123, 0, 3., 2., 1., 1, 1)))
        values['isBattleStopped'] = 0
        self.assertEqual(payload(self.wire.cell(42, (1., 2., 3.), values))[56], '\0')
        self.assertRaises(ValueError, self.wire.cell, 42, (1., 2., 3.), {'attrs': {}})

    def test_entity_slices(self):
        pos = (2., 0., -3.)
        enter, create = self.wire.entity('BattleLogic', 500, 2, pos, .25, dict(battleStage=4))
        self.assertEqual(enter, dict(id=16, fixed=True, data='f401000002'))
        self.assertEqual((create['id'], create['fixed']), (12, False))
        head = '\0' + struct.pack('<IH', 500, 11) + '\0\x0abw.default'
        head += struct.pack('<6f', 2., 0., -3., .25, 0., 0.)
        self.assertTrue(payload(create).startswith(head + '\x0a\x00\x04\x01'))
        # Only public client fields are sent. Indices still include private fields.
        avatar = self.wire.entity('Avatar', 501, 3, pos, .25, dict(teamId=1))[1]
        self.assertEqual(payload(avatar)[43:47], '\x05\x01\x01\x05')
        self.assertRaises(ValueError, self.wire.entity, 'Avatar', 501, 3, pos, .25, dict(isFlyMode=1))

    def test_geometry(self):
        msg = self.wire.geometry(7)
        self.assertEqual((msg['id'], msg['fixed']), (9, False))
        self.assertEqual(payload(msg), struct.pack('<IIHH', 7, 1, 0, 0) + '\x12spaces/00_CO_ocean'
                         + struct.pack('<16f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1) + '\0')

    def test_all_client_defaults(self):
        properties, methods = 0, 0
        for entity, info in self.wire.entities.items():
            for p in self.wire.properties(entity):
                msg = self.wire.property(entity, p['name'], self.wire.property_default(p))
                if msg['fixed']:
                    self.assertEqual(len(payload(msg)), self.wire.fixed_size(p['type']))
                properties += 1
            seen = set()
            for m in info['client_methods']:
                if m['name'] in seen:
                    continue
                seen.add(m['name'])
                args = [self.wire.default(a['type']) for a in m['args']]
                packet = self.wire.method(entity, m['name'], args)
                if packet['fixed']:
                    self.assertEqual(len(payload(packet)), sum(self.wire.fixed_size(a['type']) for a in m['args']))
                methods += 1
        self.assertEqual((properties, methods), (100, 289))


if __name__ == '__main__':
    unittest.main()
