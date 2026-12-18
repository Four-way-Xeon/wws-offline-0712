"""Convert the supplied 13699633 battle command effects for 1219756.

Newer compiled particle records cannot be loaded directly by the old client.
Keep the atlas regions, per-ship ports and keyframes on scene graph sprites.
"""
import io
import re
import struct
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image
from ship_asset_builder import (IDENTITY, Packages, add, check, index_buffer,
                                make_visual, model_xml, paths_for, primitive_file, read, xml)


DIRECTORY = 'content/gameplay/xi/commands/'
MODEL_NAMES = ('beam', 'glow')
COMMAND_FILES = frozenset(DIRECTORY + name + ext for name in MODEL_NAMES
                          for ext in ('.dds', '.model', '.mfm', '.visual', '.primitives'))


def texture(pkg, key):
    """Read the original 4096px atlas page containing this region."""
    atlas = pkg.get('particles/textures/particles.atlas').decode('utf-8')
    pages = re.split(r'page "([^"]+)" (\d+) (\d+)', atlas)
    for name, w, h, entries in zip(*[iter(pages[1:])] * 4):
        m = re.search(r'"' + re.escape(key) + r'"\s*\{\s*([^}]+)\}', entries)
        if m:
            w, h = int(w), int(h)
            raw = pkg.get('particles/textures/' + name[:-1] + '0')
            check(read('II', raw, 12) == (h, w) and raw[84:88] == b'DXT5', name)
            coords = [round(size * float(f)) for size, f in zip((w,h,w,h), m[1].split())]
            image = Image.open(io.BytesIO(raw)).crop(tuple(coords)).convert('RGBA')
            check(image.size == ((256,512) if key == 'LightBeam' else (128,128)), key)
            check(image.getchannel('A').getextrema()[1] > 230, key)
            return image
    raise ValueError('Unknown particle texture ' + key)


def particles(assets, path):
    """Emitter fields from the high preset in build 13699633 (456 bytes)."""
    buf = assets.raw

    def ptr(at):
        return at + read('Q', buf, at+8)[0]

    def string(at):
        n = read('Q', buf, at)[0]
        start = ptr(at)
        check(0 < n < 128 and buf[start+n-1] == 0, path)
        return buf[start:start+n-1].decode('ascii')

    def floats(at, count):
        return [round(x, 6) for x in read(str(count)+'f', buf, at)]

    section, index = assets.records[assets.keys[path.lower()+'/high']]
    check(section == 5, path)
    base = assets.tables[5] + index*16
    count = read('I', buf, base+4)[0]
    check(count in (3,4), path)
    result = {}
    for i in range(count):
        at = ptr(base) + i*456
        key = string(at+408)
        check(key not in result, (path,key))
        size = floats(ptr(at+208), 1 if read('I',buf,at+208)[0] else 2)
        offsets = floats(ptr(at+176)+16, 3)
        # Action 7 is the colour curve, with RGBA + seconds at each key.
        actions = ptr(at+424)
        tint = ptr(actions+16)
        check(read('I',buf,tint)[0] == 7, (path,key))
        ramp = ptr(tint)
        n = read('I',buf,ramp)[0]
        check(3 <= n <= 4, (path,key,n))
        keys = [floats(ptr(ramp)+20*j,5) for j in range(n)]
        check(all(row[:3] == [1.,1.,1.] for row in keys), key)
        curve = [[round(t*1000), a] for _,_,_,a,t in keys]
        check(curve[0] == [0,0] and curve[-1][1] == 0
              and all(b[0] > a[0] for a,b in zip(curve,curve[1:])), key)
        result[key] = dict(texture=string(at), size=size, offsets=offsets, curve=curve)
    return result


def command_data(assets, selected):
    """Validate all placements. Only ships with an action can activate it."""
    ships, styles, screen, bursts = {}, {}, {}, {}
    for ship in selected.values():
        if ship.get('group') != 'superShip':
            continue
        code = ship['index']
        burst = ship.get('A_Artillery', {}).get('SwitchableModeArtilleryModule')
        if burst:
            multiplier = burst['shotIntensity']
            check(0.0 < multiplier <= 10.0 and burst['shotsCount'] in (2,3), code)
            bursts[code] = multiplier
        effects = ship['A_Hull']['effects']
        settings = ship.get('A_Specials', {}).get('RageMode')
        entries = effects.get('rageMode', [])
        check(entries or not settings, code)
        if not entries:
            continue
        anchors = [n for path in paths_for(ship)[1:5] for n,parent,_ in assets.visual(path)['nodes']
                   if n.lower().startswith('ep_rage_beam_')]
        check(sorted(anchors) == sorted(node for node, _ in entries)
              and len(anchors) == len(set(anchors)), code)
        node, full = effects['rageModeFullScreen'][0]
        check(node == 'Scene Root' and full == 'particles/vehicles/rageMode_screenEffect.xml', code)
        if not screen:
            for k, value in particles(assets, full).items():
                check(value['texture'] == 'particles/textures/glow_w.tga', k)
                check(len(value['curve']) == 3 and 0 < value['curve'][1][0] < value['curve'][2][0], k)
                screen[k] = dict(offset=value['offsets'][:2],curve=value['curve'],
                                 size=value['size'][0])
        if not settings:
            continue
        mounts = []
        for original, path in entries:
            m = re.fullmatch(r'particles/vehicles/beamLight(_small|_vsmall)?\.xml', path)
            check(m is not None, path)
            style = (m[1] or '_normal')[1:]
            if style not in styles:
                emitters = particles(assets,path)
                start, glow, light = [emitters[k] for k in ('start_light','glow','light')]
                check(light['texture'] == start['texture'] == 'particles/textures/LightBeam.tga'
                      and glow['texture'] == 'particles/textures/glow_w.tga', path)
                check(start['size'] == light['size'] and light['curve'][-1][0] == 5000, path)
                styles[style] = dict(sizes=light['size'],glow=glow['size'][0],
                                     start=start['curve'],beam=light['curve'],flare=glow['curve'])
            mounts.append(['HP_'+original[3:],style])
        ships[code] = dict(mode=settings['rageModeName'],mounts=mounts)
    check(len(ships) == 6 and sum(len(row['mounts']) for row in ships.values()) == 34,
          'Review XI command coverage')
    check(set(screen) == {'light_left','light_right','light_up','light_down'}, 'Screen VFX')
    check(len(bursts) == 7, 'Review XI burst effects')
    return dict(ships=ships, styles=styles, screen=screen, bursts=bursts)


def command_art():
    """Two transparent sprites, local to the ship graph, without stock overrides."""
    pkg = Packages(includes=('particles',),extensions=('',))
    output = {}
    for name, key in zip(MODEL_NAMES, ('LightBeam','glow_w')):
        # The legacy alpha shader samples straight alpha and wraps UVs.
        # Avoid a hard seam at the ends of the beam.
        data = np.array(texture(pkg,key))
        alpha = data[:,:,3].astype('f4')
        if name == 'beam':
            alpha[:55] *= np.linspace(0,1,55)[:,None]
            alpha[-4:] *= np.linspace(1,0,4)[:,None]
        data[:,:,:3] = 255
        data[:,:,3] = np.rint(alpha*(.42 if name == 'beam' else .96)).astype('u1')
        stream = io.BytesIO()
        Image.fromarray(data).save(stream,'DDS',pixel_format='DXT5')
        base = DIRECTORY + name
        output[base+'.dds'] = stream.getvalue()
        material = ET.Element('root')
        add(material, 'fx', 'shaders/std_effects/lightonly_alpha_flat.fx')
        add(add(material, 'property','diffuseMap'), 'Texture',base+'.dds')
        add(add(material, 'property','doubleSided'), 'Bool','true')
        # Reject transparent texels before they write depth. Without this a
        # foreground beam can cut a rectangular notch into the next one.
        add(add(material, 'property','alphaTestEnable'), 'Bool','true')
        add(add(material, 'property','alphaReference'), 'Int','2')
        add(add(material, 'property','srcBlend'), 'Int','5')
        add(add(material, 'property','destBlend'), 'Int','2')
        output[base+'.mfm'] = xml(material)
        # +Z is the port direction. A single plane rolls about it to face
        # the camera, so there is no seam where crossed planes would meet.
        verts = []
        for a, b, u, v in ((-1,0,0,1),(1,0,1,1),(1,1,1,0),(-1,1,0,0)):
            if name == 'beam':
                xyz = (.5*a,0.,2.*b)
                normal = (0.,-1.,0.)
            else:
                xyz = (a,2.*b-1.,0.)
                normal = (0.,0.,1.)
            verts.append(struct.pack('<8f', *xyz, *normal,u,v))
        vb = struct.pack('<64sI', b'xyznuv',4) + b''.join(verts)
        ib = index_buffer(np.array([0,1,2,2,3,0]),4)
        output[base+'.primitives'] = primitive_file({name+'.vertices':vb,name+'.indices':ib})
        visual = make_visual([('Scene Root',None,IDENTITY),(name,'Scene Root',IDENTITY)],
                             (-1,-1,-.01,1,1,2))
        rs = ET.SubElement(visual,'renderSet')
        add(rs,'treatAsWorldSpaceObject','false')
        add(rs,'node',name)
        geo = ET.SubElement(rs,'geometry')
        add(geo,'vertices',name+'.vertices')
        add(geo,'primitive',name+'.indices')
        mat = ET.SubElement(add(geo,'primitiveGroup',0),'material')
        add(mat,'identifier',name)
        add(mat,'mfm',base+'.mfm')
        output[base+'.visual'] = xml(visual)
        output[base+'.model'] = model_xml(base,1000)
    check(output.keys() == COMMAND_FILES, 'XI command art')
    return output
