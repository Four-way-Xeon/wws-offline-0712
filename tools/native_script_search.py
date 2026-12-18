"""Search native script names and string constants statically (Python 2)."""
from __future__ import print_function
import json
import marshal
import sys
import types
import zipfile
from native_script_inspect import ROOT
from native_script_codec import decode
import os


def walk(code,path='root'):
    yield path,code
    for i,value in enumerate(code.co_consts):
        if isinstance(value,types.CodeType):
            for row in walk(value,path+'/'+str(i)):
                yield row


if __name__=='__main__':
    rows = []
    terms = [term.lower() for term in sys.argv[1:]]
    with zipfile.ZipFile(os.path.join(ROOT,'server/client/bin/1219756/res/scripts.zip')) as source:
        for name in source.namelist():
            if not name.endswith('.pyc'):
                continue
            raw = source.read(name)
            root = marshal.loads(raw[8:])
            if len(root.co_consts)>3 and isinstance(root.co_consts[3],basestring):
                try:
                    root = decode(raw)
                except (TypeError,ValueError,IndexError,KeyError):
                    pass # Some stdlib modules are ordinary Python bytecode.
            for path,code in walk(root):
                fields = list(code.co_names)+[v for v in code.co_consts if isinstance(v,basestring)]
                matches = [value for value in fields if any(term in value.lower() for term in terms)]
                if matches:
                    rows.append(dict(module=name,path=path,matches=matches,
                                     args=code.co_varnames[:code.co_argcount],names=code.co_names))
    print(json.dumps(rows,indent=2))
