"""Temporary native input latch for the isolated 1219756 UI profile only.

Run install before starting the QA client; remove after it exits. Native
mouse targeting, orders, overlays and gameplay remain in the shipped code.
"""
from __future__ import print_function
import base64
import cStringIO
import hashlib
import json
import marshal
import os
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import native_script_codec as reader
from native_script_codec import wrap

MODULES = ('scripts/m8ad84a60/m2dca3c38/AircraftCarrierInput.pyc',
           'scripts/m8ad84a60/m2dca3c38/TacticalMapInput.pyc',
           'scripts/BWPersonality.pyc',
           'scripts/m40262a03/ma65301b5.pyc',
           'scripts/m8ad84a60/m2dca3c38/NavPointDraggingInput.pyc')
BUILD = os.path.join(ROOT,'server','client','bin','1219756')
MODS = os.path.join(BUILD,'res_mods','0.7.12.0')
QA_ARCHIVE = os.path.join(MODS,'scripts.zip')
MANIFEST = os.path.join(ROOT,'server','state','qa-rts-input-installed.json')

HOOK = '''
import os as _qa_os
if _qa_os.environ.get('WWS0712_UI_TEST') == '1':
    import __builtin__ as _qa_builtins
    if not hasattr(_qa_builtins,'_wws0712_rts_latch'):
        _qa_builtins._wws0712_rts_latch = [False,False]
    _qa_state = _qa_builtins._wws0712_rts_latch
    _qa_original_input = INPUT_CLASS.handleKeyEvent
    def _qa_rts_key(self,event):
        if event.key in (Keys.KEY_F8,Keys.KEY_F9):
            if event.isKeyDown() and not event.isRepeatedEvent():
                target = self._main.avatar.currentTargetController
                if event.key == Keys.KEY_F8:
                    _qa_state[0] = not _qa_state[0]
                    cls = target.__class__
                    if not hasattr(cls,'_wws0712_original_alt'):
                        cls._wws0712_original_alt = cls.setAltMode
                        def _qa_alt(controller,mode):
                            return controller._wws0712_original_alt(bool(mode or _qa_state[0]))
                        cls.setAltMode = _qa_alt
                    target.setAltMode(_qa_state[0])
                    print('[QA RTS] manual latch',_qa_state[0])
                else:
                    _qa_state[1] = not _qa_state[1]
                    self._main.battleAlive.navpointsChainMode = _qa_state[1]
                    target.setShiftMode(_qa_state[1])
                    print('[QA RTS] waypoint latch',_qa_state[1])
            return True
        return _qa_original_input(self,event)
    INPUT_CLASS.handleKeyEvent = _qa_rts_key
    if hasattr(INPUT_CLASS,'_AircraftCarrierInput__isNavpointsChainMode'):
        _qa_original_chain = INPUT_CLASS._AircraftCarrierInput__isNavpointsChainMode
        def _qa_chain(self):
            return bool(_qa_state[1] or _qa_original_chain(self))
        INPUT_CLASS._AircraftCarrierInput__isNavpointsChainMode = _qa_chain
    class _QAMouseEvent(object):
        def __init__(self,event):
            self.event = event
        def __getattr__(self,name):
            return getattr(self.event,name)
        def isShiftDown(self):
            return bool(_qa_state[1] or self.event.isShiftDown())
    def _qa_wrap_mouse(original):
        def wrapped(self,event):
            return original(self,_QAMouseEvent(event) if _qa_state[1] else event)
        return wrapped
    for _qa_name in ('handleMouseControlsClassic','handleMouseControlsAlternative'):
        if hasattr(INPUT_CLASS,_qa_name):
            setattr(INPUT_CLASS,_qa_name,_qa_wrap_mouse(getattr(INPUT_CLASS,_qa_name)))
    print('[QA RTS] input latch installed for INPUT_CLASS; F8 manual, F9 chain')
'''

BWHOOK = '''
import os as _qa_os
if _qa_os.environ.get('WWS0712_UI_TEST') == '1':
    import __builtin__ as _qa_builtins
    import BigWorld as _qa_world
    import Keys as _qa_keys
    if not hasattr(_qa_builtins,'_wws0712_rts_latch'):
        _qa_builtins._wws0712_rts_latch = [False,False]
    _qa_state = _qa_builtins._wws0712_rts_latch
    _qa_original_key = handleKeyEvent
    _qa_drag_hold = False
    _qa_drag_release = None
    def _qa_key_entry(event):
        global _qa_drag_hold,_qa_drag_release
        if event.key == _qa_keys.KEY_F10:
            if event.isKeyDown() and not event.isRepeatedEvent():
                _qa_drag_hold = not _qa_drag_hold
                if not _qa_drag_hold and _qa_drag_release is not None:
                    released = _qa_drag_release
                    _qa_drag_release = None
                    _qa_original_key(released)
                print('[QA RTS] hold native drag release',_qa_drag_hold)
            return True
        if event.key in (_qa_keys.KEY_F8,_qa_keys.KEY_F9):
            player = _qa_world.player()
            target = getattr(player,'currentTargetController',None)
            if target is not None:
                if event.isKeyDown() and not event.isRepeatedEvent():
                    if event.key == _qa_keys.KEY_F8:
                        _qa_state[0] = not _qa_state[0]
                        cls = target.__class__
                        if not hasattr(cls,'_wws0712_original_alt'):
                            cls._wws0712_original_alt = cls.setAltMode
                            def _qa_alt(controller,mode):
                                return controller._wws0712_original_alt(bool(mode or _qa_state[0]))
                            cls.setAltMode = _qa_alt
                        target.setAltMode(_qa_state[0])
                        for _qa_apply in getattr(_qa_builtins,'_wws0712_nav_apply',[]):
                            _qa_apply()
                        print('[QA RTS] native manual state',_qa_state[0])
                    else:
                        _qa_state[1] = not _qa_state[1]
                        target.setShiftMode(_qa_state[1])
                        print('[QA RTS] native waypoint state',_qa_state[1])
                return True
        # Give the native drag controller a rendered frame at the final
        # cursor position before releasing a very short injected drag.
        if event.isMouseButton() and event.isKeyUp():
            if _qa_drag_hold:
                _qa_drag_release = event
                return True
            _qa_world.callback(.25,lambda:_qa_original_key(event))
            return True
        return _qa_original_key(event)
    handleKeyEvent = _qa_key_entry
    print('[QA RTS] native keyboard entry installed')
'''

NAVHOOK = '''
import os as _qa_os
if _qa_os.environ.get('WWS0712_UI_TEST') == '1':
    import __builtin__ as _qa_builtins
    import weakref as _qa_weakref
    if not hasattr(_qa_builtins,'_wws0712_rts_latch'):
        _qa_builtins._wws0712_rts_latch = [False,False]
    if not hasattr(_qa_builtins,'_wws0712_nav_apply'):
        _qa_builtins._wws0712_nav_apply = []
    _qa_state = _qa_builtins._wws0712_rts_latch
    _qa_nav_original_init = NavpointSystem.__init__
    _qa_nav_original_alt = NavpointSystem._NavpointSystem__onAltChanged
    class _QAAltEvent(object):
        def isKeyDown(self):
            return _qa_state[0]
    def _qa_nav_alt(self,event):
        return _qa_nav_original_alt(self,_QAAltEvent() if _qa_state[0] else event)
    def _qa_nav_init(self,*args,**kwargs):
        _qa_nav_original_init(self,*args,**kwargs)
        reference = _qa_weakref.ref(self)
        def apply():
            instance = reference()
            if instance is not None:
                _qa_nav_original_alt(instance,_QAAltEvent())
        _qa_builtins._wws0712_nav_apply.append(apply)
        apply()
    NavpointSystem.__init__ = _qa_nav_init
    NavpointSystem._NavpointSystem__onAltChanged = _qa_nav_alt
    print('[QA RTS] native navpoint Alt state connected')
'''

DRAGHOOK = '''
import os as _qa_os
if _qa_os.environ.get('WWS0712_UI_TEST') == '1':
    _qa_original_enter = NavPointDraggingInput.onEnterQueue
    def _qa_drag_enter(self,*args,**kwargs):
        result = _qa_original_enter(self,*args,**kwargs)
        # The injected move may precede the frame that enters this context.
        # Begin the same native drag action after entry; release still comes
        # from the real mouse-up event and builds the original goal payload.
        self._NavPointDraggingInput__startDrag()
        return result
    NavPointDraggingInput.onEnterQueue = _qa_drag_enter
    print('[QA RTS] native short-drag frame adapter installed')
'''


def install():
    from native_rts_controls import PATCHES
    if os.path.exists(MANIFEST):
        raise ValueError('QA latch is already installed')
    if os.path.exists(QA_ARCHIVE):
        raise ValueError('Refuse to replace an existing script archive override')
    output = []
    replacements = {}
    with zipfile.ZipFile(os.path.join(BUILD,'res','scripts.zip')) as archive:
        for name in MODULES:
            target = os.path.join(MODS,*name.split('/'))
            if os.path.exists(target):
                raise ValueError('Refuse to replace an existing override: '+target)
            original = archive.read(name)
            native = reader.decode(original)
            cls = os.path.basename(name)[:-4]
            source = 'import marshal,base64\nexec marshal.loads(base64.b64decode(%r)) in globals()\n'%base64.b64encode(marshal.dumps(native))
            source += PATCHES.get(name,'')
            source += (BWHOOK if cls=='BWPersonality' else NAVHOOK if cls=='ma65301b5'
                       else DRAGHOOK if cls=='NavPointDraggingInput'
                       else HOOK.replace('INPUT_CLASS',cls))
            packed = wrap(original,compile(source,'QA0712InputLatch_'+cls,'exec'))
            output.append((target,packed))
            replacements[name] = packed
        # This client imports from the resource scripts.zip rather than
        # preferring loose .pyc files. Preserve every other native entry.
        memory = cStringIO.StringIO()
        with zipfile.ZipFile(memory,'w') as patched:
            patched.comment = archive.comment
            for info in archive.infolist():
                patched.writestr(info,replacements.get(info.filename) or archive.read(info.filename))
        output.append((QA_ARCHIVE,memory.getvalue()))
    records = []
    for target,packed in output:
        folder = os.path.dirname(target)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with open(target,'wb') as stream:
            stream.write(packed)
        records.append(dict(path=target,sha256=hashlib.sha256(packed).hexdigest()))
    with open(MANIFEST,'wb') as stream:
        json.dump(records,stream,indent=2)
    print('QA input latch installed:',len(records),'native modules; daily profile disabled')


def remove():
    with open(MANIFEST,'rb') as stream:
        records = json.load(stream)
    for row in records:
        target = os.path.abspath(row['path'])
        allowed = [os.path.abspath(os.path.join(MODS,*n.split('/'))) for n in MODULES]+[os.path.abspath(QA_ARCHIVE)]
        if target not in allowed:
            raise ValueError('Unexpected latch path')
        if hashlib.sha256(open(target,'rb').read()).hexdigest()!=row['sha256']:
            raise ValueError('Modified latch file; preserve for review')
    for row in records:
        os.remove(row['path'])
    os.remove(MANIFEST)
    print('QA input latch removed; native archive unchanged')


if __name__=='__main__':
    {'install':install,'remove':remove}[sys.argv[1]]()
