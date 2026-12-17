import unittest
from unittest.mock import Mock, patch

from personal_assistant.tools import computer_control as cc


class ComputerControlTests(unittest.TestCase):
    def test_coordinate_validation_blocks_out_of_screen_and_bool(self):
        with self.assertRaises(ValueError):
            cc._coordinate(-1, 100, "x")
        with self.assertRaises(ValueError):
            cc._coordinate(100, 100, "x")
        with self.assertRaises(ValueError):
            cc._coordinate(True, 100, "x")

    def test_click_validates_button_and_click_count_before_backend(self):
        with self.assertRaises(ValueError):
            cc.click(10, 10, button="middle-mouse")
        with self.assertRaises(ValueError):
            cc.click(10, 10, clicks=3)

    def test_text_is_bounded(self):
        with self.assertRaises(ValueError):
            cc.type_text("")
        with self.assertRaises(ValueError):
            cc.type_text("x" * 2001)

    def test_hotkey_is_allowlisted(self):
        with self.assertRaises(ValueError):
            cc.hotkey(["ctrl", "alt", "delete"])

    def test_press_key_is_allowlisted(self):
        with self.assertRaises(ValueError):
            cc.press_key("delete_everything")

    def test_move_pointer_checks_screen_bounds(self):
        fake = Mock()
        fake.size.return_value = (800, 600)
        with patch.object(cc, "_backend", return_value=fake):
            result = cc.move_pointer(200, 100)
        self.assertEqual(result, {"moved": True, "x": 200, "y": 100})
        fake.moveTo.assert_called_once_with(200, 100, duration=0.15)


if __name__ == "__main__":
    unittest.main()
