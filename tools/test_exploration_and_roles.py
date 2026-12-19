"""Regressions for enemy roles and exploration memory."""
import math
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dark_ruins_rpg import DarkRuins2D
from game_models import AllyBolt, Enemy
from exploration import Exploration


class NewFeaturesTests(unittest.TestCase):
    def test_merged_mask_preserves_unknown_cells_and_caches_geometry(self):
        from exploration import CELL_SIZE
        memory = Exploration()
        size = CELL_SIZE * 5 - 10
        memory.discovered.update({(1, 1), (2, 1), (2, 2), (4, 4)})
        rectangles = memory.unknown_rectangles(size)
        for x in range(5):
            for y in range(5):
                px = min(size-1, x*CELL_SIZE+CELL_SIZE/2)
                py = min(size-1, y*CELL_SIZE+CELL_SIZE/2)
                covered = sum(x1 <= px < x2 and y1 <= py < y2
                              for x1, y1, x2, y2 in rectangles)
                self.assertEqual(covered, int((x, y) not in memory.discovered))
        self.assertIs(rectangles, memory.unknown_rectangles(size))
        memory.discovered.add((0, 0))
        self.assertIsNot(rectangles, memory.unknown_rectangles(size))

    def game(self, keys=()):
        game = DarkRuins2D.__new__(DarkRuins2D)
        game.relics = [SimpleNamespace(key=key, collected=True) for key in keys]
        game.px = game.py = 0
        game.hp, game.max_hp, game.attack, game.skill = 50, 100, 18, "none"
        game.dodge_time = 0
        game._blocked = Mock(return_value=False)
        game._line_blocked = Mock(return_value=False)
        for name in ("_spawn_visual_effect", "_start_screen_shake", "_play_sound", "_say", "_damage_player"):
            setattr(game, name, Mock())
        return game

    def enemy(self, behavior="normal"):
        return Enemy("test", 60, 0, 100, 10, 100, 20, "red", behavior=behavior)

    def test_shield_reduces_front_damage_but_allows_flanking(self):
        game = self.game()
        front = self.enemy("shield")
        front.guard_angle = math.pi
        game._hit_enemy(front)
        back = self.enemy("shield")
        back.guard_angle = 0
        game._hit_enemy(back)
        self.assertEqual(front.hp, 94)
        self.assertEqual(back.hp, 82)

    def test_wide_shield_covers_an_off_center_target_from_the_front(self):
        game = self.game()
        tank, target = self.enemy("shield"), self.enemy()
        tank.x, tank.guard_angle = 90, math.pi
        target.x, target.y = 165, 120
        game.enemies = [tank, target]
        self.assertIsNotNone(game._intercepting_shield(0, 45, target.x, target.y, target))
        self.assertIsNone(game._intercepting_shield(450, 0, 165, 0, target))
        self.assertIsNone(game._intercepting_shield(0, 175, 165, 175, target))

    def test_tank_shield_stops_player_movement_and_knockback(self):
        game = self.game()
        tank = self.enemy("shield")
        tank.x, tank.guard_angle = 200, math.pi
        game.enemies = [tank]
        game._move_player(12, 0)
        self.assertEqual(game.px, 12)
        game._move_player(250, 0)
        stopped_at = game.px
        self.assertGreater(stopped_at, 115)
        self.assertLessEqual(stopped_at, 127)
        game._knockback_player(0, 0, 80)
        self.assertLessEqual(game.px, 127)

        game._move_player(0, 230)
        game._move_player(250, 0)
        self.assertGreater(game.px, tank.x)
        game.px, game.py = stopped_at, 0
        tank.hp = 0
        game._move_player(250, 0)
        self.assertGreater(game.px, tank.x)

    def test_tank_advances_until_the_shield_reaches_the_player(self):
        game = self.game()
        tank = self.enemy("shield")
        tank.x, tank.guard_angle = 200, math.pi
        for _ in range(100):
            game._move_enemy_toward(tank, game.px, game.py, 0.025, slide=True)
        self.assertGreaterEqual(tank.x, 73)
        self.assertLess(tank.x, 76)

    def test_dispel_potion_disables_cover_collision_and_damage_reduction(self):
        game = self.game()
        tank, target = self.enemy("shield"), self.enemy()
        tank.x, tank.guard_angle, target.x = 200, math.pi, 280
        game.enemies = [tank, target]
        game.potions = {"heal": 1, "attack": 0, "dispel": 1}
        game.stage_events = ()
        game.pending_revives = []
        game._move_enemy_toward = Mock()
        game._line_blocked.return_value = True
        self.assertFalse(game._use_dispel_potion())
        self.assertEqual(game.potions["dispel"], 1)
        game._line_blocked.return_value = False

        game._use_potion()
        self.assertEqual(game.potions, {"heal": 1, "attack": 0, "dispel": 0})
        self.assertIsNone(game._intercepting_shield(0, 0, target.x, target.y, target))
        game._move_player(160, 0)
        self.assertAlmostEqual(game.px, 160)
        game._hit_enemy(tank)
        self.assertEqual(tank.hp, 82)

        # Let the timer expire while standing on the now-invisible arc.
        game.px = tank.x - tank.radius - 30
        game._update_enemies(tank.shield_disabled_time)
        self.assertFalse(game._tank_shield_active(tank))
        game.px = 0
        game._update_enemies(tank.shield_disabled_time)
        self.assertTrue(game._tank_shield_active(tank))
        self.assertIsNotNone(game._intercepting_shield(0, 0, target.x, target.y, target))

    def test_one_swing_cannot_hit_behind_a_tank_it_kills(self):
        game = self.game()
        tank, backline = self.enemy("shield"), self.enemy()
        tank.x, tank.hp, tank.guard_angle = 60, 1, math.pi
        backline.x = 112
        game.enemies = [tank, backline]
        game.stage_events = ()
        game.skill, game.weapon = "chalice", "axe"
        game.facing, game.attack_cd, game.game_over = (1, 0), 0, False
        game._aim_at_cursor = Mock()
        game._attack()
        self.assertEqual(game.enemies, [backline])
        self.assertEqual(backline.hp, 100)
        self.assertEqual(game.hp, 55)

    def test_shield_intercepts_ally_bolts_before_they_can_hit(self):
        game = self.game()
        tank, target = self.enemy("shield"), self.enemy()
        tank.x, tank.guard_angle = 60, math.pi
        target.x = 130
        game.enemies = [tank, target]
        for source_x, expected_hp in ((0, 100), (180, 90)):
            game.ally_bolts = [AllyBolt(source_x, 0, target, 10)]
            game._update_ally_bolts(0.4)
            self.assertEqual(target.hp, expected_hp)
            self.assertEqual(game.ally_bolts, [])

    def test_relic_healing_depends_on_hit_damage_or_defeat(self):
        for skill, enemy_hp, shield, expected_hp in (
            ("dark", 100, 40, 50),
            ("dark", 100, 0, 55),
            ("dark", 2, 0, 51),
            ("chalice", 100, 40, 55),
            ("dew", 100, 0, 50),
            ("dew", 18, 0, 68),
        ):
            with self.subTest(skill=skill, enemy_hp=enemy_hp, shield=shield):
                game, enemy = self.game(), self.enemy()
                game.skill, enemy.hp, enemy.shield = skill, enemy_hp, shield
                game._hit_enemy(enemy)
                self.assertEqual(game.hp, expected_hp)

    def test_relic_damage_and_knockback_respect_enemy_traits(self):
        for skill, hp, boss, expected_hp, expected_x in (
            ("lantern", 100, True, 74, 72),
            ("gauntlet", 100, False, 60, 106),
            ("gauntlet", 100, True, 60, 72),
            ("ember", 51, False, 3, 88),
            ("ember", 50, False, 0, 88),
        ):
            with self.subTest(skill=skill, hp=hp, boss=boss):
                game, enemy = self.game(), self.enemy()
                game.skill, enemy.hp, enemy.boss = skill, hp, boss
                game._hit_enemy(enemy)
                self.assertEqual((enemy.hp, enemy.x), (expected_hp, expected_x))

    def test_healer_cannot_heal_boss_dead_or_through_wall(self):
        game = self.game()
        healer, wounded, dead, boss = (self.enemy(role) for role in ("healer", "normal", "normal", "normal"))
        wounded.hp, dead.hp, boss.hp, boss.boss = 50, 0, 30, True
        game.enemies = [healer, wounded, dead, boss]
        game._line_blocked.return_value = True
        game._update_enemy_ability(healer, 100, 0.016)
        self.assertEqual(wounded.hp, 50)
        game._line_blocked.return_value = False
        game._update_enemy_ability(healer, 100, 0.016)
        self.assertEqual(wounded.hp, 65)
        self.assertEqual((dead.hp, boss.hp), (0, 30))
        self.assertEqual(healer.ability_cd, 5)

    def test_charge_stops_at_wall_without_tunneling(self):
        game = self.game()
        enemy = self.enemy("charger")
        enemy.x, enemy.charge_time, enemy.charge_dx = 100, 0.5, 1
        game._blocked.side_effect = lambda x, y, r: x >= 115
        game._update_enemy_ability(enemy, 100, 0.05)
        self.assertLess(enemy.x, 115)
        self.assertEqual(enemy.charge_time, 0)
        game._damage_player.assert_not_called()

    def test_squad_advances_on_shared_sight_and_keeps_support_behind(self):
        game = self.game()
        game.py = 300
        game.stage_events = ()
        game.pending_revives = []
        game._separate_enemies = Mock()
        tank, healer, left, charger, ranged = (
            self.enemy(role) for role in ("shield", "healer", "normal", "charger", "normal")
        )
        ranged.ranged, ranged.cooldown = True, 2
        game.enemies = [tank, healer, left, charger, ranged]
        for member, (x, y, flank) in zip(game.enemies, (
            (0, 0, 0), (0, -25, 0), (-70, 0, -1), (70, 0, 1), (50, -35, 1),
        )):
            member.x, member.y, member.squad_flank = x, y, flank
            member.squad_id = 1

        game._line_blocked.return_value = True
        game._update_enemies(0.1)
        self.assertEqual(tank.y, 0)
        game._line_blocked.side_effect = lambda x, *args: x != left.x
        game._update_enemies(0.1)
        self.assertGreater(tank.y, 0)
        self.assertLess(healer.y, -25)
        self.assertLess(ranged.y, -35)
        self.assertLess(left.x, tank.x)
        self.assertEqual(charger.pending_attack, "")

        game._line_blocked.side_effect = None
        game._line_blocked.return_value = False
        tank.y = 100
        game._update_enemies(0.1)
        self.assertEqual(charger.pending_attack, "charge")
        tank.hp = 0
        self.assertIs(game._active_enemy_squads()[1], left)

    def test_squad_healer_only_supports_its_own_squad(self):
        game = self.game()
        healer, ally, outsider = self.enemy("healer"), self.enemy(), self.enemy()
        healer.squad_id = ally.squad_id = 1
        outsider.squad_id = 2
        ally.hp, outsider.hp = 50, 10
        game.enemies = [healer, ally, outsider]
        game._update_enemy_ability(healer, 100, 0.016)
        self.assertEqual((ally.hp, outsider.hp), (65, 10))

    def test_map_remembers_previous_area_and_hides_occluded_cells(self):
        memory = Exploration()
        memory.update(144, 144, 2000, lambda *args: False)
        start = memory.cell(144, 144)
        memory.update(1400, 1400, 2000, lambda *args: False)
        self.assertIn(start, memory.discovered)
        self.assertNotIn(start, memory.visible)
        blocked = Exploration()
        blocked.update(144, 144, 2000, lambda *args: True)
        self.assertEqual(blocked.discovered, {start})

    def test_gate_change_reveals_area_without_player_moving(self):
        memory = Exploration()
        memory.update(144, 144, 2000, lambda *args: True, False)
        before = len(memory.discovered)
        memory.update(144, 144, 2000, lambda *args: False, True)
        self.assertGreater(len(memory.discovered), before)

    def test_first_blocking_wall_cell_is_revealed_but_area_behind_stays_hidden(self):
        memory = Exploration()

        def wall_blocks(_x1, _y1, x2, _y2):
            return x2 >= 192

        memory.update(144, 144, 2000, wall_blocks)
        self.assertIn((2, 1), memory.discovered)
        self.assertNotIn((3, 1), memory.discovered)


if __name__ == "__main__":
    unittest.main()
