package {
    import flash.display.DisplayObject;
    import flash.display.DisplayObjectContainer;
    import flash.display.MovieClip;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.geom.Point;
    import lesta.data.GameDelegate;
    import flash.utils.getTimer;

    // Loaded as one sibling of the existing 1219756 weapons panel.
    public dynamic class OfflineXI extends MovieClip {
        private var registered:Boolean;
        private var bar:Sprite;
        private var data:Array;
        private var weapon:int;
        private var alt:Boolean;
        private var cursor:Boolean;
        private var finished:Boolean;
        private var f:XISlot;
        private var g:XISlot;
        private var gauge:XIGauge;
        private var panel:Object;
        private var groups:Array = [];
        private var offset:Number;
        private var displayed:Number;
        private var origin:Number;
        private var target:Number;
        private var began:int;
        private var activated:int = -10000;
        private var stamp:int;
        private var first:Boolean = true;
        private var aim:DisplayObject;
        private var zoom:DisplayObject;
        private var marker:DisplayObject;
        private var priorText:String = "";

        public function OfflineXI() {
            super();
            visible = false;
            mouseEnabled = false;
            addEventListener(Event.ADDED_TO_STAGE,init);
            addEventListener(Event.REMOVED_FROM_STAGE,dispose);
        }

        private function init(e:Event):void {
            if (registered) return;
            GameDelegate.addCallBack("offlineXI.state",this,receive);
            registered = true;
            GameDelegate.call("offlineXI.ready",[]);
        }
        private function stopBattle():void {
            finished = true;
            visible = false;
            removeEventListener(Event.ENTER_FRAME,frame);
            if (panel) {
                panel.removeEventListener(Event.RESIZE,layout);
                for each (var pos:Object in groups) pos.clip.x = pos.base;
                groups.length = 0;
            }
            panel = null;
        }
        private function dispose(e:Event):void {
            stopBattle();
            if (registered) GameDelegate.removeCallBack(this,"offlineXI.state");
            registered = false;
        }
        private function vision(on:Boolean):void {
            alt = on;
            if (data) repaint();
        }
        private function pointer(on:Boolean,over:Boolean):void {
            cursor = on;
            if (f) f.mouseEnabled = cursor;
            if (g) g.mouseEnabled = cursor;
        }
        private function click(e:MouseEvent):void {
            if (cursor && registered && !finished && e.target is XISlot) {
                GameDelegate.call("offlineXI.press",[XISlot(e.target).keyName]);
                e.stopPropagation();
            }
        }
        private function build(keys:String,mode:String):void {
            bar = new Sprite();
            bar.mouseEnabled = false;
            addChild(bar);
            if (keys.indexOf("F")>=0) {
                f = new XISlot("F",mode);
                bar.addChild(f);
                gauge = new XIGauge(mode=="burst");
                addChild(gauge);
            }
            if (keys.indexOf("G")>=0) {
                g = new XISlot("G","torpedo");
                g.x = f ? 65 : 0;
                bar.addChild(g);
            }
            pointer(cursor,false);
            bar.addEventListener(MouseEvent.CLICK,click);
            addEventListener(Event.ENTER_FRAME,frame);
        }
        private function receive(text:String,selected:int,pointerOn:Boolean,showAlt:Boolean):void {
            if (finished) return;
            if (!text) { stopBattle(); return; }
            if (cursor!=pointerOn) pointer(pointerOn,false);
            if (alt!=showAlt) vision(showAlt);
            var a:Array = text.split("|");
            if (a.length!=16 || a[0]=="") return;
            weapon = selected;
            if (priorText==text) return;
            if (!bar) build(a[0],a[1]);
            priorText = text;
            stamp = getTimer();
            var next:Number = XIVisual.fraction(Number(a[2])*.01);
            if (first) {
                displayed = origin = target = next;
                first = false;
            }
            if (target!=next) {
                origin = displayed;
                target = next;
                began = stamp;
            }
            if (int(a[3])>0 && (!data || int(data[3])<=0)) activated = stamp;
            data = a;
            repaint();
            visible = true;
        }
        private function repaint():void {
            if (f) f.update(data,alt);
            if (g) g.update(data,alt);
        }

        private function sibling(key:String):DisplayObject {
            if (!parent) return null;
            var group:DisplayObjectContainer = parent;
            for (var n:int=0; group && n<3; n++, group=group.parent) {
                var s:DisplayObject = group.getChildByName(key);
                if (s && "content" in s && Object(s).content is DisplayObject) s = Object(s).content;
                if (s) return s;
                if (key!="weaponsPanel") continue;
                // Some window layouts assign an instance name to the clip.
                for (var i:int=0; i<group.numChildren; ++i) {
                    var clip:DisplayObject = group.getChildAt(i);
                    if ("artilleryPanel" in clip && "consumesPanel" in clip && "size" in clip)
                        return clip;
                }
            }
            return null;
        }

        // A native resize first restores the original weapon group locations.
        // Move the two banks once per layout, never once per frame.
        private function layout(e:Event=null):void {
            var right:Object = panel.consumesPanel;
            var inner:Number = f && g ? 125 : 60;
            var scale:Number = stage.stageWidth<1280 ? .76 : .9;
            var half:Number = Math.ceil((inner*scale+14)*.5);
            var hasRight:Boolean = right && right.parent==panel && right.visible;
            offset = (hasRight ? right.x-10 : panel.size.width+10)-inner*scale*.5;
            bar.scaleX = bar.scaleY = scale;
            groups.length = 0;
            for each (var name:String in ["artilleryPanel","torpedoPanel","consumesPanel"]) {
                var o:Object = panel[name];
                if (!o || o.parent!=panel) continue;
                groups.push({clip:o,base:o.x});
                o.x += o==right ? half : -half;
            }
        }
        private function frame(e:Event):void {
            if (!data || !stage || finished) return;
            if (!panel) {
                panel = sibling("weaponsPanel");
                if (!panel || !("size" in panel) || !panel.size || panel.size.width<5) {
                    panel = null;
                    return;
                }
                panel.addEventListener(Event.RESIZE,layout);
                aim = sibling("crosshairDefault");
                zoom = sibling("crosshairFPS");
                marker = sibling("gunMarkerPlaceholder");
                layout();
            }
            var bottom:Point = globalToLocal(panel.localToGlobal(new Point(offset,panel.size.height)));
            bar.x = Math.round(bottom.x);
            bar.y = Math.round(bottom.y-61*bar.scaleY);
            bar.visible = panel.visible && panel.alpha>.01;
            bar.alpha = panel.alpha;
            var now:int = getTimer();
            var t:Number = XIVisual.fraction((now-began)/350);
            displayed = origin+(target-origin)*(t*t);
            var age:int = now-activated;
            var pulse:Number = age>=0 && age<625 ? Math.abs(Math.sin(age*Math.PI/312.5)) : 0;
            var blink:Number = .5+.48*Math.cos(now*Math.PI/520);
            var decay:Number = int(data[5])>=0 && int(data[5])<=3 ?
                Math.min(displayed,Number(data[6])*.01) : 0;
            var elapsed:Number = Math.min(.999,(now-stamp)*.001);
            var active:Boolean = int(data[3])>0;
            var remaining:Number = active ? (int(data[3])-elapsed)/Math.max(1,Number(data[4])) : 0;
            if (data[1]=="burst") remaining = (int(data[10])-elapsed)/Math.max(1,Number(data[11]));
            if (f) f.animate(displayed,remaining,decay,blink,pulse,alt);
            if (g) g.animate(0,(int(data[14])-elapsed)/Math.max(1,Number(data[15])),0,0,0,alt);
            if (!gauge) return;
            var fps:Boolean = zoom && zoom.visible;
            var cross:DisplayObject = fps ? zoom : aim;
            gauge.visible = weapon==0 && cross && cross.visible && (!marker || marker.visible);
            if (gauge.visible) {
                var center:Point = globalToLocal(cross.localToGlobal(new Point(0,0)));
                gauge.x = Math.round(center.x);
                gauge.y = Math.round(center.y)+(data[1]=="burst" ? 50 : 0);
                var level:Number = active ? XIVisual.fraction(remaining) : displayed;
                gauge.update(fps,int(data[7])==1,level,active ? level : target,decay,blink,active,age);
            }
        }
    }
}

