"""Build compact offline coast heights from the local 1219756 map archives."""
from __future__ import print_function

import base64
import io
import json
import os
import re
import struct
import sys
import xml.etree.ElementTree as XML
import zipfile
import zlib
from array import array


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGES = ('islands', 'ring', 'neighbors', 'ice_islands', 'sleeping_giant', 'path_warrior',
            'ridge', 'new_tierra', 'archipelago', 'solomon_islands', 'passage', 'big_race',
            'new_dawn', 'atlantic', 'north', 'honey', 'fault_line', 'prey', 'two_brothers',
            'tierra_del_fuego', 'shards', 'sea_hope', 'naval_mission', 'north_winter',
            'canada', 'okinawa', 'conquest', 'zigzag', 'estuary', 'gold_harbor')
CHUNK_SIZE = 100
CELLS = 32
CHUNK_FILE = re.compile(r'^([0-9a-f]{4})([0-9a-f]{4})o\.cdata$')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def resources(client, name):
    package = 'spaces_'+name
    with open(os.path.join(client,'bin','1219756','idx',package+'.idx'),'rb') as stream:
        index = stream.read()
    require(index[:4]==b'ISFP','Unexpected package index '+package)
    names,count,volumes,_,names_at,files_at,_ = struct.unpack_from('<4I3Q',index,16)
    require(volumes==1,'Unexpected volume count '+package)
    table = {}
    for pos in range(16+names_at,16+names_at+32*names,32):
        length,relative,key,parent = struct.unpack_from('<4Q',index,pos)
        table[key] = index[pos+relative:pos+relative+length-1].decode('ascii'),parent
    with open(os.path.join(client,'res_packages',package+'_0001.pkg'),'rb') as stream:
        for pos in range(16+files_at,16+files_at+48*count,48):
            key,_,offset,compression,_,size,crc,length = struct.unpack_from('<3Q4IQ',index,pos)
            name,parent = table[key]
            if name!='space.settings' and not CHUNK_FILE.match(name):
                continue
            parts = [name]
            while parent in table:
                folder,parent = table[parent]
                parts.insert(0,folder)
            if len(parts)!=3 or parts[0]!='spaces':
                continue
            require(compression in (0,5),'Unexpected compression '+name)
            stream.seek(offset)
            raw = stream.read(size)
            if compression:
                raw = zlib.decompress(raw,-15)
            require(len(raw)==length and zlib.crc32(raw)&0xffffffff==crc,'Resource CRC mismatch '+name)
            yield '/'.join(parts[:2]),name,raw


def paeth(left, above, corner):
    guess = left+above-corner
    a,b,c = abs(guess-left),abs(guess-above),abs(guess-corner)
    if a<=b and a<=c:
        return left
    return above if b<=c else corner


def png_rgba(raw, expected):
    require(raw[:8]==b'\x89PNG\r\n\x1a\n','Missing height PNG')
    pos,channels = 8,4
    payload = []
    while pos<len(raw):
        length,kind = struct.unpack_from('>I4s',raw,pos)
        chunk = raw[pos+8:pos+8+length]
        pos += length+12
        if kind==b'IHDR':
            require(struct.unpack('>IIBBBBB',chunk)==(expected,expected,8,6,0,0,0),'Unexpected height PNG format')
        elif kind==b'IDAT':
            payload.append(chunk)
        elif kind==b'IEND':
            break
    data = bytearray(zlib.decompress(b''.join(payload)))
    stride = expected*channels
    require(len(data)==(stride+1)*expected,'Unexpected height PNG raster size')
    last = bytearray(stride)
    rows = []
    for offset in range(0,len(data),stride+1):
        kind = data[offset]
        require(0<=kind<=4,'Invalid height PNG filter')
        row = data[offset+1:offset+stride+1]
        if kind:
            for i in range(stride):
                left = row[i-channels] if i>=channels else 0
                corner = last[i-channels] if i>=channels else 0
                if kind==1:
                    predictor = left
                elif kind==2:
                    predictor = last[i]
                elif kind==3:
                    predictor = (left+last[i])//2
                else:
                    predictor = paeth(left,last[i],corner)
                row[i] = (row[i]+predictor)&255
        rows.extend(struct.unpack('<%di'%expected,row))
        last = row
    return rows


def heights(contents):
    with zipfile.ZipFile(io.BytesIO(contents)) as archive:
        # A 128-cell source tile reaches the target grid one level earlier.
        for name in ('terrain2/heights3','terrain2/heights2'):
            with archive.open(name) as stream:
                header = stream.read(36)
                signature = struct.unpack_from('<4s4I2fI',header)
                magic,width,height,_,version,minimum,maximum,_ = signature
                require((magic,version,header[32:36])==(b'hmp\0',4,b'gnpq'),
                        'Unsupported 1219756 terrain record '+name)
                if width==height==CELLS+1:
                    if maximum<-.4:
                        return None
                    raster = stream.read()
                    break
        else:
            raise ValueError('Missing 33-by-33 1219756 terrain height record')
    samples = png_rgba(raster,width)
    require(min(samples)>=minimum*1000-3 and max(samples)<=maximum*1000+3,'Height data disagrees with native range')
    # A tenth of a world unit is adequate for the shoreline. The seabed
    # below two units cannot affect any of the offline contact queries.
    return [max(-20,int(round(sample/100.))) for sample in samples]


def signed_hex(value):
    number = int(value,16)
    return number if number<0x8000 else number-0x10000


def build(client,package):
    map_name,settings,tiles = None,None,{}
    for path,name,raw in resources(client,package):
        if map_name is None:
            map_name = path
        require(path==map_name,'Multiple spaces in '+package)
        if name=='space.settings':
            settings = XML.fromstring(raw)
        else:
            x,z = map(signed_hex,CHUNK_FILE.match(name).groups())
            tiles[x,z] = heights(raw)
    require(settings is not None and tiles,'Missing terrain in '+package)
    bounds = settings.find('bounds')
    minx,minz,maxx,maxz = [int(bounds.get(k,bounds.findtext(k))) for k in ('minX','minY','maxX','maxY')]
    width,height = (maxx-minx+1)*CELLS+1,(maxz-minz+1)*CELLS+1
    flat = array('h',[-20])*(width*height)
    for (x,z),values in sorted(tiles.items()):
        if values is None or not (minx<=x<=maxx and minz<=z<=maxz):
            continue
        x,z = (x-minx)*CELLS,(z-minz)*CELLS
        for i in range(CELLS+1):
            destination,source = width*(z+i)+x,(CELLS+1)*i
            flat[destination:destination+CELLS+1] = array('h',values[source:source+CELLS+1])
    require(max(flat)>0,'No above-water land in '+package)
    if sys.byteorder!='little':
        flat.byteswap()
    binary = flat.tobytes() if hasattr(flat,'tobytes') else flat.tostring()
    return map_name,dict(bounds=[minx*CHUNK_SIZE,minz*CHUNK_SIZE,(maxx+1)*CHUNK_SIZE,(maxz+1)*CHUNK_SIZE],
                     shape=[width,height],step=float(CHUNK_SIZE)/CELLS,
                     grid=base64.b64encode(zlib.compress(binary,9)).decode('ascii'),
                     nativeTerrainEnabled=settings.findtext('terrain/enabled','').strip()=='true')


def main():
    client = os.path.join(ROOT,'server','client')
    output = sys.argv[1] if len(sys.argv)>1 else os.path.join(ROOT,'server','data','arena_terrain.json')
    maps = dict(build(client,name) for name in PACKAGES)
    with open(output,'w') as stream:
        json.dump(dict(version=1,maps=maps),stream,separators=(',',':'),sort_keys=True)
        stream.write('\n')
    print('Exported terrain for '+', '.join(sorted(maps)))


if __name__=='__main__':
    main()
