package {
    import flash.display.Bitmap;
    import flash.display.Sprite;
    import flash.display.Shape;
    import flash.geom.ColorTransform;
    import flash.utils.getTimer;

    public final class XIGauge extends Sprite {
        private var burst:Boolean;
        private var normal:Bitmap;
        private var zoom:Bitmap;
        private var light:Bitmap;
        private var head:Bitmap;
        private var arc:Shape;
        private var tip:Shape;
        private var flash1:Bitmap;
        private var flash2:Bitmap;
        private var last:Number = -1;
        private var from:Number = -1;
        private var to:Number = -1;
        private var wasBright:Boolean;
        private var colored:Number = -1;
        private var colorStart:Number;
        private var colorEnd:Number = -1;
        private var colorAt:int;
        private var lastActive:Boolean;
        private var lastZoom:Boolean;
        private var transition:int;
        private var switching:Boolean;
        private static const orange:ColorTransform = new ColorTransform(1,1,1,1,0,-102,-204);
        private static const green:ColorTransform = new ColorTransform(1,1,1,1,-179,-22,-84);

        public function XIGauge(isBurst:Boolean) {
            super();
            mouseEnabled = mouseChildren = false;
            visible = false;
            burst = isBurst;
            if (burst) {
                normal = XIVisual.image(this,"Burst",-16,-16);
                zoom = XIVisual.image(this,"BurstBig",-16,-16);
                return;
            }
            XIVisual.image(this,"ArcTrack",-44);
            light = XIVisual.image(this,"ArcLight",-44);
            light.transform.colorTransform = orange;
            head = XIVisual.image(this,"ArcLight",-44);
            arc = new Shape();
            tip = new Shape();
            addChild(arc);
            addChild(tip);
            light.mask = arc;
            head.mask = tip;
            light.visible = head.visible = false;
            flash1 = XIVisual.image(this,"ArcLight",-44);
            flash2 = XIVisual.image(this,"ArcLight",-44);
            flash1.transform.colorTransform = flash2.transform.colorTransform = green;
            flash1.visible = flash2.visible = false;
        }

        // The 15.11 texture contains just the lower semicircle and both end caps.
        private function sector(shape:Shape, start:Number, end:Number):void {
            shape.graphics.clear();
            if (end<=start) return;
            shape.graphics.beginFill(0xffffff);
            // Same annular sector as the modern crosshair: centre one pixel
            // below the horizontal guide, outer radius 43, inner radius 16.
            var parts:int = Math.max(1,Math.ceil(32*(end-start)));
            shape.graphics.moveTo(-16*Math.cos(start*Math.PI),1+16*Math.sin(start*Math.PI));
            for (var i:int=0;i<=parts;i++) {
                var p:Number = (start+(end-start)*i/parts)*Math.PI;
                shape.graphics.lineTo(-43*Math.cos(p),1+43*Math.sin(p));
            }
            for (i=parts;i>=0;--i) {
                p = (start+(end-start)*i/parts)*Math.PI;
                shape.graphics.lineTo(-16*Math.cos(p),1+16*Math.sin(p));
            }
            shape.graphics.endFill();
        }

        private function pulse(art:Bitmap, t:Number):void {
            art.visible = t>=0 && t<375;
            if (!art.visible) return;
            var second:Boolean=art==flash2;
            var grow:Number = Math.min(1,t/250);
            var tail:Number = Math.max(0,(t-250)/125);
            var scale:Number = 1+(second ? .15*(grow-tail) : .2*grow);
            art.scaleX = art.scaleY = scale;
            art.x = -44*scale;
            art.alpha = (1-grow*(second ? .8 : .5))*(1-tail);
        }

        private function icon(art:Bitmap, scale:Number, opacity:Number):void {
            art.visible = opacity>0 && scale>0;
            if (!art.visible) return;
            art.scaleX = art.scaleY = scale;
            art.x = art.y = -16*scale;
            art.alpha = opacity;
        }

        private function fireMode(fps:Boolean, selected:Boolean):void {
            var now:int = getTimer();
            if (!selected && !lastActive && !transition) {
                normal.visible=zoom.visible=false;
                lastZoom=fps;
                return;
            }
            if (lastActive!=selected || (selected && lastZoom!=fps)) {
                switching = selected && lastActive;
                transition = now;
                lastZoom = fps;
                lastActive = selected;
            }
            var dt:int = now-transition;
            var u:Number = 1-Math.pow(1-XIVisual.fraction(dt/150),3);
            var leave:Number = XIVisual.fraction((u-.35)/.65);
            var s:Number = selected ? (u<.65 ? u*1.15/.65 : 1+.15*(1-u)/.35) :
                (u<.35 ? 1+.15*u/.35 : 1.15*(1-leave));
            icon(lastZoom ? zoom : normal,s,selected ? Math.min(1,u/.65) : 1-leave);
            var old:Bitmap = lastZoom ? normal : zoom;
            if (switching && dt<200) {
                var v:Number = 1-Math.pow(1-XIVisual.fraction(dt/200),3);
                var peak:Number = lastZoom ? .65 : .9;
                var end:Number = lastZoom ? 2 : .5;
                var fade:Number = XIVisual.fraction((v-peak)/(1-peak));
                icon(old, v<peak ? 1+(end-1)*v/peak : end*(1-fade),1-fade);
            } else old.visible=false;
            if (!selected && dt>=150) transition=0;
        }

        public function update(fps:Boolean, selected:Boolean, level:Number, destination:Number,
                               warn:Number, blink:Number, active:Boolean, age:int):void {
            if (burst) {
                fireMode(fps,selected);
                return;
            }
            var now:int = getTimer();
            // The white sector grows first. The coloured one follows after
            // that 350 ms tween. Decreases turn white immediately and fade.
            if (active) { level=destination=1; warn=0; }
            if (colorEnd!=destination) {
                if (colored<0 || active || destination<colorEnd) colored=destination;
                colorStart = colored;
                colorEnd = destination;
                colorAt = now;
            }
            var u:Number = XIVisual.fraction((now-colorAt-350)/350);
            colored = colorStart+(colorEnd-colorStart)*u*u;
            var bright:Boolean = active || destination>=1;
            if (bright!=wasBright) {
                light.transform.colorTransform = bright ? green : orange;
                wasBright = bright;
            }
            light.alpha = !active && destination>=1 ? .5 : 1;
            if (colored!=last) {
                // GFx treats an empty shape as *no* mask. Hide its bitmap
                // explicitly or it covers the entire track between events.
                light.visible = colored>0;
                sector(arc,0,colored);
                last = colored;
            }
            if (Math.abs(colored-level)>.00001) warn=0;
            var a:Number = warn>0 ? Math.max(0,level-warn) : colored;
            var b:Number = level;
            if (from!=a || to!=b) {
                head.visible = b-a>.00001;
                sector(tip,a,b);
                from = a;
                to = b;
            }
            head.alpha = warn>0 ? blink : 1;
            pulse(flash1,age);
            pulse(flash2,age-250);
        }
    }
}

