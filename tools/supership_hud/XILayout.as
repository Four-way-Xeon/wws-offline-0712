package {
    // Both the 1219756 battle layer and ModsAPI use the same logical grid.
    // Dimensions come from the supplied pc/battle/weapons_panel definitions.
    public final class XILayout {
        public static const SIZE:int = 60;
        public static const EFFECT:int = 68;
        public static const STEP:int = 65;
        public static const OPTION:int = 23;
        public var start:int;
        public var option:int;
        public var skill:int;
        public var fire:int;
        public var consumables:int;
        public var top:int;
        public var width:int;

        public function XILayout(info:Object, w:int, h:int) {
            var gap:int = h>=900 ? 15 : 5;
            var toAmmoEnd:int = info.art * STEP - 5;
            var toAngle:int = toAmmoEnd + gap;
            var toSkill:int = toAngle + (info.tubes ? OPTION + SIZE + gap : 0);
            var toConsumable:int = toSkill + info.keys.length * STEP - 5
                + (info.rage ? 15 : gap);
            width = toConsumable + info.consumables * STEP - 5;
            start = Math.round((w - width) * .5);
            option = start + toAngle;
            skill = start + toSkill;
            fire = skill + (info.alternate ? STEP : 0);
            consumables = start + toConsumable;
            top = h - SIZE - 20;
        }
    }
}
