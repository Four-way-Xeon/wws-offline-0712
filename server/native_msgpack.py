"""Bounded data-only MessagePack decoding for native port transactions (Python 2)."""
import struct

def dumps(value):
    """Encode data values only, with the same limits as the request decoder."""
    budget = [100000]
    def encode(item, depth=0):
        budget[0] -= 1
        if depth > 40 or budget[0] < 0:
            raise ValueError('MessagePack nesting or allocation limit')
        if item is None: return '\xc0'
        if isinstance(item, bool): return '\xc3' if item else '\xc2'
        if isinstance(item, (int, long)):
            if 0 <= item < 128: return chr(item)
            if -32 <= item < 0: return chr(item + 256)
            for low, high, tag, fmt in ((0,255,204,'B'), (0,65535,205,'H'),
                    (0,4294967295,206,'I'), (0,18446744073709551615,207,'Q'),
                    (-128,127,208,'b'), (-32768,32767,209,'h'),
                    (-2147483648,2147483647,210,'i'), (-9223372036854775808,9223372036854775807,211,'q')):
                if low <= item <= high: return chr(tag) + struct.pack('>' + fmt, item)
            raise ValueError('MessagePack integer range')
        if isinstance(item, float): return '\xcb' + struct.pack('>d', item)
        if isinstance(item, unicode): item = item.encode('utf-8')
        if isinstance(item, str):
            size = len(item)
            if size > 1024 * 1024: raise ValueError('MessagePack string limit')
            return ((chr(160 + size) if size < 32 else
                     '\xda' + struct.pack('>H',size) if size <= 65535 else
                     '\xdb' + struct.pack('>I',size)) + item)
        if isinstance(item, (list, tuple, dict)):
            size = len(item)
            if size > 10000: raise ValueError('MessagePack collection limit')
            mapping = isinstance(item, dict)
            prefix = (chr((128 if mapping else 144) + size) if size < 16 else
                      chr(222 if mapping else 220) + struct.pack('>H', size))
            if mapping:
                if any(not isinstance(key, (str, unicode, int, long)) for key in item):
                    raise ValueError('Unsupported MessagePack map key')
                return prefix + ''.join(encode(key,depth+1)+encode(val,depth+1) for key,val in item.items())
            return prefix + ''.join(encode(val,depth+1) for val in item)
        raise ValueError('Unsupported MessagePack value type')
    result = encode(value)
    if len(result) > 1024 * 1024: raise ValueError('MessagePack output limit')
    return result

def loads(data):
    offset, budget = [0], [100000]
    def take(size):
        begin = offset[0]
        if size < 0 or begin + size > len(data):
            raise ValueError('Truncated MessagePack')
        offset[0] += size
        return data[begin:begin + size]
    def number(fmt):
        return struct.unpack('>' + fmt, take(struct.calcsize(fmt)))[0]
    def read(depth=0):
        budget[0] -= 1
        if depth > 40 or budget[0] < 0:
            raise ValueError('MessagePack nesting or allocation limit')
        tag = ord(take(1))
        if tag < 128: return tag
        if tag >= 224: return tag - 256
        if 160 <= tag < 192: return take(tag & 31)
        if 144 <= tag < 160: count, kind = tag & 15, 'array'
        elif 128 <= tag < 144: count, kind = tag & 15, 'map'
        elif tag == 192: return None
        elif tag in (194, 195): return tag == 195
        elif tag in (202, 203, 204, 205, 206, 207, 208, 209, 210, 211):
            return number({202:'f', 203:'d', 204:'B', 205:'H', 206:'I', 207:'Q', 208:'b', 209:'h', 210:'i', 211:'q'}[tag])
        elif tag in (196, 197, 198, 217, 218, 219):
            return take(number({196:'B', 197:'H', 198:'I', 217:'B', 218:'H', 219:'I'}[tag]))
        elif tag in (220, 221, 222, 223):
            count = number('H' if tag in (220, 222) else 'I')
            kind = 'array' if tag in (220, 221) else 'map'
        else: raise ValueError('Unsupported MessagePack extension tag %d' % tag)
        if count > 10000: raise ValueError('MessagePack collection limit')
        if kind == 'array': return [read(depth + 1) for _ in range(count)]
        result = {}
        for _ in range(count):
            key = read(depth + 1)
            if not isinstance(key, (str, int, long)): raise ValueError('Unsupported MessagePack map key')
            if key in result: raise ValueError('Duplicate MessagePack map key')
            result[key] = read(depth + 1)
        return result
    value = read()
    if offset[0] != len(data): raise ValueError('Trailing MessagePack data')
    return value
