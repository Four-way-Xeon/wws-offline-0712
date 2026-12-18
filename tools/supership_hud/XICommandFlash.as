package {
    import flash.display.Bitmap;
    import flash.display.BlendMode;
    import flash.display.Sprite;

    // The 15.11 effect is owned by the player. Its four emitters have
    // independent offsets and time keys. Never intercept clicks.
    public final class XICommandFlash extends Sprite {
        private var sides:Array = [];
        private var start:int = -1;

        public function XICommandFlash() {
            mouseEnabled = mouseChildren = false;
            visible = false;
            for each (var spec:Object in XIProfiles.edges) {
                var art:Bitmap = XIVisual.image(this,"EdgeGlow");
                art.blendMode = BlendMode.ADD;
                sides.push({image:art,data:spec});
            }
        }

        public function layout(w:int,h:int):void {
            for each (var side:Object in sides) {
                var b:Bitmap = side.image;
                var o:Array = side.data.offset;
                // The emitters sit just outside the viewport. Keep their
                // short side relative to the viewport, even on ultrawide.
                b.width = Math.round(w*(o[0] ? 2*side.data.size : 2));
                b.height = Math.round(h*(o[1] ? 2*side.data.size : 2));
                b.x = Math.round((w*(1+Number(o[0]))-b.width)*.5);
                b.y = Math.round((h*(1-Number(o[1]))-b.height)*.5);
            }
        }

        public function play(now:int):void {
            start = now;
        }

        public function reset():void {
            start = -1;
            visible = false;
        }

        public function render(now:int):void {
            if (start<0) return;
            var t:int = now-start;
            var live:Boolean = false;
            for each (var side:Object in sides) {
                var k:Array = side.data.curve;
                var peak:int = int(k[1][0]);
                var end:int = int(k[2][0]);
                var b:Bitmap = side.image;
                b.visible = t>=0 && t<end;
                if (b.visible) {
                    live = true;
                    b.alpha = Number(k[1][1])*(t<peak ? t/peak : (end-t)/(end-peak));
                }
            }
            visible = live;
            if (!live) start = -1;
        }
    }
}
