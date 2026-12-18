"""Build-time input to the local XI overlay. Only the literal data goes into Avatar."""
import json
import os


def avatar_effects():
    stage = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                         'server', 'state', 'superships', 'package', 'xi-command.json')
    with open(stage, 'rb') as source:
        spec = json.load(source)
    # Encoder emits plain literals for the Python 2.7 client, no runtime I/O.
    fmt = dict(ensure_ascii=True, sort_keys=True, separators=(',', ':'))
    return ('\n_xi_mounts = ' + json.dumps(spec['ships'], **fmt) +
            '\n_xi_bursts = ' + json.dumps(spec['bursts'], **fmt) +
            '\n_xi_styles = ' + json.dumps(spec['styles'], **fmt) + WORLD)


WORLD = '''
import math as _xi_math

def _xi_level(curve, tick):
    t0,a0 = curve[0]
    for t,a in curve[1:]:
        if tick<=t:
            return a0+(a-a0)*max(0.,tick-t0)/(t-t0)
        t0,a0 = t,a
    return 0.

def _xi_detach(rows):
    for node,beam,glow,style,port in rows:
        for art in (beam,glow):
            if art is None:
                continue
            try:
                art.visible = False
                node.detach(art)
            except Exception:
                # Scene destruction can already have removed this node.
                pass

def _xi_end(self):
    state = getattr(self,'_xi_lights',None)
    if state is not None:
        self._xi_lights = None
        _xi_detach(state['rows'])

def _xi_fx_warning(self,exc):
    if not getattr(self,'_xi_effect_warned',False):
        self._xi_effect_warned = True
        import sys
        sys.stdout.write('[XI VFX] %s: %s\\n'%(type(exc).__name__,exc))

def _xi_commands(self,payload):
    fields = (payload or '').split('|')
    enabled = len(fields)==17 and 'F' in fields[0] and self.isAlive
    self._xi_burst_glow = (_xi_bursts.get(fields[-1],1.) if enabled and
                           fields[1]=='burst' and fields[7]=='1' else 1.)
    ship = _xi_mounts.get(fields[-1]) if enabled else None
    current = getattr(self,'_xi_lights',None)
    if (not ship or fields[1]!=ship['mode'] or not fields[3].isdigit() or
            int(fields[3])<=0 or not fields[4].replace('.','',1).isdigit() or
            int(fields[3])>float(fields[4])+1):
        if current is not None:
            _xi_end(self)
        return
    now = _xi_clock.time()
    if current is not None and current['code']==fields[-1]:
        # Remaining seconds are rounded up by the server. An unchanged reply
        # to a repeated F press must never restart or extend a command.
        current['until'] = min(current['until'],now+int(fields[3])+.15)
        return
    _xi_end(self)
    elapsed = max(0.,float(fields[4])-int(fields[3]))
    self._xi_lights = dict(code=fields[-1],start=now-elapsed,until=now+int(fields[3])+.15,
                           next=now,rows=[],owner=None,hidden=True,failed=False)

def _xi_attach(self,state,model):
    # ShipModel owns a private scene graph. A model on the global graph
    # cannot be attached to a node owned by this graph.
    rows = state['rows']
    for name,variant in _xi_mounts[state['code']]['mounts']:
        node = model.node(name)
        if node is None:
            raise ValueError('Missing command port '+name)
        # One shared parent lets us render the farthest sprite first while
        # resolving each light at its original, animated port.
        parent = rows[0][0] if rows else node
        row = [parent,None,None,_xi_styles[variant],node]
        rows.append(row)
        for slot,path in ((1,'beam'),(2,'glow')):
            obj = _xi_clock.Model('content/gameplay/xi/commands/'+path+'.model',model.graph)
            obj.visible = False
            parent.attach(obj)
            row[slot] = obj

def _xi_render(self):
    state = self._xi_lights
    now = _xi_clock.time()
    if not self.battleStarted or not self.isAlive or now>=state['until']:
        _xi_end(self)
        return
    if state['failed'] or now<state['next']:
        return
    state['next'] = now+1./30.
    try:
        camera = Camera.get()
        vehicle = self.getOwnVehicle()
        if not vehicle or vehicle.isDestroyed or not vehicle.isAlive:
            _xi_end(self)
            return
        hull = vehicle.components.hull.compositeModel
        if hull is not state['owner']:
            _xi_detach(state['rows'])
            state['rows'] = []
            state['owner'] = hull
            state['hidden'] = True
        rows = state['rows']
        if (hull is None or camera is None or camera.isBinocular() or
                camera.getModeIndex()==Camera.CameraMode.TacticalMap):
            if not state['hidden']:
                for parent,beam,glow,style,port in rows:
                    beam.visible = glow.visible = False
                state['hidden'] = True
            return
        import Math as math3d
        if not rows:
            _xi_attach(self,state,hull)
        eye = math3d.Matrix(_xi_clock.camera().invViewMatrix).translation
        age = max(0.,(now-state['start'])*1000.)
        first = age<5000.
        scale,roll,pitch = math3d.Matrix(),math3d.Matrix(),math3d.Matrix()
        inverse = math3d.Matrix(rows[0][0])
        inverse.invert()
        by_depth = []
        for i,row in enumerate(rows):
            spec,node = row[3:]
            frame = math3d.Matrix(node)
            width = spec['sizes'][0]+(spec['sizes'][1]-spec['sizes'][0])*((i*7+5)%11)/10.
            depth = (frame.translation+frame.applyToAxis(2)*width).distSqrTo(eye)
            by_depth.append((depth,i,frame,spec,width))
        by_depth.sort(reverse=True)
        for row,(_,i,frame,spec,width) in zip(rows,by_depth):
            beam,glow = row[1:3]
            # Rotate about each original local +Z. One plane remains facing
            # the viewer even while the ship rolls or the camera turns.
            ray = eye-frame.translation
            x,y,z = [ray.dot(frame.applyToAxis(k)) for k in (0,1,2)]
            turn = _xi_math.atan2(-x,y)
            roll.setRotateZ(turn)
            frame.postMultiply(inverse)
            phase = age if first else max(0.,age-5000.-i*137.)%5000.
            amount = _xi_level(spec['start'] if first else spec['beam'],phase)/.42
            scale.setScale((.53*width*amount,1.,width*(.5+.5*amount)))
            scale.postMultiply(roll)
            scale.postMultiply(frame)
            beam.root.localMatrix = scale
            beam.visible = amount>.01
            # The emitting lamp is a separate screen-facing glow sprite.
            radius = spec['glow']*(1.+_xi_level(spec['flare'],age%5000.))
            pitch.setRotateX(-_xi_math.atan2(_xi_math.sqrt(x*x+y*y),z))
            scale.setScale((radius,radius,radius))
            scale.postMultiply(pitch)
            scale.postMultiply(roll)
            scale.postMultiply(frame)
            glow.root.localMatrix = scale
            glow.visible = True
        state['hidden'] = False
    except Exception as exc:
        state['failed'] = True
        _xi_detach(state['rows'])
        state['rows'] = []
        _xi_fx_warning(self,exc)

PlayerAvatar._xi_render = _xi_render
'''

# Included alongside the existing ship health handler, never in its place.
VEHICLE = '''
import BigWorld as _xi_world
_xi_base_visual = Vehicle.shootGuns

def _xi_shot_visual(self, mask):
    # The stock player visual creates one shot sprite per shootModelNode
    # before purging effects. Remember only the new shot IDs. Leave any
    # old sprites, other attachments and other ships entirely alone.
    if not self.isPlayer:
        return _xi_base_visual(self,mask)
    value = getattr(_xi_world.player(),'_xi_burst_glow',1.)
    if value==1.:
        return _xi_base_visual(self,mask)
    changed = []
    try:
        for i,unit in enumerate(self.components.artillery.guns):
            if mask & (1<<i) and unit.shootModelNodes:
                source = unit.shooter
                changed.append((source,source.uniqueEffectId,len(unit.shootModelNodes)))
    except Exception as exc:
        _xi_sprite_warning(self,exc)
    result = _xi_base_visual(self,mask)
    for source,start,count in changed:
        try:
            for key in xrange(start,min(start+count,source.uniqueEffectId)):
                effect = source.effectData.get(key)
                if effect is not None:
                    effect.setIntensity(value)
        except Exception as exc:
            _xi_sprite_warning(self,exc)
    return result

def _xi_sprite_warning(self,exc):
    if not getattr(self,'_xi_sprite_warned',False):
        self._xi_sprite_warned = True
        import sys
        sys.stdout.write('[XI sprite] %s: %s\\n'%(type(exc).__name__,exc))

Vehicle.shootGuns = _xi_shot_visual
'''
