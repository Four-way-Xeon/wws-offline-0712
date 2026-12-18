package {
    import flash.display.Sprite;
    import flash.text.TextField;
    import flash.text.TextFormat;

    // Keep all coordinates in the same logical pixels as the weapons panel.
    // The battle tooltip uses the opaque high-contrast palette in 15.11.
    public final class XITip extends Sprite {
        public var naturalHeight:int = 1;
        private var content:Sprite;
        private var current:String = "";
        private var offset:int;

        public function XITip() {
            super();
            mouseEnabled = mouseChildren = visible = false;
        }
        private function label(tx:String,x0:int,y0:int,w:int,fontSize:int=15,
                               col:uint=0xffffff,bold:Boolean=false,right:Boolean=false,
                               opacity:Number=1):TextField {
            var field:TextField = new TextField();
            var format:TextFormat = new TextFormat("$WWSDefaultFont",fontSize,col,bold);
            format.align = right ? "right" : "left";
            format.leading = -2;
            field.defaultTextFormat = format;
            field.alpha = opacity;
            // GFx adds its own two-pixel TextField inset on both sides.
            field.x = x0-2;
            field.y = y0-4;
            field.width = w+4;
            field.height = fontSize+10;
            field.mouseEnabled = field.selectable = false;
            field.text = tx;
            content.addChild(field);
            return field;
        }
        private function band(y0:int,h:int,c:uint,a:Number):void {
            content.graphics.beginFill(c,a);
            content.graphics.drawRect(1,y0,338,h);
            content.graphics.endFill();
        }
        private function divide():void {
            band(offset,1,0,38/255);
            band(offset+1,1,0xffffff,26/255);
            offset += 2;
        }
        private function paragraph(text:String, alpha:Number):void {
            var body:TextField = label(text,16,offset,308,15,0xffffff,false,false,alpha);
            body.multiline = body.wordWrap = true;
            body.height = Math.max(22,body.textHeight+8);
            offset += Math.max(17,Math.ceil(body.textHeight));
        }
        private function section(title:String, desc:String=""):void {
            offset += 12;
            label(title,16,offset,308,15,0xffffff,true);
            offset += 17;
            if (desc) {
                offset += 8;
                paragraph(desc,1);
            }
            offset += 12;
            divide();
        }
        private function rows(items:Array):void {
            var start:int = offset;
            offset += 12;
            for each (var row:Array in items) {
                var color:uint = row[2]>0 ? 0x4ce8aa : row[2]<0 ? 0xff5252 : 0xffffff;
                var name:TextField = label(row[0],16,offset,222,15,0xffffff,false,false,.8);
                name.multiline = name.wordWrap = true;
                name.height = Math.max(23,name.textHeight+7);
                label(row[1],244,offset,80,15,color,false,true);
                offset += Math.max(16,Math.ceil(name.textHeight)-1)+12;
            }
            // Sprite.graphics draws below the labels, like INNER_PANEL_BACKGROUND.
            band(start,offset-start,0,.2);
        }
        public function present(key:XISlot, data:Array, info:Object):void {
            var code:String = key.iconName + "|" + data[13];
            if (code==current) return;
            current=code;
            if (content) removeChild(content);
            content = new Sprite();
            addChild(content);
            var details:Object = info.tip;
            if (key.keyName.charCodeAt(0)==71) {
                details = {title:"切换鱼雷类型",category:"替代弹种",
                           desc:"更换后将重新装填。",items:[
                               ["当前类型",info.switchNames[int(data[12])],0],
                               ["射程",String(data[13])+" 公里",0]]};
            }
            XIVisual.image(content,key.iconName,16,12);
            label(details.title,88,18,236,19,0xffffff,true);
            label(details.category,88,47,236,15,0xffffff,false,false,.75);
            offset = 84;
            divide();
            if (details.gains) {
                section(details.effects);
                rows(details.items);
                divide();
                section(details.activation,details.gainText);
                rows(details.gains);
                divide();
                section(details.deactivation,details.lossText);
                rows(details.decay);
            } else {
                offset += 12;
                paragraph(details.desc,.9);
                offset += 12;
                divide();
                rows(details.items);
            }
            naturalHeight = offset+1;
            graphics.clear();
            graphics.beginFill(0xffffff,59/255);
            graphics.drawRect(0,0,340,naturalHeight);
            graphics.endFill();
            graphics.beginFill(0x293e44,1);
            graphics.drawRect(1,1,338,naturalHeight-2);
            graphics.endFill();
        }
    }
}
