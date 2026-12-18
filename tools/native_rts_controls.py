"""Install local controls and battle display integrations for 1219756.

Includes the local waypoint and squadron audio fixes. Order validation and
the pilot voice bank, language selection and queue remain native.
"""
from __future__ import print_function
import cStringIO
import hashlib
import json
import marshal
import base64
import os
import sys
import zipfile
import native_script_codec as reader
from native_script_codec import wrap
from native_arms_race_ui import PATCHES as ARMS_RACE_PATCHES
from native_ship_import import PATCH as SUPPLEMENTAL_SHIP_PARAMS
from native_supership_controls import PATCHES as SUPERSHIP_PATCHES
from native_xi_effects import VEHICLE as XI_SHOT_VISUAL
from native_slot_controls import AVATAR as BAR_STATE, OPENING_VIEW
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT,'server','client','bin','1219756')

NAV = '''
import weakref as _rts_weakref
_rts_hovered = None
_rts_original_over = NavpointSystem._NavpointSystem__onNavpointMouseOver
_rts_original_out = NavpointSystem._NavpointSystem__onNavpointMouseOut
def _rts_over(self,*args):
    global _rts_hovered
    result = _rts_original_over(self,*args)
    _rts_hovered = (_rts_weakref.ref(self),args[-1])
    return result
def _rts_out(self,*args):
    global _rts_hovered
    if _rts_hovered and _rts_hovered[0]() is self and _rts_hovered[1]==args[-1]:
        _rts_hovered = None
    return _rts_original_out(self,*args)
def _wws_remove_hovered_navpoint():
    global _rts_hovered
    if not _rts_hovered:
        return False
    system,key = _rts_hovered[0](),_rts_hovered[1]
    if system is None:
        return False
    try:
        entity = system._hub.getEntity(key)
        if entity is None:
            return False
        component = system._getComponent(entity)
        owner = component.owner.ref
        if not owner.has(ComponentClass.ownSquadron):
            return False
        squadron = owner[ComponentClass.ownSquadron]
        if squadron.id not in system._NavpointSystem__avatar.airplanesCommander.selectedPlanes:
            return False
        system._NavpointSystem__onNavpointRemove(None,key)
    except (KeyError,AttributeError):
        return False
    _rts_hovered = None
    print('[RTS controls] requested hovered order removal',squadron.id,component.orderId)
    return True
NavpointSystem._NavpointSystem__onNavpointMouseOver = _rts_over
NavpointSystem._NavpointSystem__onNavpointMouseOut = _rts_out
'''

ENTRY = '''
import sys as _rts_sys
import Keys as _rts_keys
_rts_original_key = handleKeyEvent
_rts_consumed_right = False
def _rts_key(event):
    global _rts_consumed_right
    if event.key==_rts_keys.KEY_RIGHTMOUSE:
        if event.isKeyDown() and not event.isRepeatedEvent():
            module = _rts_sys.modules.get('m40262a03.ma65301b5')
            remove = getattr(module,'_wws_remove_hovered_navpoint',None)
            if remove and remove():
                _rts_consumed_right = True
                return True
        elif event.isKeyUp() and _rts_consumed_right:
            _rts_consumed_right = False
            return True
    return _rts_original_key(event)
handleKeyEvent = _rts_key
print('[RTS controls] native right-click waypoint removal installed')

_offline_modes = ResMgr.openSection('offline-login-mode.xml')
BigWorld._local_register_enabled = _offline_modes.readBool('register') if _offline_modes is not None else False
BigWorld._local_login_qa = _offline_modes.readBool('qa') if _offline_modes is not None else False
if BigWorld._local_login_qa:
    print('[Offline login QA] client mode loaded, registering=%s' % BigWorld._local_register_enabled)
'''

PILOT_SELECTION = '''
import time as _rts_time
# OwnSquadronController passes PlaneTypes, while the native selection sound
# expects species names. FeedbackConfig already converts the slot to id2..id9.
_rts_plane_species = {0:'Scout',1:'Dive',2:'Bomber',3:'Fighter'}
_rts_voice_types = {'Fighter':'Fighter','Dive':'Bomber','Bomber':'Torpedo'}
_rts_native_selected = PlanesFeedbackFeature.selected

def _rts_selected(self, PlaneType, PlaneID):
    species = _rts_plane_species.get(PlaneType,PlaneType)
    voice = _rts_voice_types.get(species)
    if not voice or PlaneID not in ('id2','id3','id4','id5','id6','id7','id8','id9'):
        return _rts_native_selected(self,species,PlaneID)
    now = _rts_time.time()
    previous,when = getattr(self,'_rts_last_selection',(None,0.))
    key = (voice,PlaneID)
    if previous==key and 0.<=now-when<.25:
        return
    self._rts_last_selection = key,now
    _rts_native_selected(self,species,PlaneID)
    # Use the same queue and switch names as statusChanged. A short lifetime
    # drops stale selections behind higher-priority announcements.
    ModsFunctions.PlayMessage('PlaneStatusChanged',[
        dict(GameObject=self.planesFeedbackGameObject,Name='Play_Pilots_ID',
             isEvent=True,GameParameters=[],Priority=11.,LifeTime=.6,
             Switches=[('PlaneID',PlaneID),('Plane_Type',voice)])])

PlanesFeedbackFeature.selected = _rts_selected
'''

DIVE_STATUS = '''
_rts_chat = PlayerAvatar.onChatMessage
_rts_passive = PlayerAvatar.receive_squadronUpdatePassiveAura

def _rts_status(self, senderId, channelId, message, extraData):
    if senderId != 0 or channelId != 'offline_dive':
        return _rts_chat(self,senderId,channelId,message,extraData)
    if not hasattr(self,'_rts_dive_locks'):
        self._rts_dive_locks = {}
    fields = extraData.split('|')
    if len(fields)==1:
        self._rts_dive_locks.pop(long(fields[0]),None)
    else:
        squad,order,x,z,angle,defense = fields
        self._rts_dive_locks[long(squad)] = (int(order),float(x),float(z),float(angle),bool(int(defense)))

def _rts_aura(self, ownPlaneID, inAttack):
    # 1219756 updates the plane effects here, but only sets the group's
    # inDefense flag on prepareBombing, after the drawing has locked.
    result = _rts_passive(self,ownPlaneID,inAttack)
    if not hasattr(self,'_rts_dive_defense'):
        self._rts_dive_defense = {}
    self._rts_dive_defense[ownPlaneID] = bool(inAttack)
    return result

PlayerAvatar.onChatMessage = _rts_status
PlayerAvatar.receive_squadronUpdatePassiveAura = _rts_aura
'''

DIVE_DRAW = '''
_rts_bomb_zone = BombDrawInfo.updateAimPoints

def _rts_dive_zone(self):
    player = BigWorld.player()
    squad = self.squadron.id
    if self.isLocked and not self.isMouse:
        # The controller holds its locked drawing briefly after the order
        # ends. Keep the marker on that drawing through its final fade.
        marker = getattr(self,'_rts_dive_marker',None)
        if not marker or marker[0]!=self.order.uniqueID:
            marker = getattr(player,'_rts_dive_locks',{}).get(squad)
        if marker and marker[0]==self.order.uniqueID:
            self._rts_dive_marker = marker
            # Keep the native fade, colour and aircraft-specific axes.
            # Both the decal and the selection test use the final centre.
            self.targetPos = self.aimPoint = Vector3(marker[1],0.,marker[2])
            self.setAttackAngle(marker[3])
            self.inDefense = marker[4]
    elif not self.isLocked:
        self.inDefense = getattr(player,'_rts_dive_defense',{}).get(squad,self.inDefense)
    return _rts_bomb_zone(self)

BombDrawInfo.updateAimPoints = _rts_dive_zone
'''

DIVE_DECAL = '''
def _rts_place_ellipse(self,pos,direction,size,outline_width):
    if not allowDraw:
        return
    # The original 1219756 decal keeps the matrix's identity Z row.
    # With the approach on Z the first and third rows become parallel.
    # Complete the horizontal basis for all angles, including due north.
    x,z = direction[0],direction[2]
    basis = Math.Matrix()
    basis.setElement(0,0,x)
    basis.setElement(0,2,z)
    basis.setElement(2,0,-z)
    basis.setElement(2,2,x)
    for axis in range(3):
        basis.setElement(3,axis,pos[axis])
    Lesta.enableAim()
    Lesta.aimGroupBasis(self.numGroup,basis)
    Lesta.aimVolumeSize(self.numGroup,0,size)
    Lesta.aimVolumeOutlineWidth(self.numGroup,0,outline_width)

AimDrawerAsDecal.replaceDecal = _rts_place_ellipse
'''

PATCHES = {'scripts/m40262a03/ma65301b5.pyc':NAV,'scripts/BWPersonality.pyc':ENTRY,
           'scripts/md4b64024/Features.pyc':PILOT_SELECTION,
           'scripts/mca50224e.pyc':DIVE_DECAL,
           'scripts/me7c090e8/m5f84071a.pyc':DIVE_DRAW}
PATCHES.update(ARMS_RACE_PATCHES)
PATCHES.update(SUPERSHIP_PATCHES)
PATCHES['scripts/Vehicle.pyc'] += XI_SHOT_VISUAL
PATCHES['scripts/Avatar.pyc'] += BAR_STATE + DIVE_STATUS
PATCHES['scripts/m1e87076c/m9a2b27b5/m9b80e341.pyc'] = OPENING_VIEW
PATCHES['scripts/GameParams.pyc'] = SUPPLEMENTAL_SHIP_PARAMS
PATCHES['scripts/md4b64024/SoundSystem.pyc'] = '''
# Vehicle still applies the player's native collaboration and sound preferences.
soundSystem.validCrewNames.update(('Azur_Hindenburg', 'Azur_Littorio', 'Azur_Massachusetts'))
'''
PATCHES['scripts/ma65aa996/m2f6dfe1a.pyc'] = '''
# Choose the native username/password login for the loopback client.
def _offline_is_steam(self):
    return False

PreConnectContext._PreConnectContext__isSteam = _offline_is_steam
'''

PATCHES['scripts/ma65aa996/PreConnectUtils.pyc'] = '''
# The local LoginApp receives the typed password inside the encrypted request.
# It derives its own salted verifier, independent of the realm's MD5 option.
_offline_build_login = BaseLoginRequest._generateLoginInfo

def _offline_build_basic_login(self):
    former, auth = rdc.PASSWORD_USE_HASH, self._authMethod
    rdc.PASSWORD_USE_HASH = False
    try:
        registering = BigWorld.__dict__.get('_local_register_enabled', False)
        if registering:
            self._authMethod = 'offline_register:'
        if BigWorld.__dict__.get('_local_login_qa', False):
            print('[Offline login QA] building local request, registering=%s' % registering)
        return _offline_build_login(self)
    finally:
        rdc.PASSWORD_USE_HASH = former
        self._authMethod = auth

BaseLoginRequest._generateLoginInfo = _offline_build_basic_login
'''
DEST = os.path.join(BUILD,'res_mods','0.7.12.0','scripts.zip')
MANIFEST = os.path.join(ROOT,'server','state','native-rts-controls-installed.json')


def archive_bytes():
    memory = cStringIO.StringIO()
    with zipfile.ZipFile(os.path.join(BUILD,'res','scripts.zip')) as source:
        with zipfile.ZipFile(memory,'w') as output:
            output.comment = source.comment
            for info in source.infolist():
                raw = source.read(info.filename)
                if info.filename in PATCHES:
                    native = reader.decode(raw)
                    script = 'import marshal,base64\nexec marshal.loads(base64.b64decode(%r)) in globals()\n'%base64.b64encode(marshal.dumps(native))
                    raw = wrap(raw,compile(script+PATCHES[info.filename],'NativeRTSControls0712','exec'))
                output.writestr(info,raw)
    return memory.getvalue()


def refresh():
    with open(MANIFEST,'rb') as source:
        record = json.load(source)
    with open(DEST,'rb') as source:
        former = source.read()
    if os.path.normcase(record['path']) != os.path.normcase(DEST) or hashlib.sha256(former).hexdigest()!=record['sha256']:
        raise ValueError('Existing controls archive does not match its manifest')
    current = archive_bytes()
    if current == former:
        return
    with open(DEST+'.new','wb') as output:
        output.write(current)
    with open(MANIFEST+'.new','wb') as output:
        json.dump(dict(path=DEST,sha256=hashlib.sha256(current).hexdigest(),modules=sorted(PATCHES)),output,indent=2)
    os.rename(DEST,DEST+'.previous')
    try:
        os.rename(DEST+'.new',DEST)
        os.rename(MANIFEST,MANIFEST+'.previous')
        try:
            os.rename(MANIFEST+'.new',MANIFEST)
        except OSError:
            os.rename(MANIFEST+'.previous',MANIFEST)
            raise
    except OSError:
        if os.path.isfile(DEST):
            os.remove(DEST)
        os.rename(DEST+'.previous',DEST)
        raise
    os.remove(DEST+'.previous')
    os.remove(MANIFEST+'.previous')
    print('Native controls, Arms Race display and supplemental ship loader installed')


def install():
    if os.path.exists(DEST) or os.path.exists(MANIFEST):
        raise ValueError('Existing resource override must be reviewed before installation')
    data = archive_bytes()
    with open(DEST,'wb') as output:
        output.write(data)
    with open(MANIFEST,'wb') as output:
        json.dump(dict(path=DEST,sha256=hashlib.sha256(data).hexdigest(),modules=sorted(PATCHES)),output,indent=2)
    print('Native waypoint controls and Arms Race display installed; original resource archive unchanged')


def remove():
    with open(MANIFEST,'rb') as source:
        record = json.load(source)
    if record['path'] != DEST or hashlib.sha256(open(DEST,'rb').read()).hexdigest()!=record['sha256']:
        raise ValueError('Control override changed; preserve for review')
    os.remove(DEST)
    os.remove(MANIFEST)
    print('Native controls and battle display override removed')


if __name__ == '__main__':
    {'install':install,'refresh':refresh,'remove':remove}[sys.argv[1]]()
