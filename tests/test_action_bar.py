"""The local arcade session must agree with the 1219756 button state."""
from test_arena_duel import ArenaCodec, Duel, scene, cell, SHIMAKAZE
import unittest


class SlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = ArenaCodec()

    def setUp(self):
        self.d = Duel(self.w,*scene(4179507152))
        self.d.cursor[2] = (1.,0.,0.)
        self.d.handle(29,cell('HH',1,0))

    def test_single_click_is_not_an_entire_group(self):
        d = self.d
        for click in range(5):
            d.clock = click * 2.
            self.assertTrue(d.handle(40,cell('IB',2,0)))
            self.assertEqual(d.shots['ship'],click+1)
            self.assertEqual(d.tube_spent,[0,(click+1)%5])
            self.assertFalse(d.handle(40,cell('IB',2,0)))
        self.assertEqual(d.tube_ready,[0.,8.+d.torp_reload])

    def test_mode_change_uses_remaining_items_only(self):
        d = self.d
        self.assertTrue(d.handle(40,cell('IB',1,0)))
        d.clock = 3.
        d.handle(29,cell('HH',1,1))
        self.assertTrue(d.handle(40,cell('IB',1,0)))
        self.assertEqual(d.shots['ship'],5)
        self.assertEqual(d.tube_spent,[0,0])
        self.assertTrue(d.handle(40,cell('IB',2,0)))
        self.assertEqual(d.shots['ship'],10)

    def test_manual_reset_changes_the_partial_group_only(self):
        d = self.d
        self.assertFalse(d.handle(17,cell()))
        d.handle(40,cell('IB',2,0))
        d.clock = 4.
        self.assertTrue(d.handle(17,cell()))
        self.assertFalse(d.handle(17,cell()))
        self.assertEqual(d.tube_ready,[0.,4.+d.torp_reload])
        self.assertEqual(d.tube_spent,[0,0])
        self.assertEqual(d.shots['ship'],1)

    def test_regular_selector_keeps_the_group_intact(self):
        d = Duel(self.w,*scene(SHIMAKAZE))
        d.cursor[2] = (1.,0.,0.)
        d.handle(29,cell('HH',1,0))
        self.assertTrue(d.handle(40,cell('IB',1,0)))
        self.assertEqual(d.shots['ship'],5)
        self.assertEqual(d.tube_ready,[d.torp_reload,0.,0.])

    def test_native_unready_slots_remain_idle(self):
        d = self.d
        d.cursor[0] = d.bot.position
        d.handle(29,cell('HH',0x0712,0))
        self.assertFalse(d.handle(15,cell()))
        d.handle(29,cell('HH',0x0712,0xfffa))
        self.assertTrue(d.handle(15,cell()))
        self.assertEqual(d.gun_ready,[0.,d.reload,0.])
        self.assertFalse(d.handle(14,cell()))
        d.handle(29,cell('HH',0x0712,4))
        self.assertTrue(d.click())
        self.assertEqual(d.gun_ready,[0.,d.reload,d.reload])

    def test_moving_the_camera_with_a_click_invalidates_stale_green_marks(self):
        d = self.d
        d.cursor[0] = d.bot.position
        d.handle(29,cell('HH',0x0714,3))
        self.assertFalse(d.handle(14,cell()))
        self.assertIsNotNone(d.slot_pending)
        d.handle(16,cell())
        self.assertFalse(d.handle(29,cell('HH',0x0713,4)))
        self.assertEqual(d.gun_ready,[0.]*3)
        d.handle(29,cell('HH',0x0714,6))
        d.handle(15,cell())
        self.assertTrue(d.handle(29,cell('HH',0x0713,3)))
        self.assertEqual(d.gun_ready,[0.,d.reload,0.])
        self.assertFalse(d.handle(29,cell('HH',0x0713,7)))
        self.assertEqual(d.gun_ready,[0.,d.reload,0.])

    def test_selection_and_stale_events_cancel_pending_click(self):
        d = self.d
        d.cursor[0] = d.bot.position
        d.handle(29,cell('HH',0x0714,3))
        d.handle(15,cell())
        d.clock = 1.
        self.assertFalse(d.handle(29,cell('HH',0x0713,3)))
        d.handle(29,cell('HH',0x0714,3))
        d.handle(15,cell())
        d.handle(30,cell('I',2))
        self.assertFalse(d.handle(29,cell('HH',0x0713,3)))
        self.assertFalse(d.handle(15,cell()))
        self.assertEqual(d.gun_ready,[0.]*3)
