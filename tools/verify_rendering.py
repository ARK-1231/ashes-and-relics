"""Exercise terrain reuse, layer order, menus, and alpha composition in real Tk."""
import sys
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dark_ruins_rpg import ATTACK_POTION_BONUS, ATTACK_POTION_DURATION, DISPEL_POTION_DURATION, DarkRuins2D
from game_models import Enemy, Projectile, WORLD_SIZE


def main():
    game = DarkRuins2D(hidden=True)
    try:
        game.root.geometry("1280x720+10000+10000")
        game.root.deiconify()
        game.root.update()
        for callback in game.root.tk.splitlist(game.root.tk.call("after", "info")):
            game.root.after_cancel(callback)
        game.ui_mode = "playing"
        game._draw()
        background = tuple(item[1] for item in game.canvas._background_items)
        assert background
        for _ in range(5):
            game._draw()
            assert background == tuple(item[1] for item in game.canvas._background_items)
        first = Enemy("test", game.px + 40, game.py, 100, 10, 45, 20, "red")
        second = Enemy("test", game.px + 80, game.py, 100, 10, 45, 20, "red")
        bolt = Projectile(game.px + 30, game.py, 20, 0, 5)
        game.enemies = [first, second]
        game.projectiles = [bolt]
        game._draw()
        retained = {key: tuple(item[1] for item in game.canvas._groups[key])
                    for key in (("enemy", id(second)), ("projectile", id(bolt)), "player")}
        game.enemies.remove(first)
        second.x += 4
        bolt.x += 10
        game._draw()
        for key, items in retained.items():
            assert tuple(item[1] for item in game.canvas._groups[key]) == items
        assert ("enemy", id(first)) not in game.canvas._groups
        # Minimap updates at 10 Hz, but a resize invalidates it immediately.
        game._minimap_key = None
        game._draw_minimap_contents = Mock(wraps=game._draw_minimap_contents)
        for instant, expected in ((10, 1), (10.05, 1), (10.11, 2)):
            with patch("dark_ruins_rpg.time.perf_counter", return_value=instant):
                game._draw()
            assert game._draw_minimap_contents.call_count == expected
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10.12):
            game.canvas.begin_frame()
            game._draw_minimap(*game._minimap_layout(1200, 720, 600, 360))
            game.canvas.end_frame()
        assert game._draw_minimap_contents.call_count == 3
        # The minimap changes sides immediately, even within a cached frame interval.
        player_position = game.px, game.py
        game.px, game.py = WORLD_SIZE - 80, 140
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10.13):
            game._draw()
        minimap_background = game.canvas._groups["minimap"][0][1]
        assert game.canvas.coords(minimap_background)[0] == 13
        assert game._draw_minimap_contents.call_count == 4
        game.px, game.py = player_position
        with patch("dark_ruins_rpg.time.perf_counter", return_value=10.14):
            game._draw()
        assert game.canvas.coords(minimap_background)[0] > game.canvas.winfo_width() / 2
        assert game._draw_minimap_contents.call_count == 5
        # Change the number and kind of foreground items, then move the camera.
        game.enemies.clear()
        game.attack_flash = 0.1
        game._draw()
        game.px += 48
        game._draw()
        stack = list(game.canvas.find_all())
        assert max(stack.index(item[1]) for item in game.canvas._background_items) < min(
            stack.index(item[1]) for item in game.canvas._frame_items)
        game.ui_mode = "title"
        game._draw()
        assert all(game.canvas.itemcget(item[1], "state") == "hidden"
                   for item in game.canvas._background_items)
        game.ui_mode = "playing"
        game._draw()
        assert all(game.canvas.itemcget(item[1], "state") == "normal"
                   for item in game.canvas._background_items)
        # A fully transparent pixel must retain the original terrain backing.
        source = tk.PhotoImage(master=game.root, width=2, height=1)
        source.put("#ff0000", to=(0, 0))
        flat = game._opaque_texture(source, "#303541")
        assert flat.get(0, 0) == (255, 0, 0)
        assert flat.get(1, 0) == (48, 53, 65)
        assert not flat.transparency_get(1, 0)
        game.ally_command = "guard"
        game.perfect_dodge_boost = 3
        game._draw()
        labels = [game.canvas.itemcget(item, "text") for item in game.canvas.find_all()
                  if game.canvas.type(item) == "text"]
        assert any("護衛" in label and "1.5" in label for label in labels)

        assert sorted(chest.potion for chest in game.chests) == ["attack", "attack", "dispel", "heal", "heal"]
        heal_chest = next(chest for chest in game.chests if chest.potion == "heal")
        game.px, game.py = heal_chest.x, heal_chest.y
        game._draw()
        assert any(game.canvas.itemcget(item, "text") == "[E] 宝箱を開ける"
                   for item in game.canvas.find_all() if game.canvas.type(item) == "text")
        interact, use = SimpleNamespace(keysym="e"), SimpleNamespace(keysym="v")
        game._key_down(interact)
        game._interact()
        game.interact_cd = 0
        game._interact()
        game._key_up(interact)
        assert heal_chest.opened and game.potions["heal"] == 1

        for chest in game.chests:
            if chest.potion == "attack":
                game.px, game.py = chest.x, chest.y
                game.interact_cd = 0
                game._key_down(interact)
                game._interact()
                game._key_up(interact)
        assert game.potions["attack"] == 2
        game.hp = 50
        game._key_down(use)
        game._key_down(use)
        assert game.hp == 85 and game.potions == {"heal": 0, "attack": 2, "dispel": 0}
        game._key_up(use)
        game._key_down(use)
        game._key_up(use)
        game._key_down(use)
        game._key_up(use)
        assert game.potions["attack"] == 1 and game.attack_potion_time == ATTACK_POTION_DURATION
        game.skill, game.weapon = "none", "sword"
        foe = Enemy("test", game.px + 40, game.py, 100, 10, 45, 20, "red")
        with patch.object(game, "stage_events", ()):
            game._hit_enemy(foe)
            assert foe.hp == 100 - game.attack - ATTACK_POTION_BONUS
            game._update_player_input(ATTACK_POTION_DURATION)
            foe.hp = 100
            game._hit_enemy(foe)
            assert foe.hp == 100 - game.attack

        dispel_chest = next(chest for chest in game.chests if chest.potion == "dispel")
        game.px, game.py = dispel_chest.x, dispel_chest.y
        game.interact_cd = 0
        game._key_down(interact)
        game._interact()
        game._key_up(interact)
        assert dispel_chest.opened and game.potions["dispel"] == 1

        game._reset_game(stage_seed=1017, preserve_progress=True)
        assert game.ally_command == "guard" and game.perfect_dodge_boost == 0
        assert game.potions == {"heal": 0, "attack": 1, "dispel": 1}
        assert all(not chest.opened for chest in game.chests)
        tank = Enemy("盾の廃騎士", game.px, game.py - 100, 100, 10, 45, 29, "red", behavior="shield")
        game.enemies = [tank]
        game._draw()
        assert any(game.canvas.type(item) == "arc" for _, item, _, _ in game.canvas._groups[("enemy", id(tank))])
        with patch.object(game, "_line_blocked", return_value=False):
            game._key_down(use)
        game._key_up(use)
        assert game.potions["dispel"] == 0 and tank.shield_disabled_time == DISPEL_POTION_DURATION
        game._draw()
        assert all(game.canvas.type(item) != "arc" for _, item, _, _ in game.canvas._groups[("enemy", id(tank))])
        game.root.update_idletasks()
        print("Terrain/entity reuse, minimap throttling, foreground order, camera movement, menus, and alpha checks passed.")
    finally:
        game.root.destroy()


if __name__ == "__main__":
    main()
