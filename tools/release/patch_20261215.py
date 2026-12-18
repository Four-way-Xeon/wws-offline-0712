"""Emit an update for the 20261214 installer, strictly limited to changed files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import sys

OLD_SHA256 = '0a10a775fdcd3e285e6898ed5c39b62a3fa881121247b656af73ff0571bc2edb'
FOLDER = 'WWS-Offline-0712/'
FILES = ('Start-0712.ps1', '离线端说明.txt',
         'server/arena_afterbattle.py', 'server/arena_results.py', 'server/native_bootstrap.py',
         'server/port_arena.py', 'server/port_boxes.py', 'server/port_store.py', 'server/port_worker.py',
         'server/network/Start-GuardedGame.ps1', 'server/network/Watch-NetworkGuard.ps1')


def digest(p):
    with p.open('rb') as source:
        return hashlib.file_digest(source,'sha256').hexdigest()


def create(previous, candidate, verification, destination):
    if digest(previous) != OLD_SHA256:
        raise ValueError('Expected the unmodified December 14 release')
    report=json.loads(verification.read_text(encoding='utf8'))
    if report.get('status') != 'PASS' or report.get('exe') != digest(candidate):
        raise ValueError('A verified replacement installer is required')
    if destination.exists() or destination.suffix.lower() != '.zip':
        raise ValueError('Choose an unused ZIP file name')
    guide=Path(__file__).with_name('旧版覆盖说明.txt').read_text(encoding='utf-8-sig')
    with ZipFile(previous) as old, ZipFile(candidate) as new:
        if set(old.namelist()) != set(new.namelist()):
            raise ValueError('The two releases require a different file set')
        changed = {key for key in new.namelist() if old.read(key) != new.read(key)}
        if changed != set(FILES) | {'_meta/manifest.tsv'}:
            raise ValueError('Unexpected payload difference: '+repr(changed ^ set(FILES)))
        with ZipFile(destination,'x',ZIP_DEFLATED,compresslevel=9) as z:
            z.writestr('请先阅读.txt',guide.replace('\n','\r\n').encode('utf-8-sig'))
            for name in FILES:
                z.writestr(FOLDER+name,new.read(name))
        with ZipFile(destination) as z:
            if z.testzip() or not all(z.read(FOLDER+key)==new.read(key) for key in FILES):
                raise ValueError('Update readback differs from the tested installer')
    checksum=digest(destination)
    destination.with_suffix('.sha256').write_bytes((checksum+'  '+destination.name+'\r\n').encode('utf8'))
    print('Verified update files',len(FILES),'bytes',destination.stat().st_size,checksum)


if __name__=='__main__':
    create(*(Path(s) for s in sys.argv[1:]))
