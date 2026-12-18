package {
    import flash.display.Bitmap;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.utils.getTimer;
    import lesta.api.ModBase;

    // ModsAPI owns the visual layer and exposes a strongly scoped input event.
    // The companion layout element places stock slots on the same logical grid.
    public final class Main extends ModBase {
        private var view:Sprite;
        private var bar:Sprite;
        private var tags:Sprite;
        private var alternateIcons:Array = [];
        private var f:XISlot;
        private var g:XISlot;
        private var gauge:XIGauge;
        private var edges:XICommandFlash;
        private var tip:XITip;
        private var hot:XISlot;
        private var hoverAt:int;
        private var fadeAt:int;
        private var fadeAlpha:Number;
        private var info:Object;
        private var data:Array;
        private var previous:String;
        private var displayed:Number;
        private var origin:Number;
        private var target:Number;
        private var began:int;
        private var activated:int;
        private var stamp:int;
        private var selected:int;
        private var zoom:Boolean;
        private var tactical:Boolean;
        private var reload:Number;
        private var alt:Boolean;
        private var cursor:Boolean;
        private var widthPX:int;
        private var heightPX:int;
        private var shownAt:int;

        public function Main() { super(); }

        override public function init():void {
            super.init();
            gameAPI.data.addCallBack("offlineXI.state", receive);
        }

        override public function fini():void {
            clear();
            gameAPI.data.removeCallBack("offlineXI.state", receive);
            super.fini();
        }

        private function clear():void {
            if (view) {
                view.removeEventListener(Event.ENTER_FRAME, frame);
                bar.removeEventListener(MouseEvent.CLICK, clicked);
                gameAPI.stage.removeChild(view);
                view = null;
            }
            f = g = hot = null;
            gauge = null;
            edges = null;
            bar = tags = null;
            alternateIcons.length = 0;
            tip = null;
            info = data = null;
            previous = null;
        }

        private function clicked(e:MouseEvent):void {
            if (!view || !view.visible || !cursor || !(e.target is XISlot)) return;
            var slot:XISlot = XISlot(e.target);
            if (slot.buttonMode) gameAPI.data.call("offlineXI.press",[slot.keyName]);
            e.stopPropagation();
        }

        private function build(mode:String, ship:Object):void {
            info = ship;
            view = new Sprite();
            view.visible = false;
            view.mouseEnabled = false;
            if (ship.rage) {
                edges = new XICommandFlash();
                view.addChild(edges);
            }
            tags = new Sprite();
            tags.mouseEnabled = tags.mouseChildren = false;
            tags.visible = false;
            view.addChild(tags);
            bar = new Sprite();
            bar.mouseEnabled = false;
            bar.addEventListener(MouseEvent.CLICK,clicked);
            view.addChild(bar);
            if (ship.alternate) {
                g = new XISlot(String.fromCharCode(71),"torpedo");
                bar.addChild(g);
            }
            if (ship.hasFire) {
                f = new XISlot("F", mode, info.modified);
                bar.addChild(f);
                gauge = new XIGauge(mode=="burst");
                view.addChild(gauge);
                if (mode=="burst") {
                    for(var i:int=0;i<info.art;++i) {
                        if (info.modified) {
                            alternateIcons.push(XIVisual.image(tags, i==0 ? "AmmoHEAlternate" : "AmmoAPAlternate",
                                                               XILayout.STEP*i,0));
                        }
                        XIVisual.image(tags,"BurstTag",XILayout.STEP*i,0);
                    }
                }
            }
            tip = new XITip();
            view.addChild(tip);
            gameAPI.stage.addChild(view);
            activated = -10000;
            view.addEventListener(Event.ENTER_FRAME, frame);
        }

        private function layout():void {
            var grid:XILayout = new XILayout(info,widthPX,heightPX);
            if (edges) edges.layout(widthPX,heightPX);
            tags.x = grid.start;
            tags.y = grid.top;
            // Apply absolute slot positions after both children are attached.
            // A newly attached GFx sprite can lose its earlier translation.
            if (g) g.x = grid.skill;
            if (f) f.x = grid.fire;
            bar.y = grid.top;
            if (gauge) {
                gauge.x = Math.round(widthPX*.5);
                gauge.y = Math.round(heightPX*.5) + (data[1]=="burst" ? 50 : 0);
            }
        }

        private function receive(text:String, weapon:int, show:Boolean, expanded:Boolean,
                                 inZoom:Boolean, w:int, h:int, pointer:Boolean=false, icons:int=0,
                                 inMap:Boolean=false, nativeTime:Number=-1):void {
            if (!text) { clear(); return; }
            var a:Array = text.split("|");
            if (a.length!=17) return;
            var ship:Object = XIProfiles.ships[a[16]];
            if (!ship || a[0]!=((ship.hasFire?"F":"")+(ship.alternate?String.fromCharCode(71):""))) {
                clear();
                return;
            }
            if (data && (a[16]!=data[16] || a[1]!=data[1])) clear();
            if (!view) build(a[1],ship);
            selected = weapon;
            alt = expanded;
            zoom = inZoom;
            tactical = inMap;
            reload = nativeTime;
            if (edges && (!show || tactical)) edges.reset();
            cursor = show && pointer;
            if (show && !view.visible) shownAt = getTimer();
            view.visible = show;
            view.mouseChildren = cursor;
            if (!cursor) {
                hot = null;
                tip.visible = false;
            }
            if (previous!=text) {
                stamp = getTimer();
                var next:Number = XIVisual.fraction(Number(a[2])*.01);
                if (!data) displayed = origin = target = next;
                if (target!=next) {
                    origin = displayed;
                    target = next;
                    began = stamp;
                }
                // A snapshot or a camera/UI change is not an activation.
                if (data && show && !tactical && int(a[3])>0 && int(data[3])<=0) {
                    activated = stamp;
                    if (edges) edges.play(stamp);
                } else if (int(a[3])<=0 && edges) edges.reset();
                if (data && show && !tactical) {
                    if (g && int(a[12])!=int(data[12])) g.switched(stamp, int(a[12])==1);
                    if (a[1]=="burst") {
                        if (int(a[7])!=int(data[7])) f.switched(stamp, int(a[7])==1);
                        if (int(a[7])==1 && int(a[9])!=int(data[9]))
                            f.salvo(stamp, int(a[8]), int(a[9]));
                    }
                }
                previous = text;
            }
            data = a;
            var sw:int = gameAPI.stage.width;
            var sh:int = gameAPI.stage.height;
            if (sw>0 && sh>0) { w=sw; h=sh; }
            if (w!=widthPX || h!=heightPX || !bar.y) {
                widthPX = w;
                heightPX = h;
                layout();
            }
            tags.visible = a[1]=="burst" && int(a[7])==1 && selected==0;
            // Keep the legacy timer legible until the corresponding slot is ready.
            for (var i:int=0;i<alternateIcons.length;++i)
                alternateIcons[i].visible = (icons & (1<<i)) != 0;
            if (f) f.update(a,alt,selected,cursor);
            if (g) g.update(a,alt,selected,cursor,reload);
            frame(null);
        }

        private function tooltip(now:int):void {
            var slot:XISlot = f && f.held ? f : g && g.held ? g : null;
            if (hot!=slot) {
                hot = slot;
                hoverAt = now;
                if (slot) tip.visible = false;
                else { fadeAt = now; fadeAlpha = tip.alpha; }
            }
            if (!slot) {
                if (tip.visible) {
                    tip.alpha = fadeAlpha*XIVisual.fraction(1-(now-fadeAt)/150);
                    if (tip.alpha<=0) tip.visible = false;
                }
                return;
            }
            if (now-hoverAt<250) return;
            tip.present(slot,data,info);
            tip.scaleX = tip.scaleY = Math.min(1,(bar.y-50)/tip.naturalHeight);
            tip.x = Math.round(Math.max(10, Math.min(widthPX-10-340*tip.scaleX,
                                      bar.x+slot.x+30-170*tip.scaleX)));
            tip.y = Math.round(Math.max(30,bar.y-20-tip.naturalHeight*tip.scaleY));
            tip.alpha = XIVisual.fraction((now-hoverAt-250)/150);
            tip.visible = true;
        }

        private function frame(e:Event):void {
            if (!view || !view.visible || !data) return;
            var now:int = getTimer();
            view.alpha = XIVisual.fraction((now-shownAt)/150);
            if (cursor) tooltip(now);
            if (edges) edges.render(now);
            var t:Number = XIVisual.fraction((now-began)/350);
            displayed = origin + (target-origin)*(t*t);
            var age:int = now-activated;
            var elapsed:Number = Math.min(.999, (now-stamp)*.001);
            var nextTick:Number = int(data[5])-elapsed;
            var decay:Number = int(data[5])>=0 && nextTick<3 ?
                Math.min(displayed, Number(data[6])*.01) : 0;
            var busy:Boolean = int(data[3])>0;
            var remaining:Number = busy ? (int(data[3])-elapsed)/Math.max(1,Number(data[4])) : 0;
            if (f) f.animate(now,displayed,remaining,decay,alt);
            if (g) {
                var seconds:Number = reload>=0 ? reload : int(data[14])-elapsed;
                g.animate(now,0,seconds/Math.max(1,Number(data[15])),0,alt);
            }
            if (!gauge) return;
            gauge.visible = selected==0 && !tactical;
            if (gauge.visible) {
                var level:Number = busy ? XIVisual.fraction(remaining) : displayed;
                var period:int = nextTick<.5 ? 500 : nextTick<1 ? 1000 : 4000;
                gauge.update(zoom,int(data[7])==1,level,busy ? level : target,decay,
                             1-Math.abs(2*(now%period)/period-1),busy,age);
            }
        }
    }
}
