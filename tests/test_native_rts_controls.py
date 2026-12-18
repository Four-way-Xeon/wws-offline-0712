"""Right-click removal is restricted to the hovered selected squadron's order."""
import os
import math
import sys
import types
import unittest
import zipfile
sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(__file__)),'tools'))
from native_rts_controls import BUILD,NAV,PILOT_SELECTION,reader,DIVE_DECAL,DIVE_DRAW,DIVE_STATUS


class Values(object):
    def __init__(self,**values):
        self.__dict__.update(values)


class Owner(dict):
    def has(self,key):
        return key in self


class DiveMarkers(unittest.TestCase):
    def setUp(self):
        self.events = events = []
        class Avatar(object):
            def onChatMessage(self,*args):
                return 'chat'
            def receive_squadronUpdatePassiveAura(self,*args):
                events.append(args)
        class Drawing(object):
            isLocked = isMouse = inDefense = False
            targetPos = aimPoint = None
            def setAttackAngle(self,yaw):
                self.angle = yaw
            def updateAimPoints(self):
                return self.inDefense
        self.player,self.drawing = Avatar(),Drawing
        self.squad = (5<<32)|1001
        self.marker = '%d|32|14.5|-35.2|1.5|1' % self.squad
        scope = dict(PlayerAvatar=Avatar,BombDrawInfo=Drawing,Vector3=lambda *xyz:xyz,
                     BigWorld=Values(player=lambda:self.player))
        exec compile(DIVE_STATUS+DIVE_DRAW,'dive-under-test','exec') in scope

    def info(self,squad,order,locked=True,mouse=False):
        draw = self.drawing()
        draw.squadron,draw.order = Values(id=squad),Values(uniqueID=order)
        draw.isMouse,draw.isLocked = mouse,locked
        return draw

    def test_lock_is_order_local_and_lasts_until_the_last_fading_frame(self):
        p = self.player
        self.assertEqual(p.onChatMessage(9,'offline_dive','',self.marker),'chat')
        self.assertEqual(p.onChatMessage(0,'offline_xi','',self.marker),'chat')
        p.onChatMessage(0,'offline_dive','',self.marker)
        first = self.info(self.squad,32)
        self.assertTrue(first.updateAimPoints())
        self.assertEqual(first.targetPos,(14.5,0.,-35.2))
        self.assertEqual(first.angle,1.5)
        for other in (self.info(self.squad,31),self.info(self.squad+1,32),
                      self.info(self.squad,32,mouse=True),self.info(self.squad,32,locked=False)):
            self.assertFalse(other.updateAimPoints())
            self.assertIsNone(other.targetPos)
        p.onChatMessage(0,'offline_dive','',str(self.squad))
        first.aimPoint,first.inDefense = None,False
        self.assertTrue(first.updateAimPoints())
        self.assertEqual(first.aimPoint,first.targetPos)
        self.assertFalse(self.info(self.squad,32).updateAimPoints())

    def test_preview_follows_only_its_own_aura_and_keeps_stock_effects(self):
        preview = self.info(self.squad,32,locked=False,mouse=True)
        for flag in (True,False):
            self.player.receive_squadronUpdatePassiveAura(self.squad,flag)
            self.assertEqual(preview.updateAimPoints(),flag)
            self.assertFalse(self.info(self.squad+1,32,locked=False).updateAimPoints())
        self.assertEqual(self.events,[(self.squad,True),(self.squad,False)])

    def test_decal_basis_remains_orthogonal_for_axial_and_oblique_approaches(self):
        class Matrix(object):
            def __init__(self):
                self.rows = [[float(i==j) for j in range(4)] for i in range(4)]
            def setElement(self,i,j,v):
                self.rows[i][j] = v
        class Drawer(object):
            numGroup = 2
        calls = []
        def record(*args):
            calls.append(args)
        scope = dict(allowDraw=True,Math=Values(Matrix=Matrix),AimDrawerAsDecal=Drawer,
                     Lesta=Values(enableAim=record,aimGroupBasis=record,aimVolumeSize=record,
                                  aimVolumeOutlineWidth=record))
        exec compile(DIVE_DECAL,'decal-under-test','exec') in scope
        draw = Drawer()
        for angle in (0.,math.pi,.61,-1.5,math.pi*.5):
            x,z = math.sin(angle),math.cos(angle)
            draw.replaceDecal((12.,0.,-50.),(x,0.,z),(17.,20.,8.),.4)
            a,b,c,t = calls[-3][1].rows
            self.assertEqual(a,[x,0.,z,0.])
            self.assertEqual(b,[0.,1.,0.,0.])
            self.assertAlmostEqual(a[0]*c[2]-c[0]*a[2],1.)
            self.assertAlmostEqual(a[0]*c[0]+a[2]*c[2],0.)
            self.assertEqual(t,[12.,0.,-50.,1.])
            self.assertEqual(calls[-2:],[(2,0,(17.,20.,8.)),(2,0,.4)])
        scope['allowDraw'] = False
        draw.replaceDecal(None,None,None,None)
        self.assertEqual(len(calls),20)


class PilotSelection(unittest.TestCase):
    def setUp(self):
        self.events,self.switches,self.messages = [],[],[]
        sound = Values(setSwitch=lambda *args:self.switches.append(args),
                       playEvent=self.events.append,getGameObjectID=lambda:71)
        scope = dict(WWISE=Values(PostMessagePack=lambda queue,batch:self.messages.append((queue,batch))))
        # Exercise the actual feedback slot lookup, selection sound and message
        # packing functions, replacing only the engine and the audio device.
        with zipfile.ZipFile(os.path.join(BUILD,'res','scripts.zip')) as archive:
            def native(module,*indices):
                code = reader.decode(archive.read('scripts/'+module+'.pyc'))
                for index in indices:
                    code = code.co_consts[index]
                return types.FunctionType(code,scope)
            self.slot = native('mccdca58d/mad603723/m8abf08e7',518)
            cls = type('PlanesFeedbackFeature',(object,),dict(selected=native('md4b64024/Features',65,4)))
            scope.update(PlanesFeedbackFeature=cls,
                         ModsFunctions=Values(PlayMessage=native('md4b64024/m7194920b',6)))
        exec PILOT_SELECTION in scope
        self.now = 1.
        scope['_rts_time'] = Values(time=lambda:self.now)
        self.feature = cls()
        self.feature.planesFeedbackGameObject = sound

    def test_all_native_slots_have_one_correct_marker_and_call_sign(self):
        for kind,voice in ((1,'Bomber'),(2,'Torpedo'),(3,'Fighter')):
            for i in xrange(8):
                self.feature.selected(kind,self.slot(i))
                self.assertEqual(self.switches[-1],('Plane_Type',voice))
                queue,batch = self.messages[-1]
                self.assertEqual(queue,'PlaneStatusChanged')
                message, = batch
                self.assertEqual(message['GameObject'],71)
                self.assertEqual(message['Name'],'Play_Pilots_ID')
                self.assertEqual(dict(message['Switches']),dict(PlaneID='id%d'%(i+2),Plane_Type=voice))
        self.assertEqual(self.events,['Play_Planes_Select']*24)
        self.assertEqual(len(self.messages),24)

    def test_repeat_filter_does_not_mute_switching_or_later_reselection(self):
        self.feature.selected(2,'id4')
        self.feature.selected('Bomber','id4')
        self.feature.selected(1,'id5')
        self.now += .4
        self.feature.selected(1,'id5')
        self.feature.selected(0,'id2')
        self.assertEqual(len(self.messages),3)
        self.assertEqual(len(self.events),4)
        self.assertEqual(self.switches[-1],('Plane_Type','Scout'))


class WaypointRemoval(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.owner = Owner(own=Values(id=7))
        self.component = Values(owner=Values(ref=self.owner),orderId=9)
        self.selected = [7]
        component,calls = self.component,self.calls
        cls = type('NavpointSystem',(object,),{
            '_NavpointSystem__onNavpointMouseOver':lambda s,*args:None,
            '_NavpointSystem__onNavpointMouseOut':lambda s,*args:None,
            '_getComponent':lambda s,e:e,
            '_NavpointSystem__onNavpointRemove':lambda s,_,key:calls.append((self.owner['own'].id,component.orderId))})
        self.scope = dict(NavpointSystem=cls,ComponentClass=Values(ownSquadron='own'))
        exec NAV in self.scope
        self.system = cls()
        self.system._hub = Values(getEntity=lambda key:component if key==77 else None)
        self.system._NavpointSystem__avatar = Values(airplanesCommander=Values(selectedPlanes=self.selected))

    def hover(self):
        self.system._NavpointSystem__onNavpointMouseOver(None,77)

    def remove(self):
        return self.scope['_wws_remove_hovered_navpoint']()

    def test_only_hovered_selected_order_is_removed_once(self):
        self.assertFalse(self.remove())
        self.hover()
        self.assertTrue(self.remove())
        self.assertEqual(self.calls,[(7,9)])
        self.assertFalse(self.remove())

    def test_other_squadron_and_ship_autopilot_are_not_removed(self):
        self.hover()
        self.selected[:] = [6]
        self.assertFalse(self.remove())
        self.selected[:] = [7]
        self.owner.clear()
        self.assertFalse(self.remove())
        self.assertFalse(self.calls)

    def test_mouseout_and_stale_marker_do_not_remove_orders(self):
        self.hover()
        self.system._NavpointSystem__onNavpointMouseOut(None,77)
        self.assertFalse(self.remove())
        self.hover()
        self.system._hub.getEntity = lambda key:None
        self.assertFalse(self.remove())
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()
