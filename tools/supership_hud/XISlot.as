package {
    import flash.display.Bitmap;
    import flash.display.DisplayObject;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.utils.getTimer;

    // The fire selector has no reload counter. It is a toggle, even while
    // the original ammunition buttons are counting down. Instructions use
    // an independent charge mask, work bar and hold-Alt presentation.
    public final class XISlot extends Sprite {
        public var keyName:String;
        public var iconName:String;
        public var held:Boolean;
        private var mode:String;
        private var charging:Boolean;
        private var track:Bitmap;
        private var fill:Bitmap;
        private var full:Bitmap;
        private var warning:Bitmap;
        private var clip:Shape;
        private var flashClip:Shape;
        private var trackClip:Shape;
        private var symbol:Bitmap;
        private var secondary:Bitmap;
        private var work:Sprite;
        private var overlay:Sprite;
        private var key:Bitmap;
        private var keyOn:Bitmap;
        private var letter:DisplayObject;
        private var active:Bitmap;
        private var hover:Bitmap;
        private var flashEdge:Bitmap;
        private var flashTint:Bitmap;
        private var workBar:Bitmap;
        private var workClip:Shape;
        private var count:TextField;
        private var delay:TextField;
        private var progress:TextField;
        private var percent:TextField;
        private var shade:Shape;
        private var lock:Bitmap;
        private var busy:Boolean;
        private var lit:Boolean;
        private var locked:Boolean;
        private var changed:int = -10000;
        private var lastWork:int = -10000;
        private var pop:int = -10000;
        private var lockTime:int = -10000;
        private var moveTime:int = -10000;
        private var oldHover:Number = 0;
        private var lastHeight:Number = -1;
        private var armed:Boolean;
        private var ready:Boolean;
        private var switchAt:int = -10000;
        private var roundAt:int = -10000;
        private var pulse:Bitmap;
        private var deselect:Bitmap;
        private var pips:Shape;
        private var burstCount:int;
        private var fired:int;

        public function XISlot(action:String, style:String, modified:Boolean=false) {
            super();
            keyName = action;
            mode = style;
            name = "xiSlot"+action;
            mouseChildren = mouseEnabled = false;
            buttonMode = true;
            charging = mode!="burst" && mode!="torpedo";
            graphics.beginFill(0, .004);
            graphics.drawRect(0,0,60,60);
            graphics.endFill();
            if (charging) {
                track = XIVisual.image(this,"charge_track");
                trackClip = maskRect(2,3,56,54);
                track.mask = trackClip;
                fill = XIVisual.image(this,"charge_yellow");
                clip = maskRect(2,57,56,.01);
                fill.mask = clip;
                full = XIVisual.image(this,"charge_green");
                warning = XIVisual.image(this,"charge_white");
                flashClip = maskRect(2,3,56,54);
                warning.mask = flashClip;
                full.visible = warning.visible = false;
            }
            iconName = charging ? mode : mode=="burst" ? (modified ? "BurstSecondary" : "BurstIcon") : "Torpedo1";
            symbol = XIVisual.image(this,iconName);
            if (mode=="torpedo") secondary = XIVisual.image(this,"Torpedo2");
            if (charging) {
                overlay = new Sprite();
                addChild(overlay);
                overlay.graphics.beginFill(0, .8);
                overlay.graphics.drawRect(0,0,60,60);
                overlay.graphics.endFill();
                delay = XIVisual.label(overlay,0,13,60,17,0xffffff,false,false);
                progress = XIVisual.label(overlay,0,29,60,21,0xffffff,false);
                percent = XIVisual.label(overlay,0,34,20,15,0xffffff,false,false);
                percent.text = "%";
                progress.alpha = .7;
                percent.alpha = .5;
                overlay.visible = false;
            }
            if (mode!="burst") {
                work = new Sprite();
                addChild(work);
                XIVisual.image(work,"slot_bg",-4,-4);
                var tint:Bitmap = XIVisual.image(work,charging ? "slot_tint_green" : "slot_tint_orange",-4,-4);
                workClip = maskRect(0,0,60,60);
                tint.mask = workClip;
                workBar = XIVisual.image(work,charging ? "slot_bar_green" : "slot_bar_orange",-4,0);
                count = XIVisual.label(work,0,10,60,27,charging ? 0x4ce8aa : 0xffe68b);
                work.visible = false;
            }
            active = XIVisual.image(this,"slot_stroke_green",-4,-4);
            flashTint = XIVisual.image(this,"slot_tint_green",-4,-4);
            flashEdge = XIVisual.image(this,"slot_stroke_green",-4,-4);
            if (!charging) {
                pulse = XIVisual.image(this,"slot_stroke_orange",-4,-4);
                deselect = XIVisual.image(this,"slot_stroke_white",-4,-4);
                pulse.visible = deselect.visible = false;
                if (mode=="burst") {
                    pips = new Shape();
                    pips.visible = false;
                    addChild(pips);
                }
            }
            hover = XIVisual.image(this,"slot_stroke_white",-4,-4);
            active.visible = flashTint.visible = flashEdge.visible = false;
            hover.alpha = 0;
            shade = new Shape();
            shade.graphics.beginFill(0,.5);
            shade.graphics.drawRect(0,0,60,60);
            shade.graphics.endFill();
            addChild(shade);
            lock = XIVisual.image(this,"LockIcon");
            shade.visible = lock.visible = false;
            key = XIVisual.image(this,"KeyWhite",20,60);
            keyOn = XIVisual.image(this,"KeyGreen",20,60);
            key.width = key.height = keyOn.width = keyOn.height = 20;
            if (mode=="torpedo") {
                // The Chinese 1219756 movie renders a standalone G as '*'.
                // Keep input independent of text rendering on that build.
                var glyph:Shape = new Shape();
                glyph.graphics.lineStyle(2,0,1,true,"normal","none","miter");
                glyph.graphics.moveTo(33.5,67);
                glyph.graphics.curveTo(33.5,64.5,30,64.5);
                glyph.graphics.curveTo(26.5,64.5,26.5,68);
                glyph.graphics.lineTo(26.5,72);
                glyph.graphics.curveTo(26.5,75.5,30,75.5);
                glyph.graphics.curveTo(32.5,75.5,33.5,74.5);
                glyph.graphics.lineTo(33.5,70);
                glyph.graphics.lineTo(30,70);
                addChild(glyph);
                letter = glyph;
            } else {
                var label:TextField = XIVisual.label(this,15,58,30,16,0x000000,false);
                label.text = action;
                letter = label;
            }
            addEventListener(MouseEvent.ROLL_OVER,roll);
            addEventListener(MouseEvent.ROLL_OUT,roll);
        }

        private function maskRect(x0:Number,y0:Number,w:Number,h:Number):Shape {
            var shape:Shape = new Shape();
            shape.graphics.beginFill(0xffffff);
            shape.graphics.drawRect(0,0,w,1);
            shape.graphics.endFill();
            shape.x = x0;
            shape.y = y0;
            shape.scaleY = h;
            addChild(shape);
            return shape;
        }

        private function roll(e:MouseEvent):void {
            setHover(e.type==MouseEvent.ROLL_OVER);
        }

        public function setHover(state:Boolean):void {
            if (held==state) return;
            held = state;
            oldHover = hover.alpha;
            moveTime = getTimer();
        }

        public function update(a:Array, alt:Boolean, selected:int, cursor:Boolean, nativeTime:Number=-1):void {
            var now:int = getTimer();
            var on:Boolean = false, inUse:Boolean = false, disable:Boolean = false;
            var seconds:int;
            if (charging) {
                seconds = int(a[3]);
                inUse = seconds>0;
                var charged:Boolean = Number(a[2])>=100;
                if (armed && ((charged && !ready) || (inUse && !busy))) pop=now;
                ready = charged;
                track.visible = !alt && !charged && !inUse;
                fill.visible = track.visible;
                full.visible = !alt && charged && !inUse;
                symbol.visible = !alt || inUse;
                overlay.visible = alt && !inUse;
                if (overlay.visible) {
                    var r:int = int(a[5]);
                    delay.text = r>0 ? XIVisual.time(r) : "";
                    delay.textColor = r<5 ? 0xff5252 : r<10 ? 0xffcc66 : 0xffffff;
                    delay.alpha = .8;
                    progress.text = String(Math.round(Number(a[2])*10)/10);
                    // Modern Alt view centres the number and the sign as
                    // one row with a 2px gap, including the one-digit case.
                    var tw:Number = Math.ceil(progress.textWidth);
                    var unit:Number = Math.ceil(percent.textWidth);
                    progress.width = tw+6;
                    percent.width = unit+6;
                    progress.x = Math.round((60-tw-unit-2)*.5)-3;
                    percent.x = progress.x+tw+2;
                }
                on = inUse;
                // The instruction slot has no aim-mode lock in 15.11.
            } else if (mode=="torpedo") {
                seconds = nativeTime>=0 ? int(nativeTime) : int(a[14]);
                inUse = nativeTime>=0 ? nativeTime>0 : seconds>0;
                on = int(a[12])==1;
                iconName = on ? "Torpedo2" : "Torpedo1";
                if (armed && busy && !inUse) pop=now;
                secondary.visible = on;
                symbol.visible = !on;
            } else {
                on = int(a[7])==1;
                disable = selected!=0;
                if (!on) roundAt = -10000;
            }
            if (disable!=locked) lockTime = now;
            if (on!=lit) changed = now;
            if (inUse!=busy) lastWork = now;
            busy = inUse;
            locked = disable;
            lit = on;
            active.visible = on;
            if (work) {
                work.visible = busy;
                count.text = busy ? XIVisual.time(seconds) : "";
                if (busy && nativeTime>=0 && nativeTime<10) count.text = nativeTime.toFixed(1);
            }
            if (!cursor) setHover(false);
            mouseEnabled = cursor;
            buttonMode = !disable;
            key.visible = !on;
            keyOn.visible = on;
            var keyAlpha:Number = mode=="burst" && (!on || disable) ? .8 : 1;
            key.alpha = keyAlpha*.5;
            keyOn.alpha = keyAlpha*(disable ? .5 : 1);
            letter.alpha = keyAlpha*(on && !disable ? 1 : .75);
            armed = true;
        }

        private function sizeAtCentre(b:Bitmap, width:Number):void {
            b.width = b.height = width;
            b.x = b.y = 30-width*.5;
        }

        // The slot keyframes use the supplied 68px artwork. The authoritative
        // indices distinguish returning to normal from an unchanged refresh.
        public function switched(now:int, enabled:Boolean):void {
            switchAt = now;
            roundAt = pop = -10000;
            deselect.visible = !enabled;
            flashEdge.visible = enabled;
        }

        public function salvo(now:int, total:int, pending:int):void {
            if (!pips || total<2 || pending<0 || pending>=total) return;
            roundAt = now;
            burstCount = total;
            fired = total-pending;
            pips.graphics.clear();
            for (var i:int=0;i<burstCount;++i) {
                pips.graphics.beginFill(i<fired ? 0x4ce8aa : 0xffffff, i<fired ? 1 : .36);
                pips.graphics.drawRect(31-6*burstCount+12*i,53,10,3);
                pips.graphics.endFill();
            }
        }

        private function ring(art:Bitmap, t:int):void {
            art.visible = t>=0 && t<300;
            if (art.visible) {
                sizeAtCentre(art,68*(1+.3*t/300));
                art.alpha = 1-t/300;
            }
        }

        public function animate(now:int, level:Number, remaining:Number, warn:Number, alt:Boolean):void {
            var dt:int;
            var v:Number;
            if (charging) {
                var top:Number = 57-level*54;
                if (lastHeight!=top) {
                    lastHeight = top;
                    trackClip.scaleY = Math.max(.01,top-3);
                    clip.y = top;
                    clip.scaleY = Math.max(.01,57-top);
                }
                warning.visible = warn>0 && !alt && !busy;
                if (warning.visible) {
                    flashClip.y = top;
                    flashClip.scaleY = Math.max(.01,warn*54);
                    warning.alpha = 1-(now%500)/500;
                }
                active.alpha = 1-.7*((now-lastWork)%1000)*.001;
            } else {
                if (lit) {
                    v = XIVisual.fraction((now-changed)/150);
                    sizeAtCentre(active,68*(1.2-.2*v));
                }
                dt = now-switchAt;
                if (dt>=0 && dt<300 && !lit) ring(deselect,dt);
                else deselect.visible = false;
                if (mode=="torpedo") {
                    ring(pulse,dt);
                    // Crossfade both directions, including a switch while
                    // reloading. The labels and countdown remain on top.
                    v = XIVisual.fraction(dt/150);
                    var next:Bitmap = lit ? secondary : symbol;
                    var old:Bitmap = lit ? symbol : secondary;
                    old.visible = v<1;
                    old.alpha = 1-v;
                    next.visible = true;
                    next.alpha = v;
                    sizeAtCentre(next,60*(1.2-.2*v));
                } else {
                    dt = now-roundAt;
                    ring(pulse,dt);
                    pips.visible = lit && !locked && dt>=0 && dt<(fired==burstCount ? 500 : 2150);
                    if (pips.visible) pips.alpha = fired==burstCount ? XIVisual.fraction((500-dt)/200) : 1;
                }
            }
            dt = now-pop;
            flashTint.visible = dt<500;
            if (flashTint.visible) flashTint.alpha = Math.min(1,1.5*(1-dt/500));
            ring(flashEdge,lit && !charging && mode=="burst" ? now-switchAt : dt);
            if (busy) {
                var amount:Number = XIVisual.fraction(charging ? remaining : 1-remaining);
                workClip.scaleY = Math.max(.01,60*amount);
                workClip.y = 60-workClip.scaleY;
                workBar.y = Math.round(workClip.y);
            }
            if (mode!="torpedo") {
                dt = now-lockTime;
                shade.visible = locked || dt<500;
                lock.visible = locked || dt<350;
                if (shade.visible) {
                    shade.alpha = locked ? XIVisual.fraction(dt/150) : XIVisual.fraction((500-dt)/150);
                    v = locked ? XIVisual.bounce(dt/500) : 1-Math.pow(XIVisual.fraction(dt/350),4);
                    sizeAtCentre(lock,60*(2-v));
                    lock.alpha = locked ? XIVisual.fraction(dt/150) : v;
                }
            }
            if (!charging) {
                v = XIVisual.fraction((now-moveTime)/(held?200:100));
                hover.alpha = oldHover*(1-v)+(held ? .6 : 0)*v;
            }
        }
    }
}

