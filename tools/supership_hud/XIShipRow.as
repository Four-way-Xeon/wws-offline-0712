package {
    import flash.display.DisplayObject;
    import flash.display.DisplayObjectContainer;
    import flash.display.Bitmap;
    import flash.display.MovieClip;
    import flash.events.Event;
    import flash.geom.Point;
    import flash.geom.Rectangle;

    // A battle_elements.xml layout element. It only positions the existing
    // stock buttons. Their commands, tooltips, input and timers remain native.
    public dynamic class XIShipRow extends MovieClip {
        private var panel:Object;
        private var identity:Object;
        private var spec:Object;
        private var sizeX:int, sizeY:int;
        private var previousX:int, previousY:int;
        private var changed:Boolean = true;
        private var waitFrames:int;
        private var icons:Array = [];

        public function XIShipRow() {
            super();
            mouseEnabled = mouseChildren = false;
            addEventListener(Event.ADDED_TO_STAGE, attach);
            addEventListener(Event.REMOVED_FROM_STAGE, detach);
        }
        private function attach(e:Event):void {
            if (e.target!=this) return;
            addEventListener(Event.ENTER_FRAME, update);
        }
        private function detach(e:Event):void {
            if (e.target!=this) return;
            removeEventListener(Event.ENTER_FRAME, update);
            if (panel) panel.removeEventListener(Event.RESIZE, resize);
            panel = identity = spec = null;
            icons.length = 0;
            waitFrames = 0;
        }
        private function resize(e:Event):void { changed = true; }
        private function clip(key:String):Object {
            var window:DisplayObjectContainer = parent ? parent.parent : null;
            if (!window) return null;
            var wrapper:DisplayObjectContainer = window.getChildByName(key) as DisplayObjectContainer;
            return wrapper && wrapper.numChildren>0 ? wrapper.getChildAt(0) : null;
        }
        private function update(e:Event):void {
            if (!stage) return;
            if (!spec) {
                if (++waitFrames > 900) {
                    removeEventListener(Event.ENTER_FRAME, update);
                    return;
                }
                identity = clip("shipStateBars");
                if (!identity || !("ship_name" in identity) || !identity.ship_name) return;
                var title:String = String(identity.ship_name.text).replace(/\s/g,"");
                if (!title) return;
                var code:String = XIProfiles.titles[title];
                if (!code) {
                    if (waitFrames>=60) removeEventListener(Event.ENTER_FRAME, update);
                    return;
                }
                panel = clip("weaponsPanel");
                if (!panel || !("artilleryPanel" in panel) || !panel.size || panel.size.width<10) return;
                spec = XIProfiles.ships[code];
                panel.addEventListener(Event.RESIZE, resize);
                changed = true;
            }
            if (!panel || !panel.stage || !panel.visible) return;
            for each (var pair:Object in icons) {
                pair.normal.visible = pair.item.enabled;
                pair.disabled.visible = !pair.item.enabled;
                // The legacy button changes timeline frame when 1/2/3 are
                // selected. That can recreate its original glyph and image.
                hideStockArt(pair.item);
            }
            var base:Point = panel.localToGlobal(new Point());
            var x0:int = Math.round(base.x);
            var y0:int = Math.round(base.y);
            if (!changed && sizeX==stage.stageWidth && sizeY==stage.stageHeight &&
                 previousX==x0 && previousY==y0) return;
            sizeX = stage.stageWidth;
            sizeY = stage.stageHeight;
            var grid:XILayout = new XILayout(spec, sizeX, sizeY);
            var a:Object = panel.artilleryPanel;
            var t:Object = panel.torpedoPanel;
            var c:Object = panel.consumesPanel;
            if (!a || !c || a.parent!=panel || c.parent!=panel || !a.dataProvider.length ||
                !c.dataProvider.length || (spec.tubes && (!t || t.parent!=panel || !t.dataProvider.length))) return;
            position(a, grid.start, grid.top, false);
            if (spec.tubes) position(t, grid.option, grid.top, true);
            position(c, grid.consumables, grid.top, false);
            previousX = x0;
            previousY = y0;
            changed = false;
        }
        private function hideStockArt(item:Object):void {
            if (item.shell_type) item.shell_type.visible = false;
            if (item.background) item.background.visible = false;
            if (item.mLabelIndex) item.mLabelIndex.visible = false;
        }
        private function decorate(item:Object):void {
            if (!("ammoType" in item) || !item.shell_type || item.shell_type.parent!=item) return;
            var kind:String = String(item.ammoType).toUpperCase();
            if (kind!="HE" && kind!="AP") return;
            for each (var old:Object in icons) if(old.item==item) return;
            // The old HE/AP letters occupy the modern burst indicator's corner.
            // Use the icon-only variants, underneath the native timers and FX.
            var at:int = item.getChildIndex(item.shell_type);
            var normal:Bitmap = XIVisual.image(item as DisplayObjectContainer,"Ammo"+kind,-30,-60);
            var disabled:Bitmap = XIVisual.image(item as DisplayObjectContainer,"Ammo"+kind+"Disabled",-30,-60);
            item.setChildIndex(normal,at);
            item.setChildIndex(disabled,at);
            normal.visible = item.enabled;
            disabled.visible = !item.enabled;
            hideStockArt(item);
            icons.push({item:item,normal:normal,disabled:disabled});
        }
        private function hotkey(item:Object):void {
            if (!("hotkey" in item) || !item.hotkey || !item.hotkey.visible) return;
            var key:DisplayObject = item.hotkey;
            if (!key.parent) return;
            var bounds:Rectangle = key.getBounds(item as DisplayObject);
            if (bounds.height<=0 || bounds.height>35) return;
            // Retain the player's native key binding and activation animation.
            key.scaleX = key.scaleY = 1.23;
            bounds = key.getBounds(item as DisplayObject);
            key.y += 10 - (bounds.y + bounds.height*.5);
            key.x -= bounds.x + bounds.width*.5;
        }
        private function position(bank:Object, left:Number, top:Number, hasAngle:Boolean):void {
            var local:Point = panel.globalToLocal(new Point(left, top + XILayout.SIZE));
            // The stock UI increases its scale in 1080p. Invert that
            // transform for this bank only, so its native buttons and the
            // progress overlays both use the same logical 60-pixel square.
            var far:Point = panel.globalToLocal(new Point(left+XILayout.SIZE,top));
            bank.scaleX = (far.x-local.x)/XILayout.SIZE;
            bank.scaleY = (local.y-far.y)/XILayout.SIZE;
            bank.x = local.x;
            bank.y = local.y - bank.size.height*bank.scaleY;
            var i:int = 0;
            for each (var item:Object in bank.dataProvider) {
                if (hasAngle) item.x = i==0 ? 10 : XILayout.OPTION + 30;
                else item.x = 30 + XILayout.STEP * i;
                if (bank==panel.artilleryPanel) decorate(item);
                if (!hasAngle || i>0) hotkey(item);
                ++i;
            }
        }
    }
}
