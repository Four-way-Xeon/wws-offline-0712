"""Inspect reachable bytecode in a native 1219756 resource, without executing it."""
from __future__ import print_function
import opcode
import os
import sys
import zipfile
from native_script_codec import decode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def reachable(code):
    pending, seen, rows = [0], set(), []
    raw = code.co_code
    while pending:
        offset = pending.pop()
        if offset in seen or offset >= len(raw):
            continue
        seen.add(offset)
        op = ord(raw[offset])
        arg = ord(raw[offset+1]) | ord(raw[offset+2]) << 8 if op >= 90 else None
        end = offset+(3 if arg is not None else 1)
        value = ''
        if op in opcode.hasconst and arg<len(code.co_consts):
            value = repr(code.co_consts[arg])
        elif op in opcode.hasname and arg<len(code.co_names):
            value = code.co_names[arg]
        elif op in opcode.haslocal and arg<len(code.co_varnames):
            value = code.co_varnames[arg]
        elif op in opcode.hascompare and arg<len(opcode.cmp_op):
            value = opcode.cmp_op[arg]
        target = arg if op in opcode.hasjabs else end+arg if op in opcode.hasjrel else None
        rows.append((offset,opcode.opname[op],arg,value,target))
        if target is not None:
            pending.append(target)
        if opcode.opname[op] not in ('JUMP_ABSOLUTE','JUMP_FORWARD','RETURN_VALUE','RAISE_VARARGS','STOP_CODE'):
            pending.append(end)
    for offset,name,arg,value,target in sorted(rows):
        print('%4d %-24s %-5s %s%s'%(offset,name,'' if arg is None else arg,value,
            '' if target is None else ' -> %d'%target))


if __name__ == '__main__':
    archive = os.path.join(ROOT,'server','client','bin','1219756','res','scripts.zip')
    with zipfile.ZipFile(archive) as source:
        root = decode(source.read(sys.argv[1]))
    for path in sys.argv[2:]:
        code = root
        for part in path.split('/')[1:]:
            code = code.co_consts[int(part)]
        print('PATH',path,'NAME',code.co_name,'ARGS',code.co_varnames[:code.co_argcount])
        reachable(code)
