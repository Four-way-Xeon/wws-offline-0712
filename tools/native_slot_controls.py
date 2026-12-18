"""Mirror what the 1219756 local action bar actually makes available."""

AVATAR = '''
from Components import WeaponType as _BarWeaponType
import BigWorld as _bar_clock
_bar_cache = PlayerAvatar.cacheGunsState
_bar_press = PlayerAvatar.shootGuns
_bar_salvo = PlayerAvatar.shootGunsSalvo
_bar_torpedoes = PlayerAvatar.shootTorpedoes
_bar_prior_target = PlayerAvatar.setPriorTarget
_bar_chat = PlayerAvatar.onChatMessage

def _bar_clear_priority(self, senderId, channelId, message, extraData):
    if senderId != 0 or channelId != 'offline_atba_clear':
        return _bar_chat(self,senderId,channelId,message,extraData)
    # No action on a late reply for a different ship or a manual cancel.
    kind = _BarWeaponType.ATBA
    if (self.targeting.getLockType(kind) == WeaponLocks.LOCK_TARGET and
            str(self.targeting.getTargetId(kind)) == extraData):
        self.targeting.commandLock(kind,WeaponLocks.LOCK_NONE,0)

PlayerAvatar.onChatMessage = _bar_clear_priority

def _bar_choose_priority(self, priorTarget):
    # The stock marker reissues LOCK_TARGET even on a second click.
    # Clear through the native selector so both the icon and cell agree.
    if priorTarget is not None and priorTarget[1] == Raycast.EntityType.SHIP:
        kind = _BarWeaponType.ATBA
        if (self.targeting.getLockType(kind) == WeaponLocks.LOCK_TARGET
                and self.targeting.getTargetId(kind) == priorTarget[0]):
            return self.targeting.commandLock(kind, WeaponLocks.LOCK_NONE, 0)
    return _bar_prior_target(self, priorTarget)

def _bar_snapshot(self, event=0):
    if not self.battleStarted or not self.isAlive or self.selectedWeapon != _BarWeaponType.ARTILLERY:
        return
    rows = self.getGunsState(_BarWeaponType.ARTILLERY) or ()
    mask = 0
    # Match the native ready marks, including disabled, turning, blocked
    # and reloading slots. The 1219756 largest bank has 15 indicators.
    for row in rows:
        if (0 <= row[0] < 16 and row[1] == ClientComponentsStates.STATE_AIMED
                and row[3] and not row[7]):
            mask |= 1 << row[0]
    if event or mask != getattr(self, '_bar_last_mask', None):
        # An offline-only slot-state tag, distinct from the three native
        # 0/1/2 selectors. Both words travel in order with the click event.
        self._cell.switchTorpedoState(event or 0x0712,mask)
        self._bar_last_mask = mask

def _bar_confirm(self):
    # At mouse-down, the camera may have moved within the current frame
    # but the old UI cache can still show its previous green marks.
    if _bar_clock.player() is self and not self.isDestroyed:
        _bar_snapshot(self,0x0713)

def _bar_start(self):
    _bar_snapshot(self,0x0714)
    _bar_clock.callback(.035,lambda:_bar_confirm(self))

def _bar_cache_state(self, weaponType):
    result = _bar_cache(self,weaponType)
    if weaponType == _BarWeaponType.ARTILLERY and getattr(self,'isShootingGuns',False):
        _bar_snapshot(self)
    return result

def _bar_single(self):
    _bar_start(self)
    return _bar_press(self)

def _bar_group(self):
    _bar_start(self)
    return _bar_salvo(self)

def _bar_tube(self, isSalvo=False):
    if self.battleStarted and self.isAlive:
        vehicle = self.getOwnVehicle()
        if vehicle is not None and vehicle.canShootTorps:
            # The initial selection may be restored before the local arena
            # starts consuming inputs, so include it with the first click.
            self._cell.switchTorpedoState(1,vehicle.selectedTorpedoAngle)
    return _bar_torpedoes(self,isSalvo)

PlayerAvatar.cacheGunsState = _bar_cache_state
PlayerAvatar.shootGuns = _bar_single
PlayerAvatar.shootGunsSalvo = _bar_group
PlayerAvatar.shootTorpedoes = _bar_tube
PlayerAvatar.setPriorTarget = _bar_choose_priority
'''

# The controller starts in either a turret group or the common trajectory,
# depending on how the countdown was dismissed. Only the common trajectory
# has the same far stop as rolling the wheel all the way out.
OPENING_VIEW = '''
_offline_camera_update = TrajectorySelector.update

def _offline_opening_view(self, vehParams, dt):
    result = _offline_camera_update(self, vehParams, dt)
    if (not vehParams.isInited or not vehParams.isOwnShip or not vehParams.isAlive
            or vehParams.isCountDown or vehParams.isObserveMode):
        return result
    player = BigWorld.player()
    if (not getattr(player, 'battleStarted', False)
            or getattr(player, '_offline_opening_view_done', False)):
        return result
    camera = self.snakeTail
    tag = camera.currentTag
    if tag not in (TrajectoryTags.Artillery,TrajectoryTags.ArtilleryGroup,
                   TrajectoryTags.Torpedoes,TrajectoryTags.TorpedoesGroup):
        return result
    player._offline_opening_view_done = True
    if camera.isCarrier() or camera.isBinocular():
        return result
    far = camera.keyMileStones.tpsFar
    if tag in TrajectoryTags.wpnGroupTags:
        common = TrajectoryTags.group2common(tag)
        path = self.findTrajectory(common)
        if path:
            camera.transitionManager.setCurrentTrajectory(path,common,far,False)
    else:
        camera.setKeyState(far)
    return result

TrajectorySelector.update = _offline_opening_view
'''
