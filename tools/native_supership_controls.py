"""Ship-only XI controls and bridge to the local 1219756 battle HUD."""

from native_xi_effects import avatar_effects

# The local scene's private status channel never goes to an account chat.
# Keep the latest snapshot even when it arrives before the battle movie.
AVATAR = '''
from Components import WeaponType as _XIWeaponType
_offline_xi_chat = PlayerAvatar.onChatMessage

def _offline_xi_status(self, senderId, channelId, message, extraData):
    if senderId == 0 and channelId == 'offline_xi':
        self._offline_xi_keys = extraData.split('|',1)[0]
        self._offline_xi_panel = extraData
        _xi_commands(self,extraData)
        if extraData and getattr(self,'_offline_xi_job',None) is None:
            self._offline_xi_job = _xi_clock.callback(.05,self._offline_xi_push)
        if message and self.battleStarted and not getattr(self, '_offline_xi_visual', False):
            onBattleChatMessage(0, 'XI', message, 'battle_team', None)
        return
    return _offline_xi_chat(self, senderId, channelId, message, extraData)

def _offline_xi_accepts(self, key):
    if key not in ('F','G') or key not in getattr(self,'_offline_xi_keys',''):
        return False
    if not self.battleStarted or not self.isAlive or not getattr(self,'_offline_xi_top',True):
        return False
    if key=='F':
        if self.selectedWeapon==_XIWeaponType.TORPEDO:
            return False
        if '|burst|' in self._offline_xi_panel:
            return self.selectedWeapon==_XIWeaponType.ARTILLERY
    return True

def _offline_xi_action(self, key):
    if self._offline_xi_accepts(key):
        self.cell.useConsumable(126 if key=='F' else 125)
        return True
    return False

PlayerAvatar.onChatMessage = _offline_xi_status
PlayerAvatar._offline_xi_accepts = _offline_xi_accepts
PlayerAvatar._offline_xi_action = _offline_xi_action
'''

# The 1219756 command dispatcher can consume F before the artillery callback
# even on an XI ship in main view. Keep window/chat and camera precedence,
# and leave the normal F binding intact when the torpedo selector is active.
SHIP = '''
import Keys as _offline_xi_codes
import BigWorld as _offline_xi_clock
_offline_xi_ship_event = ShipInput.handleKeyEvent
_offline_xi_bindings = {_offline_xi_codes.KEY_F:'F',_offline_xi_codes.KEY_G:'G'}

def _offline_xi_keys(self, event):
    key = _offline_xi_bindings.get(event.key)
    if not key or not getattr(self._main.avatar,'_offline_xi_keys',''):
        return _offline_xi_ship_event(self, event)
    player = self._main.avatar
    if not player._offline_xi_accepts(key):
        return _offline_xi_ship_event(self, event)
    self.processCommandMapping(ShipInput.INPUT_SECTION, event)
    if self._windowManager.handleKeyEvent(event) or Camera.get().handleKeyEvent(event):
        return True
    if event.isKeyDown() and not event.isRepeatedEvent():
        # Both key dispatch paths can report the same down in one frame.
        # Debounce per avatar and per key, even if ShipInput is recreated.
        times = getattr(player, '_offline_xi_down', None)
        if times is None:
            times = player._offline_xi_down = {}
        now = _offline_xi_clock.time()
        if now-times.get(key, -1.) >= .15:
            times[key] = now
            player._offline_xi_action(key)
    return True

ShipInput.handleKeyEvent = _offline_xi_keys
'''

# The panel belongs to the current player. The legacy Battle window does not
# receive alive ticks on every client layout. Follow this avatar's lifetime,
# and transmit view changes plus a low frequency refresh to the ModsAPI stage.
AVATAR += '''
import BigWorld as _xi_clock
_offline_xi_leave = PlayerAvatar.onLeaveWorld

def _offline_xi_pointer():
    # CursorController translates the configured free-cursor binding to a flag.
    # Other windows (stats, chat) can also own a visible cursor.
    import sys
    module = sys.modules.get('mccdca58d.mad603723.m94052a8c')
    cursor = getattr(module,'g_cursorDelegator',None)
    if cursor is not None:
        return cursor.active and cursor.getAllFlags()[0][module.CursorFlags.CTRL_DOWN]
    import Keys
    return (_xi_clock.isKeyDown(Keys.KEY_LCONTROL) or
            _xi_clock.isKeyDown(getattr(Keys,'KEY_RCONTROL',Keys.KEY_LCONTROL)))

def _offline_xi_click(*args):
    if not args or args[-1] not in ('F','G'):
        return
    player = _xi_clock.player()
    view = getattr(player,'_offline_xi_last',None)
    if (view and view[2] and view[7] and getattr(player,'_offline_xi_top',True)
            and getattr(player,'_offline_xi_visible',True) and _offline_xi_pointer()):
        camera = Camera.get()
        if camera and camera.getModeIndex()!=Camera.CameraMode.TacticalMap:
            player._offline_xi_action(args[-1])

def _offline_xi_send(values):
    from ModsShell import API_v_1_0
    controller = getattr(API_v_1_0, 'g_flashAPICtrl', None)
    if controller is not None:
        if not getattr(controller,'_offline_xi_bound',False):
            controller.addExternalCallback('offlineXI.press', _offline_xi_click, 'OfflineXI')
            controller._offline_xi_bound = True
        controller.callExternal('OfflineXI', 'offlineXI.state', list(values))
        return True
    return False

def _offline_xi_stop(self):
    _xi_end(self)
    self._xi_burst_glow = 1.
    job = getattr(self, '_offline_xi_job', None)
    self._offline_xi_job = None
    self._offline_xi_panel = None
    self._offline_xi_keys = ''
    self._offline_xi_has_run = False
    self._offline_xi_row = None
    if job is not None:
        try:
            _xi_clock.cancelCallback(job)
        except Exception:
            pass
    if getattr(self,'_offline_xi_last',None):
        self._offline_xi_last = None
        try:
            _offline_xi_send(('',0,False,False,False,0,0,False))
        except Exception:
            pass

def _offline_xi_quit(self,*args,**kwargs):
    if getattr(self,'_offline_xi_panel',None) or getattr(self,'_xi_lights',None):
        _offline_xi_stop(self)
    return _offline_xi_leave(self,*args,**kwargs)

def _offline_xi_slot(self,kind):
    window = getattr(self,'_offline_xi_row',None)
    ui = getattr(window,'_Battle__gunsController',None)
    states = getattr(ui,'_GunsController__gunsInfo',None)
    return states.get(kind) if states else None

def _offline_xi_timer(self):
    info = _offline_xi_slot(self,_XIWeaponType.TORPEDO)
    if info is not None:
        return int(max(0.,info.timeRemain)*10)/10.

def _offline_xi_draw_timer(self):
    # Called immediately after the stock movie has received setWeaponState.
    # Reuse the snapshot. The slower avatar poll owns all other fields.
    view = self._offline_xi_last
    value = _offline_xi_timer(self)
    if value is not None and value!=view[10]:
        update = view[:10]+(value,)
        if _offline_xi_send(update):
            self._offline_xi_last = update

def _offline_xi_ammo(self):
    # Use the same slot and progress as the 1219756 reload counter.
    # Never paint a badge over its numeric readout or the next-reload marker.
    info = _offline_xi_slot(self,_XIWeaponType.ARTILLERY)
    if info is None:
        return 0
    ship = self.getOwnVehicle()
    battery = getattr(getattr(ship,'components',None),'artillery',None)
    current = getattr(battery,'selectedAmmoIndex',-1)
    if current not in (0,1):
        return 0
    mask = 3
    if info.percent < 1 and info.timeRemain > 0:
        mask &= ~(1 << current)
    nextSlot = getattr(self,'reloadIndex',-1)
    if getattr(self,'isPreparatoryReload',False) and nextSlot in (0,1):
        mask &= ~(1 << nextSlot)
    return mask

def _offline_xi_sync(self,payload):
    import GUI as _xi_gui
    import Keys as _xi_keys
    # Avatar already imports the versioned camera module as Camera.
    if getattr(self,'_xi_lights',None) is not None:
        _xi_render(self)
    _xi_camera = Camera
    now = _xi_clock.time()
    sx,sy = tuple(_xi_gui.screenResolution())[:2]
    if sx<=0 or sy<=0:
        return
    camera = _xi_camera.get()
    if camera is None:
        return
    mode = camera.getModeIndex()
    modes = _xi_camera.CameraMode
    # The stock buttons appear during the start countdown. The first XI
    # snapshot comes with those buttons. Never reopen it at the end of a game.
    if self.battleStarted:
        self._offline_xi_has_run = True
    # LoadingBattle may already have an alive avatar. Wait for the real
    # Battle window to be in front before showing any countdown slots.
    countdown = (getattr(self,'_offline_xi_top',False)
                 and not getattr(self, '_offline_xi_has_run', False))
    tactical = mode==modes.TacticalMap
    show = ((self.battleStarted or countdown) and self.isAlive and
            getattr(self,'_offline_xi_visible',True) and getattr(self,'_offline_xi_top',True))
    # ShipCamera switches binocular magnification within the same mode.
    zoom = bool(camera.isBinocular())
    alt = _xi_clock.isKeyDown(_xi_keys.KEY_LALT) or _xi_clock.isKeyDown(getattr(_xi_keys,'KEY_RALT',_xi_keys.KEY_LALT))
    selected = (0 if self.selectedWeapon==_XIWeaponType.ARTILLERY else
                2 if self.selectedWeapon==_XIWeaponType.TORPEDO else 1)
    pointer = show and not tactical and _offline_xi_pointer()
    # The map retains the lower bank but owns the pointer and has no reticle.
    values = (payload,selected,bool(show),bool(alt),zoom,int(sx),int(sy),bool(pointer))
    # The server rounds the countdown up. Follow the stock slot display during
    # a switch and leave the authoritative snapshot and key bindings intact.
    native = None
    if show and 'G' in self._offline_xi_keys and int(payload.split('|')[14])>0:
        native = _offline_xi_timer(self)
    if payload.endswith('|PJSC021') or tactical or native is not None:
        icons = 0
        if show and selected==0 and payload.endswith('|PJSC021') and payload.split('|')[7]=='1':
            icons = _offline_xi_ammo(self)
        values += (icons,tactical)
        if native is not None:
            values += (native,)
    if values!=getattr(self,'_offline_xi_last',None) or now>=self._offline_xi_refresh:
        self._offline_xi_visual = bool(_offline_xi_send(values) and show)
        self._offline_xi_last = values
        self._offline_xi_refresh = now+1.

def _offline_xi_push(self):
    self._offline_xi_job = None
    payload = getattr(self,'_offline_xi_panel',None)
    if not payload:
        return
    try:
        _offline_xi_sync(self,payload)
    except Exception as exc:
        if not getattr(self,'_offline_xi_warned',False):
            self._offline_xi_warned = True
            import sys
            sys.stdout.write('[XI HUD] %s: %s\\n'%(type(exc).__name__,exc))
        # Camera and Flash can finish loading after the first snapshot.
        self._offline_xi_job = _xi_clock.callback(1.,self._offline_xi_push)
        return
    self._offline_xi_job = _xi_clock.callback(.1,self._offline_xi_push)

PlayerAvatar._offline_xi_push = _offline_xi_push
PlayerAvatar._offline_xi_draw_timer = _offline_xi_draw_timer
PlayerAvatar.onLeaveWorld = _offline_xi_quit
'''

AVATAR += avatar_effects()

BATTLE = '''
_offline_xi_shown = Battle._Battle__setInterfaceVisibility
_offline_xi_foreground = Battle.onBecomeTop
_offline_xi_background = Battle.onLostTop
_offline_xi_draw = Battle._Battle__updateAliveDrawer

def _offline_xi_frame(self,dt):
    result = _offline_xi_draw(self,dt)
    avatar = getattr(self.main,'avatar',None)
    if getattr(avatar,'_xi_lights',None) is not None:
        avatar._xi_render()
    view = getattr(avatar,'_offline_xi_last',None)
    if view and len(view)>10 and getattr(avatar,'_offline_xi_row',None) is self:
        try:
            avatar._offline_xi_draw_timer()
        except Exception:
            # The Flash view can be torn down before the last alive frame.
            # Leave subsequent updates to the avatar until the view returns.
            avatar._offline_xi_last = view[:10]
    return result

def _offline_xi_show(self,showGui):
    result = _offline_xi_shown(self,showGui)
    avatar = getattr(self.main,'avatar',None)
    if avatar is not None:
        avatar._offline_xi_visible = bool(showGui)
    return result

def _offline_xi_top(self,result):
    value = _offline_xi_foreground(self,result)
    avatar = getattr(self.main,'avatar',None)
    if avatar is not None:
        avatar._offline_xi_top = True
        avatar._offline_xi_row = self
    return value

def _offline_xi_blur(self):
    # onLostTop keeps the blurred HUD visible in 1219756. The ModsAPI layer
    # sits above that blur, so it has to disappear before a menu is drawn.
    avatar = getattr(self.main,'avatar',None)
    if avatar is not None:
        avatar._offline_xi_top = False
        avatar._offline_xi_row = None
    return _offline_xi_background(self)

Battle._Battle__setInterfaceVisibility = _offline_xi_show
Battle._Battle__updateAliveDrawer = _offline_xi_frame
Battle.onBecomeTop = _offline_xi_top
Battle.onLostTop = _offline_xi_blur
'''

# Keep the native six-slot cache intact. Make the extra slots for each
# configuration independently, including when restoring a compact blob.
MODERNIZATIONS = '''
_offline_mod_init = ModernizationSlots._ModernizationSlots__initSlots
_offline_mod_lists = ModernizationSlots.getAllowedItemsDicts

def _offline_mod_load(self, shipId):
    _offline_mod_init(self, shipId)
    if len(self.slots)!=6 or not getattr(getGP(shipId),'offlineSupership',False):
        return
    for i in (6,7):
        extra = self.SLOT_CLASS()
        for source in self.slots[:6]:
            for key, value in source.getAllowedItemsDict().iteritems():
                extra.addAllowedItem(key,value)
        self.slots.append(extra)

def _offline_mod_choices(self):
    choices = _offline_mod_lists(self)
    if len(choices)!=8:
        return choices
    # Keep the current item available for removal. Leave the original
    # slot tables untouched for restoring a saved ship.
    used = set(self.getItems())
    return [dict((k,v) for k,v in group.iteritems() if k not in used or k==self.getItem(i))
            for i,group in enumerate(choices)]

ModernizationSlots._ModernizationSlots__initSlots = _offline_mod_load
ModernizationSlots.getAllowedItemsDicts = _offline_mod_choices
'''

# The last palette band in the stock viewer stops at 650. The imported
# meshes retain their own values, only the colour lookup needs more range.
ARMOR = '''
if ARMOR_THICKNESS_RANGES[-1] < 880:
    ARMOR_MAT_SETTINGS = [d._replace(thickness=880) if d.thickness==ARMOR_THICKNESS_RANGES[-1] else d
                          for d in ARMOR_MAT_SETTINGS]
    ARMOR_THICKNESS_RANGES = sorted(d.thickness for d in ARMOR_MAT_SETTINGS)
'''

# 1219756 keys the AS collection by modId alone. Generate distinct view
# keys only after the controller has priced the row and checked installed.
# The 1219756 dock has precompiled bindings. Keep every original expression
# and translate only the synthetic view keys that the client actually issued.
MODERNIZATION_VIEW = '''
GameParams._offline_xi_views = {}
def _offline_mod_field(self, name, value):
    if name=='slotsNum' and value==8 and self.slotId in (6,7):
        view = (int(self.modNumericId)&0x0fffffff) | ((self.slotId-5)<<28)
        GameParams._offline_xi_views[view] = (self.slotId,self.modNumericId)
        object.__setattr__(self,'modId',view)
    object.__setattr__(self,name,value)
AS_ModernizationInfo.__setattr__ = _offline_mod_field
'''

MODERNIZATION_REQUESTS = '''
_offline_mod_request = ModernizationController.onEvent
def _offline_mod_event(self, eventName, eventData):
    if eventName in ('request.modernizationClicked','request.actionTypeChanged'):
        slot = int(eventData['slotId'])
        if slot in (6,7):
            pair = getattr(GameParams,'_offline_xi_views',{}).get(int(eventData['modId']))
            if pair and pair[0] == slot:
                eventData = dict(eventData,modId=pair[1])
    return _offline_mod_request(self,eventName,eventData)
ModernizationController.onEvent = _offline_mod_event
'''

MODERNIZATION_PREVIEW = '''
_offline_mod_preview = DockContext._DockContext__getShipParamsForModernization
def _offline_mod_compare(self,shipParams,modId):
    # Leave the original display key on the comparison entity.
    pair = getattr(GameParams,'_offline_xi_views',{}).get(modId)
    return _offline_mod_preview(self,shipParams,pair[1] if pair else modId)
DockContext._DockContext__getShipParamsForModernization = _offline_mod_compare
'''

MODERNIZATION_SEEN = '''
_offline_mod_seen = ClientSettingsProxyClient.setModernizationSeen
def _offline_mod_mark(self,modId):
    import GameParams
    pair = getattr(GameParams,'_offline_xi_views',{}).get(modId)
    return _offline_mod_seen(self,pair[1] if pair else modId)
ClientSettingsProxyClient.setModernizationSeen = _offline_mod_mark
'''

PATCHES = {
    'scripts/ModelArmor.pyc': ARMOR,
    'scripts/mccdca58d/mad603723/mee244289.pyc': MODERNIZATION_VIEW,
    'scripts/mccdca58d/mad603723/mb015c5fd/m3f0b0671.pyc': MODERNIZATION_REQUESTS,
    'scripts/ma65aa996/mca21c2b9.pyc': MODERNIZATION_PREVIEW,
    'scripts/ClientSettingsProxy.pyc': MODERNIZATION_SEEN,
    'scripts/m61dc8260.pyc': MODERNIZATIONS,
    'scripts/Avatar.pyc': AVATAR,
    'scripts/m8ad84a60/m2dca3c38/ShipInput.pyc': SHIP,
    'scripts/mccdca58d/mad603723/m301f260b.pyc': BATTLE,
}

