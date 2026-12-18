"""Adapt the supplied XI art for the 1219756 ModsAPI battle layer."""
from pathlib import Path
import hashlib
import io
import json
import re
import shutil
import struct
import subprocess
import zlib
from ship_asset_builder import Assets, Packages, ROOT, CACHE, SOURCE, MODERN, BUILD, check, write
from supership_gui import mo_read
from supership_effects import command_data, texture


WORK = CACHE / 'hud/mod-compile'
DEST = CACHE / 'package'
SRC = ROOT / 'tools/supership_hud'
FLEX = SOURCE / 'research/rts-native-hud-shell/tools'
RAGE = ('main_gun_accuracy', 'main_gun_dist_accuracy', 'atba_firepower',
        'survivability', 'he_penetration_boost', 'consumables_reload_boost')
IMAGES = {
    'ArcTrack': 'battle_hud/crosshair/rage_mode/rageMode_track',
    'ArcLight': 'battle_hud/crosshair/rage_mode/rageMode_bar_white',
    'Burst': 'battle_hud/crosshair/fire_mode/burst',
    'BurstBig': 'battle_hud/crosshair/fire_mode/burst_big',
    'BurstIcon': 'consumables/altMode_burst',
    'BurstSecondary': 'consumables/altMode_burst_sec',
    'AmmoHEAlternate': 'ammo/he_sec',
    'AmmoAPAlternate': 'ammo/ap_sec',
    'BurstTag': 'ammo/unique_features/indicators/burst_fire',
    'AmmoHE': 'ammo/he',
    'AmmoAP': 'ammo/ap',
    'AmmoHEDisabled': 'ammo/he_disabled',
    'AmmoAPDisabled': 'ammo/ap_disabled',
    'LockIcon': 'aircraft/icon_lock',
    'Torpedo1': 'ammo/torpedo_supership',
    'Torpedo2': 'ammo/torpedo_alternative_supership',
    'KeyWhite': 'service_kit/hotkeys/background_white',
    'KeyGreen': 'service_kit/hotkeys/background_green',
}
for mode in RAGE:
    IMAGES[mode] = 'rageMode/' + mode
for name in ('track', 'white', 'yellow', 'green'):
    IMAGES['charge_' + name] = 'rageMode/background_' + name
for name in ('bg', 'stroke_white', 'stroke_green', 'stroke_orange', 'tint_green',
             'tint_orange', 'bar_green', 'bar_orange'):
    IMAGES['slot_' + name] = 'battle_hud/weapons_panel/slot/weapon_panel_slot_' + name

def tooltip(row, zh):
    """Feed the stock positive, negative and neutral lists in display order."""
    burst, rage = row.get('burst'), row.get('instructions')
    if not (burst or rage):
        return {}

    def param(key):
        return zh['IDS_PARAMS_MODIFIER_' + key.upper()]

    pos, neg, neutral = [], [], []
    if burst:
        suffix = 'BURST_SEC' if burst.get('secondaryAmmoList') else 'BURST'
        tip = dict(title=zh['IDS_DOCK_FIRE_MODE_TITLE_'+suffix],
                   category=zh['IDS_DOCK_FIRE_MODE_SUBHEADER'],
                   desc=zh['IDS_DOCK_FIRE_MODE_DESCRIPTION_'+suffix])
        for key, attr, unit in [('ShotsCount','shotsCount',''),('ReloadTimeShot','burstReloadTime',' 秒'),
                                ('ReloadTimeFull','fullReloadTime',' 秒')]:
            neutral.append([param(key+'_BurstFire'),'%g'%burst[attr]+unit,0])
    else:
        tip = dict(title=zh['IDS_DOCK_RAGE_MODE_TITLE_'+rage['rageModeName'].upper()],
                   category=zh['IDS_RAGE_MODE_SUBTITLE'], effects=zh['IDS_RAGE_MODE_PARAMS_HEADER'],
                   activation=zh['IDS_RAGE_MODE_ACTIVATION_HEADER'], gainText=zh['IDS_RAGE_MODE_ACTIVATION_DESCRIPTION'],
                   deactivation=zh['IDS_RAGE_MODE_DEACTIVATION_HEADER'], lossText=zh['IDS_RAGE_MODE_DEACTIVATION_DESCRIPTION'])
        gains = []
        for k, trigger in sorted(rage.items()):
            if not k.startswith('GameLogicTrigger'):
                continue
            a = next(v for k,v in trigger.items() if k.startswith('Action'))
            source = next(v for k,v in trigger.items() if k.startswith('Activator'))
            gain = a['progressName']
            if gain=='default':
                label = zh['IDS_RAGE_MODE_TRIGGER_POTENTIALDAMAGEACTIVATOR'] % {
                    'triggerValue': format(int(source['potentialDamageShift']),',').replace(',', ' ')}
            else:
                label = zh['IDS_RAGE_MODE_TRIGGER_'+gain.upper()]
            gains.append([label, '%g %%'%a['progress'], 0])
        check(gains and rage['decrementPeriod']==1., 'Review XI trigger units')
        tip.update(gains=gains, decay=[
            [param('decrementDelay_RageMode'), '%g 秒'%rage['decrementDelay'], 0],
            [param('decrementCount_RageMode'), '%g %%'%rage['decrementCount'], 0]])
        neutral.append([param('workTime_RageMode'), '%g 秒'%rage['boostDuration'], 0])

    for key, ratio in (burst or rage)['modifiers'].items():
        if isinstance(ratio,dict):
            check(len(set(ratio.values()))==1, 'Class-dependent XI attributes need separate values')
            ratio=ratio['Battleship']
        if key=='GMMaxDistAbsoluteCap':
            neg.append([param(key),'%g 公里'%(ratio*.001),-1])
        else:
            # Shorter reload, lower vulnerability and narrower spread are bonuses.
            reverse = key in ('GMIdealRadius','GSShotDelay','vulnerabilityBurn',
                              'vulnerabilityFlood','allConsumableReloadTime')
            good = ratio < 1. if reverse else ratio > 1.
            (pos if good else neg).append([param(key),'%+g %%'%round(100*(ratio-1), 2),1 if good else -1])
    tip['items'] = pos + neg + neutral
    return tip


def profiles(data, names, zh):
    ships, titles = {}, {}
    for sid,row in sorted(data['superShips'].items()):
        p = data['port'][sid]
        code = p['index']
        modules = next(iter(data['battle']['ships'].get(sid,{}).values()),{})
        choices = [v['ammoTypes'] for v in modules.values() if v.get('ammoTypes')]
        torps = max((len(v) for v in choices if v[0]=='torpedo'),default=0)
        guns = max((len(v) for v in choices if v[0]!='torpedo'),default=0)
        keys = ('F' if row.get('burst') or row.get('instructions') else '') + ('G' if torps>1 else '')
        if row.get('instructions'):
            check(row['instructions']['decrementPeriod']==1., 'Review HUD decay period for '+code)
        if not keys:
            continue
        check(guns in (1,2) and re.fullmatch('[A-Z0-9]{7}',code),code)
        title = names['IDS_'+code]
        for label in (title, names.get('IDS_'+code+'_FULL',''), row.get('alias'), row['title']):
            if label:
                key = ''.join(label.split())
                check(titles.setdefault(key,code)==code,'Ambiguous XI label '+key)
        ships[code] = dict(art=guns,tubes=bool(torps),consumables=sum(map(bool,p['abilities'])),
                           keys=keys,alternate='G' in keys,hasFire='F' in keys,
                           rage=bool(row.get('instructions')),tip=tooltip(row,zh),
                           modified=bool((row.get('burst') or {}).get('secondaryAmmoList')))
        if torps>1:
            ships[code]['switchNames']=[zh['IDS_DOCK_AMMO_TITLE_TORPEDO_SUPERSHIP'],
                                        zh['IDS_DOCK_AMMO_TITLE_TORPEDO_ALTERNATIVE_SUPERSHIP']]
    check(len(ships)==14 and sum('F' in s['keys'] for s in ships.values())==13 and
          sum('G' in s['keys'] for s in ships.values())==2,'XI panel coverage changed')
    return ships,titles


def layout_data(modern, commands):
    pc = 'gui/unbound2/pc/'
    wp = 'battle/weapons_panel/'
    for fname,values in [(wp+'slots/slot_item',('SLOT_SIZE 60','SLOT_FX_SIZE 68')),
                         (wp+'slots/slot_rage_mode_renderer',('MASK_WIDTH 56','MASK_HEIGHT 54')),
                         (wp+'ship_weapons_panel',('PANEL_ITEM_MARGIN 5','PANEL_GROUP_MARGIN 15')),
                         (wp+'tooltips/rage_mode_slot_tooltip',('width = 340','TriggerItem','_attributesNeutral="decayAttributesNeutral"')),
                         (wp+'tooltips/fire_mode_tooltip',('width = 340','_imageWidth=60','_imageHeight=60')),
                         ('tooltip/tooltip_system',('duration:0.15, delay:0.25','hint_panel_high_contrast','TextDefaultBold19NM')),
                         ('shared/constants',('SXS 12px','M 16px','S 8px')),
                         ('battle/main_hud',('element ShipWeaponsPanel','marginBottom = "20"')),
                         ('crosshair/crosshair_burst_fire_gage',('top = 34px','duration = 0.15')),
                         ('battle/markers/markers_elements',('HEALTH_BAR_TWEEN_DURATION 0.35',)),
                         ('crosshair/crosshair_rage_mode_gage',('88px','43px','180','radius "43"','innerRadius "16"'))]:
        markup = modern.get(pc+fname+'.unbound').decode('utf-8')
        check(all(s in markup for s in values),'Check modern layout '+fname)
    data=json.loads((DEST/'data/ship-extensions.json').read_bytes())
    names=mo_read(DEST/'texts/zh_cn/LC_MESSAGES/global.mo')
    zh=mo_read(MODERN/'bin'/BUILD/'res/texts/zh_sg/LC_MESSAGES/global.mo')
    ships,titles=profiles(data,names,zh)
    check(set(commands['ships'])=={k for k,ship in ships.items() if ship['rage']},
          'Mismatched HUD and command placements')
    check(set(commands['bursts'])=={k for k,ship in ships.items() if ship['hasFire'] and not ship['rage']},
          'Mismatched HUD and burst profiles')
    src='package { public final class XIProfiles {\n'
    for k,v in [('ships',ships),('titles',titles),('edges',commands['screen'])]:
        src+='public static const %s:Object = %s;\n'%(k,json.dumps(v,sort_keys=True))
    write(WORK/'XIProfiles.as', (src+'}}\n').encode('ascii'))


def build():
    """Keep stock HUD movies. Reserve space using a layout-only XML element."""
    modern = Packages(includes=('gui',))
    commands = command_data(Assets(Packages()),json.loads((CACHE/'selected.json').read_bytes()))
    layout_data(modern,commands)
    write(DEST/'xi-command.json',json.dumps(commands,sort_keys=True,indent=2).encode('ascii'))
    source = ['package { public final class XIArtwork {']
    particle = texture(Packages(includes=('particles',),extensions=('',)),'glow_w')
    png = io.BytesIO()
    particle.save(png,format='PNG')
    write(WORK/'png/EdgeGlow.png',png.getvalue())
    source.append('    [Embed(source="png/EdgeGlow.png")] public static const EdgeGlow:Class;')
    for name, path in sorted(IMAGES.items()):
        png = modern.get('gui/' + path + '.png')
        check(png.startswith(b'\x89PNG') and max(struct.unpack_from('>II', png, 16)) <= 88, path)
        write(WORK/'png'/(name+'.png'), png)
        source.append('    [Embed(source="png/%s.png")] public static const %s:Class;' % (name, name))
    write(WORK/'XIArtwork.as', ('\n'.join(source)+'\n}}\n').encode())
    write(WORK/'mx/core/BitmapAsset.as', b'package mx.core { import flash.display.Bitmap; public class BitmapAsset extends Bitmap {} }\n')
    # The client owns ModBase. The stub describes its public fields to Flex only.
    write(WORK/'lesta/api/ModBase.as', b"""package lesta.api {
        import flash.display.Sprite;
        public class ModBase extends Sprite {
            public function ModBase(){super();}
            public var gameAPI:Object;
            public function init():void {}
            public function fini():void {}
        }
    }""")
    for name in ('Main', 'XISlot', 'XIGauge', 'XIVisual', 'XIShipRow', 'XILayout', 'XITip', 'XICommandFlash'):
        shutil.copyfile(SRC/(name+'.as'), WORK/(name+'.as'))
    java = next((FLEX/'jre').glob('*/bin/java.exe'))
    sdk = FLEX/'flex-sdk'
    args = [java, '-Djava.awt.headless=true', '-jar', sdk/'lib/mxmlc.jar',
            '+flexlib='+str(sdk/'frameworks'), '-load-config=', '-target-player=11.1',
            '-swf-version=13', '-static-link-runtime-shared-libraries=true', '-debug=false',
            '-optimize=true', '-external-library-path', FLEX/'playerglobal32_0.swc',
            '-source-path', WORK, '-externs=lesta.api.ModBase', '-output=Main.swf', 'Main.as']
    subprocess.run(args, cwd=WORK, check=True)
    subprocess.run(args[:-3]+['-output=XIShipRow.swf','XIShipRow.as'], cwd=WORK, check=True)
    row=(WORK/'XIShipRow.swf').read_bytes()
    row_abc = zlib.decompress(row[8:]) if row.startswith(b'CWS') else row[8:]
    check(b'XIShipRow' in row_abc and b'GameDelegate' not in row_abc
          and b'ExternalInterface' not in row_abc, 'Expected a layout-only row')
    legacy=Packages(ROOT/'server/client','1219756',('gui',))
    source=legacy.get('gui/battle_elements.xml')
    check(source.count(b'</elementList>')==1 and b'xiShipRow' not in source,'Unknown battle layout')
    extra=(b'<element name="xiShipRow" class="XIShipRow" url="xi_ship_row.swf" autoPerfTest="false">'
           b'<properties hitTest="false"/></element>\r\n\t')
    layout=source.replace(b'</elementList>',extra+b'</elementList>')
    swf = (WORK/'Main.swf').read_bytes()
    check(swf[:3] in (b'CWS', b'FWS') and len(swf)>8000 and swf[3]==13, 'Invalid XI HUD movie')
    abc = zlib.decompress(swf[8:]) if swf.startswith(b'CWS') else swf[8:]
    check(all(name in abc for name in (b'ModBase', b'offlineXI.state', b'XISlot', b'XIGauge', b'XICommandFlash', b'EdgeGlow'))
          and b'GameDelegate' not in abc and b'ExternalInterface' not in abc, 'Expected a ModsAPI view')
    files = {
        'PnFModsLoader.py': b'# Enable the native 0.7.12 ModsAPI loader in the offline copy.\n',
        'PnFMods/OfflineXI/Main.py': (SRC/'Main.py').read_bytes(),
        'PnFMods/OfflineXI/Main.swf': swf,
        'gui/flash/xi_ship_row.swf': row,
        'gui/battle_elements.xml': layout,
    }
    for name, data in files.items():
        write(DEST/name, data)
    checksums = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    write(DEST/'xi-hud.json', json.dumps(checksums,sort_keys=True,indent=2).encode('ascii'))
    print('XI ModsAPI HUD',len(IMAGES)+1,'local images',len(swf),'bytes')


if __name__ == '__main__':
    build()
