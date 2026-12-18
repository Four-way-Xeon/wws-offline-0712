"""Read the two application-local CRT files from the Python Software Foundation MSI.
No system installation or machine-wide runtime registration.
"""
from pathlib import Path
import hashlib, ctypes, subprocess, os

root=Path(__file__).resolve().parents[2]
dest=root/'server/state/superships/release'
msi=dest/'python-2.7.18.amd64.msi'
if not msi.is_file():
    subprocess.run(['curl.exe','--fail','--show-error','--location','-o',str(msi),
                    'https://www.python.org/ftp/python/2.7.18/python-2.7.18.amd64.msi'], check=True)
if hashlib.sha256(msi.read_bytes()).hexdigest()!='b74a3afa1e0bf2a6fc566a7b70d15c9bfabba3756fb077797d16fffa27800c05':
    raise ValueError('Unexpected Python 2.7.18 x64 MSI')
api=ctypes.WinDLL('msi')
MSIHANDLE=ctypes.c_uint
def run(code):
    if code: raise OSError('Windows Installer read failed: %d'%code)
db,view,row=MSIHANDLE(),MSIHANDLE(),MSIHANDLE()
out=dest/'py-runtime'
out.mkdir(exist_ok=True)
cab=out/'python.cab'
try:
    run(api.MsiOpenDatabaseW(str(msi),None,ctypes.byref(db)))
    run(api.MsiDatabaseOpenViewW(db,"SELECT Data FROM _Streams WHERE Name='python'",ctypes.byref(view)))
    run(api.MsiViewExecute(view,None))
    run(api.MsiViewFetch(view,ctypes.byref(row)))
    with cab.open('wb') as f:
        block=ctypes.create_string_buffer(65536)
        while True:
            size=ctypes.c_uint(len(block))
            run(api.MsiRecordReadStream(row,1,block,ctypes.byref(size)))
            if not size.value: break
            f.write(block.raw[:size.value])
finally:
    for handle in (row,view,db):
        if handle.value: api.MsiCloseHandle(handle)
for name in ('msvcr90.dll','Microsoft.VC90.CRT.manifest'):
    subprocess.run([os.path.join(os.environ['SystemRoot'],'System32','expand.exe'),str(cab),'-F:'+name,str(out)],
                   check=True,stdout=subprocess.DEVNULL)
    print(name,(out/name).stat().st_size,hashlib.sha256((out/name).read_bytes()).hexdigest())
cab.unlink()
