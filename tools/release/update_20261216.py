"""One payload for both paths. Only the installed control overlay needs a separate delta."""
from zipfile import ZipFile
import hashlib,struct
from patch_20261215 import OLD_SHA256

OLD_PAYLOAD='aa39059fe15f7fbefffd05ed32709ee3bec31ba2aed2ee3f0794f9c8eff39288'
# The two earlier packages have the same game files, with different instructions.
SAME_GAME='2529dfd35003c2f397f4b639624c883b9fc6a5134fec0303fd6702b3bc691468'
ALT='_patch/overlay-14.wdx'
META={'_meta/upgrade.tsv','_meta/previous.tsv',ALT}

def manifest(p,archive):
    rows={}
    for line in archive.read('_meta/manifest.tsv').decode('utf8').splitlines():
        r=line.split('\t')
        name=p.clean((p.CLIENT if r[0]=='B' else '')+r[1])
        if name in rows:
            p.require(name==p.CLIENT+p.BIN+'res/scripts.zip' and rows[name][0]=='B' and r[0]=='P',name)
        rows[name]=r
    return rows

def render_delta(p,source,commands,expected):
    """Round-trip a WDX1 patch without shipping the stock file."""
    p.require(commands[:4]==b'WDX1','Wrong patch format')
    i=4
    out=bytearray()
    while True:
        n,=struct.unpack_from('<i',commands,i)
        i+=4
        if n==0:break
        p.require(len(out)+abs(n)<=int(expected[2]),'Invalid patch size')
        if n<0:
            out.extend(commands[i:i-n]);i-=n
        else:
            pos,=struct.unpack_from('<i',commands,i);i+=4
            p.require(0<=pos<=len(source)-n,'Invalid patch range')
            out.extend(source[pos:pos+n])
    p.require(i==len(commands) and len(out)==int(expected[2]) and p.sha(out)==expected[3],expected[1])
    return bytes(out)

def embed(p,archive):
    previous=p.ROOT/'inputs'/'战舰世界_0.7.12_离线端_蟑螂锅锅_20261214.exe'
    overlay=p.CLIENT+p.MOD+'scripts.zip'
    require=p.require
    require(p.filehash(previous)==OLD_SHA256,'Unrecognized 14 December installer')
    with ZipFile(previous)as old,previous.open('rb')as source:
        source.seek(min(i.header_offset for i in old.infolist()))
        require(hashlib.file_digest(source,'sha256').hexdigest()==OLD_PAYLOAD,'Unexpected baseline')
        a,b=manifest(p,old),manifest(p,archive)
        require(not set(a)-set(b),'Previous files would become obsolete')
        keys=sorted(k for k,v in b.items() if k not in a or a[k][3]!=v[3])
        require({overlay,'server/port_arena.py','server/arena_fleet.py'}<=set(keys),'Missing guest or controls')
        require(all(a[k][:4]==b[k][:4] for k in set(b)-set(keys)),'Stock client changed')
        require(all('..' not in k and not any(s in k.lower() for s in
          ('/state/','/saves/','preferences.xml','/network-sessions/','/profile/','/login.xml','local-login',
           '.pkg','.sqlite','.pem','.pubkey','worldofwarships.exe','/res/','/idx/')) for k in keys),'Unexpected private or stock file')
        rows=[]
        original=[]
        before=set(archive.namelist())
        for key in keys:
            r=b[key][:]
            oldrow=a.get(key)
            original.append([key,oldrow[3] if oldrow else '-'])
            require(r[0] in ('A','P'),'Unsupported upgrade operation')
            if r[0]=='A':
                require(key in before and archive.getinfo(key).file_size==int(r[2]),key)
            else:
                require(r[4] in before and r[4].startswith('_patch/') and key.startswith(p.CLIENT+p.MOD),key)
                if key==overlay:
                    # An installed port already has a modified res/scripts.zip. Use its
                    # independent 14th overlay as the input, even if stock is unavailable.
                    stock=(p.BASE/p.BIN/'res/scripts.zip').read_bytes()
                    require(p.sha(stock)==r[8]==oldrow[8],key)
                    first=render_delta(p,stock,old.read(oldrow[4]),oldrow)
                    final=render_delta(p,stock,archive.read(r[4]),r)
                    change=p.patch(first,final,True)
                    require(render_delta(p,first,change,r)==final,'Overlay update mismatch')
                    r[4:]=[ALT,key,'0',oldrow[2],oldrow[3]]
                    p.add(archive,ALT,change,8)
                else:
                    r[5]=p.CLIENT+r[5]
                    require(r[5] in a and a[r[5]][0]=='B',r[5])
            rows.append(r)
        for name,table in [('upgrade',rows),('previous',original)]:
            p.add(archive,'_meta/'+name+'.tsv',''.join('\t'.join(r)+'\n'for r in table).encode())
        require(set(archive.namelist())-before==META,'Unexpected update entries')
    return dict(old=OLD_PAYLOAD,same=SAME_GAME,count=len(keys),added=sum(k not in a for k in keys),
                deltas=sum(r[0]=='P'for r in rows),overhead=sum(archive.getinfo(k).compress_size for k in META))
