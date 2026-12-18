"""Read/repack 1219756 resource envelopes as data, without executing them."""
import base64
import marshal
import types
import zlib


def replace_code(code,bytecode=None,constants=None):
    return types.CodeType(code.co_argcount,code.co_nlocals,code.co_stacksize,
        code.co_flags,code.co_code if bytecode is None else bytecode,
        code.co_consts if constants is None else constants,code.co_names,
        code.co_varnames,code.co_filename,code.co_name,code.co_firstlineno,
        code.co_lnotab,code.co_freevars,code.co_cellvars)


def unpack_stage2(stage1):
    key = stage1.co_code
    encrypted = stage1.co_consts[3]
    decoded = ''.join(chr(ord(b)^ord(key[i%len(key)])) for i,b in enumerate(encrypted))
    return marshal.loads(zlib.decompress(base64.b64decode(decoded)))


def mapping(stage2):
    swap = stage2.co_consts[8].co_consts[1]
    if set(swap)!=set(range(256)) or set(swap.values())!=set(range(256)):
        raise ValueError('Unknown native byte permutation')
    def transform(value):
        byte = swap[value]^stage2.co_consts[9]
        return ((byte&stage2.co_consts[10])|
            ((byte>>stage2.co_consts[11])&stage2.co_consts[12])|
            ((byte&stage2.co_consts[12])<<stage2.co_consts[11]))^stage2.co_consts[13]
    return dict((i,transform(i)) for i in range(256))


def decode(raw):
    first = marshal.loads(raw[8:])
    table = mapping(unpack_stage2(first))
    third = marshal.loads(''.join(chr(table[ord(b)]) for b in first.co_code)[::-1])
    return marshal.loads(zlib.decompress(base64.b64decode(third.co_code.split('<<<>>>')[1][::-1])))


def wrap(original,code):
    stage1 = marshal.loads(original[8:])
    stage2 = unpack_stage2(stage1)
    table = mapping(stage2)
    raw3 = ''.join(chr(table[ord(b)]) for b in stage1.co_code)[::-1]
    stage3 = marshal.loads(raw3)
    serialized = marshal.dumps(stage3)
    if not raw3.startswith(serialized):
        raise ValueError('Stage 3 did not round trip')
    prefix,_ = stage3.co_code.split('<<<>>>')
    payload = marshal.dumps(code)
    next3 = replace_code(stage3,prefix+'<<<>>>'+base64.b64encode(zlib.compress(payload))[::-1])
    inverse = dict((v,k) for k,v in table.items())
    bytecode = ''.join(chr(inverse[ord(b)]) for b in (marshal.dumps(next3)+raw3[len(serialized):])[::-1])
    if bytecode[:38]!=stage1.co_code[:38]:
        raise ValueError('Native executable envelope changed')
    encoded = base64.b64encode(zlib.compress(marshal.dumps(stage2)))
    constants = list(stage1.co_consts)
    constants[3] = ''.join(chr(ord(b)^ord(bytecode[i%len(bytecode)])) for i,b in enumerate(encoded))
    packed = original[:8]+marshal.dumps(replace_code(stage1,bytecode,tuple(constants)))
    if marshal.dumps(decode(packed))!=payload:
        raise ValueError('Complete native envelope round trip failed')
    return packed
