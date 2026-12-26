"""Verify hit protection for each boss projectile without a GUI."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dark_ruins_rpg import DarkRuins2D
from game_models import Enemy, Projectile
from boss_attacks import create_fan, create_lance, create_ring, create_spiral, create_wave


class ProjectileInvincibilityTests(unittest.TestCase):
    def make_game(self, style):
        game = DarkRuins2D.__new__(DarkRuins2D)
        game.px = game.py = 0
        game.hp = 100
        game.player_shield = 0
        game.dodge_time = game.hurt_invincible = game.hit_stop_time = 0
        game.dodge_cd = 0
        game.has_ally = False
        game.allies = set()
        game.armor_bonus = 0
        game.skill = "blade"
        game._inside_boss_arena = Mock(return_value=True)
        game._line_blocked = Mock(return_value=False)
        for name in ("_start_screen_shake", "_play_sound", "_knockback_player", "_say", "_spawn_visual_effect"):
            setattr(game, name, Mock())
        game.projectiles = [
            Projectile(0, 0, 0, 0, 10, boss_attack=True, style=style)
            for _ in range(2)
        ]
        return game

    def test_normal_guard_reduces_damage_by_forty_percent(self):
        game = self.make_game("normal")
        game.guard_time = 0.2
        game._damage_player(50, "melee")
        self.assertEqual(game.hp, 70)
        game._say.assert_not_called()

    def test_perfect_guard_staggers_shooter_and_flashes_once(self):
        game = self.make_game("spiral")
        game.guard_time = 0.05
        game.perfect_guard = False
        boss = Enemy("boss", 100, 0, 100, 10, 50, 20, "red", boss=True)
        for pattern in (create_fan, create_lance, create_ring, create_spiral, create_wave):
            shots = pattern(boss, 0, 0)
            self.assertTrue(all(shot.attacker is boss for shot in shots))
        boss.windup = 0.2
        boss.pending_attack = "boss_spiral"
        for shot in game.projectiles:
            shot.attacker = boss
        game._update_projectiles(0)
        self.assertEqual(game.hp, 100)
        self.assertEqual(boss.stagger_time, 1.0)
        self.assertEqual(boss.windup, 0)
        self.assertEqual(boss.pending_attack, "")
        game._spawn_visual_effect.assert_called_once()
        game._say.assert_not_called()
        self.assertGreater(game.guard_effect_time, 0)
        game._release_guard()
        self.assertEqual(game.guard_cd, 0)

    def test_only_lance_and_spiral_allow_consecutive_hits(self):
        for style in ("lance", "spiral", "fan", "ring", "wave", "normal"):
            with self.subTest(style=style):
                game = self.make_game(style)
                game._update_projectiles(0)
                unprotected = style in {"lance", "spiral"}
                self.assertEqual(game.hp, 80 if unprotected else 90)
                game._say.assert_not_called()
                self.assertEqual(game.hurt_invincible, 0 if unprotected else 0.55)

    def test_dodge_and_existing_hit_protection_are_preserved(self):
        for style in ("lance", "spiral"):
            for timer in ("dodge_time", "hurt_invincible"):
                with self.subTest(style=style, timer=timer):
                    game = self.make_game(style)
                    setattr(game, timer, 0.2)
                    game._update_projectiles(0)
                    self.assertEqual(game.hp, 100)
                    self.assertEqual(getattr(game, timer), 0.2)

    def test_melee_keeps_default_hit_protection(self):
        game = self.make_game("normal")
        game._damage_player(10, "melee")
        game._damage_player(10, "melee")
        self.assertEqual(game.hp, 90)
        self.assertEqual(game.hurt_invincible, 0.55)


if __name__ == "__main__":
    unittest.main()
