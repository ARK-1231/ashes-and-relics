"""Input timing regressions; no display or sound device required."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dark_ruins_rpg import DarkRuins2D
from game_options import GameOptions
from game_models import Enemy, PLAYER_ATTACK_COOLDOWN


class InputResponseTests(unittest.TestCase):
    def setUp(self):
        self.game = DarkRuins2D.__new__(DarkRuins2D)
        self.game.options = GameOptions()
        self.game.ui_mode = "playing"
        self.game.game_over = False
        self.game.keys = set()
        self.game.ally_shield_cd = 0.0
        self.game.attack_cd = self.game.attack_flash = 0.0
        self.game.enemies = []
        self.game.facing = (0, -1)
        self.game.attack_direction = self.game.facing
        self.game._play_sound = Mock()
        self.game._update_player_movement = Mock()
        self.game._aim_at_cursor = Mock()

    def test_right_button_guard_requires_shield_and_respects_cooldown(self):
        game = self.game
        game.equipment = {"sword"}
        game.guard_cd = game.dodge_time = 0
        event = SimpleNamespace(x=0, y=0)
        game._mouse_guard(event)
        self.assertFalse(game._guarding())
        game.equipment.add("shield")
        game._key_down(SimpleNamespace(keysym="r"))
        self.assertFalse(game._guarding())
        game._mouse_guard(event)
        self.assertTrue(game._guarding())
        game._mouse_attack(event)
        game._play_sound.assert_not_called()
        game._release_guard(event)
        self.assertEqual(game.guard_cd, 4)
        game._mouse_guard(event)
        self.assertFalse(game._guarding())
        game._update_player_input(4)
        game._mouse_guard(event)
        self.assertTrue(game._guarding())
        game._clear_input()
        self.assertFalse(game._guarding())

    def test_keyboard_cannot_start_or_buffer_normal_attacks(self):
        game = self.game
        for key in ("f", "Return"):
            for cooldown in (0, 0.05):
                game.attack_cd = cooldown
                game._key_down(SimpleNamespace(keysym=key))
                game._update_player_input(0.1)
                game._key_up(SimpleNamespace(keysym=key))
                game._play_sound.assert_not_called()

    def test_holding_left_button_repeats_until_release(self):
        game = self.game
        game._aim_with_mouse = Mock()
        event = SimpleNamespace(x=0, y=0)
        game._mouse_attack(event)
        self.assertEqual(game._play_sound.call_count, 1)
        game._update_player_input(PLAYER_ATTACK_COOLDOWN)
        self.assertEqual(game._play_sound.call_count, 2)
        game._release_mouse_attack(event)
        game._update_player_input(PLAYER_ATTACK_COOLDOWN)
        self.assertEqual(game._play_sound.call_count, 2)

    def test_hit_stop_keeps_attack_and_movement_responsive(self):
        game = self.game
        game.keys = {"mouse_left", "d"}
        game.attack_cd = 0.01
        game.hit_stop_time = 0.045
        game.last_time = 1.0
        game.root = Mock()
        game._update_boss_gate = Mock()
        game._update_effects = Mock()
        game._draw = Mock()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=1.02):
            game._loop()
        self.assertEqual(game._play_sound.call_count, 1)
        game._update_player_movement.assert_called_once()
        self.assertEqual(game.attack_cd, PLAYER_ATTACK_COOLDOWN)

    def test_slow_frame_consumes_all_elapsed_time_in_safe_steps(self):
        game = self.game
        game.last_time = 1.0
        game.hit_stop_time = 0
        game.root = Mock()
        game._update = Mock()
        game._update_effects = Mock()
        game._draw = Mock()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=1.12):
            game._loop()
        durations = [call.args[0] for call in game._update.call_args_list]
        self.assertAlmostEqual(sum(durations), 0.12)
        self.assertTrue(all(0 < dt <= 0.025 for dt in durations))
        game._draw.assert_called_once()

    def test_slow_frame_advances_attack_cooldown_in_real_time(self):
        game = self.game
        game.last_time = 1.0
        game.hit_stop_time = 0.5
        game.attack_cd = 0.5
        game.root = Mock()
        game._update_boss_gate = Mock()
        game._update_effects = Mock()
        game._draw = Mock()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=1.12):
            game._loop()
        self.assertAlmostEqual(game.attack_cd, 0.38)

    def test_resume_after_sleep_pauses_without_catch_up(self):
        game = self.game
        game.last_time = 1.0
        game.hit_stop_time = 0
        game.keys = {"d", "mouse_left"}
        game.attack_input_until = game.dodge_input_until = 1000
        game.root = Mock()
        game._update = Mock()
        game._update_effects = Mock()
        game._draw = Mock()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=601.0):
            game._loop()
        game._update.assert_not_called()
        self.assertEqual(game.ui_mode, "paused")
        self.assertEqual(game.keys, set())
        self.assertEqual(game.attack_input_until, 0)
        self.assertEqual(game.dodge_input_until, 0)
        self.assertEqual(game.last_time, 601)
        game._update_effects.assert_called_once_with(0)
        game.root.after.assert_called_once()

    def test_quick_click_during_cooldown_is_buffered_once(self):
        game = self.game
        game.attack_cd = 0.04
        game._aim_with_mouse = Mock()
        event = SimpleNamespace(x=0, y=0)
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10):
            game._mouse_attack(event)
            game._release_mouse_attack(event)
            game._update_player_input(0.05)
            self.assertEqual(game._play_sound.call_count, 1)
            game._update_player_input(PLAYER_ATTACK_COOLDOWN)
            self.assertEqual(game._play_sound.call_count, 1)

    def test_old_attack_input_expires(self):
        game = self.game
        game.attack_cd = 0.5
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10):
            game._attack()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10.2):
            game._update_player_input(0.5)
        game._play_sound.assert_not_called()

    def test_short_dodge_tap_survives_key_release(self):
        game = self.game
        game._update_player_movement = DarkRuins2D._update_player_movement.__get__(game)
        game.dodge_time = game.dodge_cd = 0
        game.px = game.py = 1000
        game.canvas = Mock()
        game.canvas.winfo_width.return_value = 1280
        game.canvas.winfo_height.return_value = 720
        game.canvas.winfo_pointerx.return_value = 900
        game.canvas.winfo_pointery.return_value = 360
        game.canvas.winfo_rootx.return_value = 0
        game.canvas.winfo_rooty.return_value = 0
        game._move_player = Mock()
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10):
            game._key_down(SimpleNamespace(keysym="space"))
            game._key_up(SimpleNamespace(keysym="space"))
            game._update_player_input(1 / 60)
        self.assertGreater(game.dodge_time, 0)
        game._move_player.assert_called_once()
        self.assertEqual(game.dodge_input_until, 0)

    def test_focus_loss_clears_buffered_actions(self):
        game = self.game
        game.keys = {"mouse_left", "space"}
        game.attack_input_until = game.dodge_input_until = 10
        game._clear_input()
        self.assertEqual(game.keys, set())
        self.assertEqual(game.attack_input_until, 0)
        self.assertEqual(game.dodge_input_until, 0)

    def test_attack_hits_all_enemies_inside_sector_but_not_through_walls(self):
        game = self.game
        game.px = game.py = 0
        game.facing = (1, 0)
        game.enemies = [Enemy("test", x, y, 100, 10, 45, 10, "red")
                        for x, y in ((30, 0), (70, 25), (90, 0), (-60, 0))]
        inside = game.enemies[:2]
        game._line_blocked = lambda x1, y1, x2, y2, r: x2 == 90
        game._hit_enemy = Mock()
        game._remove_dead = Mock()
        game._attack()
        self.assertEqual([call.args[0] for call in game._hit_enemy.call_args_list], inside)
        game._remove_dead.assert_called_once()

    def test_sector_includes_overlapping_edges(self):
        game = self.game
        game.px = game.py = 0
        game.facing = (1, 0)
        game.attack_direction = game.facing
        for x, y, radius, expected in [
            (0, 0, 10, True), (110, 0, 0, True),
            (119, 0, 10, True), (121, 0, 10, False),
            (40, 75, 10, True), (40, 100, 10, False),
            (-50, 0, 10, False),
        ]:
            with self.subTest(x=x, y=y):
                self.assertEqual(game._in_attack_sector(
                    SimpleNamespace(x=x, y=y, radius=radius)), expected)

    def cursor_game(self):
        game = self.game
        game.px = game.py = 1000
        self.cursor = [900, 360]
        game.canvas = SimpleNamespace(
            winfo_width=lambda: 1280, winfo_height=lambda: 720,
            winfo_rootx=lambda: 100, winfo_rooty=lambda: 200,
            winfo_pointerxy=lambda: (self.cursor[0] + 100, self.cursor[1] + 200),
        )
        game._aim_at_cursor = DarkRuins2D._aim_at_cursor.__get__(game)
        return game

    def test_click_follows_cursor_instead_of_movement(self):
        game = self.cursor_game()
        game.facing = (-1, 0)
        game._mouse_attack(SimpleNamespace(x=900, y=360))
        self.assertEqual(game.attack_direction, (1, 0))

    def test_held_attack_refreshes_cursor_at_each_swing(self):
        game = self.cursor_game()
        game.keys = {"mouse_left"}
        game._update_player_input(0)
        self.assertEqual(game.attack_direction, (1, 0))
        self.cursor[0] = 400
        game._update_player_input(PLAYER_ATTACK_COOLDOWN)
        self.assertEqual(game.attack_direction, (-1, 0))

    def test_cursor_motion_during_swing_does_not_change_hit_direction(self):
        game = self.cursor_game()
        game._attack()
        game._aim_with_mouse(SimpleNamespace(x=400, y=360))
        self.assertEqual(game.facing, (-1, 0))
        self.assertEqual(game.attack_direction, (1, 0))
        self.assertTrue(game._in_attack_sector(SimpleNamespace(x=1080, y=1000, radius=10)))
        self.assertFalse(game._in_attack_sector(SimpleNamespace(x=920, y=1000, radius=10)))

    def test_stationary_cursor_is_recomputed_after_player_moves_at_map_edge(self):
        game = self.cursor_game()
        game.px, game.py = 100, 100
        self.cursor[:] = [200, 100]
        game._attack()
        self.assertEqual(game.attack_direction, (1, 0))
        game.px = 300
        game.attack_cd = 0
        game._attack()
        self.assertEqual(game.attack_direction, (-1, 0))

    def test_cursor_at_player_keeps_finite_direction(self):
        game = self.cursor_game()
        self.cursor[:] = [640, 360]
        game._attack()
        self.assertEqual(game.attack_direction, (0, -1))


if __name__ == "__main__":
    unittest.main()
