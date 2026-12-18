package {
    import flash.display.Bitmap;
    import flash.display.DisplayObjectContainer;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.text.TextFormat;
    import flash.text.TextFormatAlign;

    public final class XIVisual {
        public static function image(host:DisplayObjectContainer, key:String, x:int=0, y:int=0):Bitmap {
            var type:Class = XIArtwork[key] as Class;
            var art:Bitmap = new type() as Bitmap;
            art.x = x;
            art.y = y;
            art.smoothing = true;
            host.addChild(art);
            return art;
        }

        public static function label(host:DisplayObjectContainer, x:int, y:int, w:int, size:int,
                                     color:uint=0xffffff, shadow:Boolean=true, bold:Boolean=true):TextField {
            var field:TextField = new TextField();
            var style:TextFormat = new TextFormat("$WWSDefaultFont",size,color,bold);
            style.align = TextFormatAlign.CENTER;
            field.defaultTextFormat = style;
            field.mouseEnabled = field.selectable = field.multiline = false;
            field.width = w;
            field.height = size+10;
            field.x = x;
            field.y = y;
            if (shadow) field.filters = [new DropShadowFilter(1,90,0x000000,1,3,3,3)];
            host.addChild(field);
            return field;
        }

        public static function fraction(v:Number):Number {
            return Math.max(0,Math.min(1,v));
        }
        public static function time(value:int):String {
            if (value<60) return String(value);
            return int(value/60)+":"+(value%60<10?"0":"")+int(value%60);
        }
        public static function bounce(t:Number):Number {
            t=fraction(t);
            if (t<1/2.75) return 7.5625*t*t;
            if (t<2/2.75) { t-=1.5/2.75; return 7.5625*t*t+.75; }
            if (t<2.5/2.75) { t-=2.25/2.75; return 7.5625*t*t+.9375; }
            t-=2.625/2.75;
            return 7.5625*t*t+.984375;
        }
    }
}

