from __future__ import annotations
from collections import deque
from contextlib import contextmanager
import math
import random
import sys
import time
import tkinter as tk
from tkinter import messagebox
from game_options import GameOptions, WEAPONS, volume_sound
from exploration import Exploration, CELL_SIZE
from pathlib import Path
from ally_navigation import find_path
from boss_attacks import create_fan, create_lance, create_ring, create_spiral, create_wave
from game_models import (
    DODGE_DURATION,
    DODGE_COOLDOWN,
    DODGE_SPEED,
    HEIGHT,
    ENEMY_IDLE_FPS,
    ENEMY_WALK_FPS,
    PLAYER_ATTACK_ANIMATION_DURATION,
    PLAYER_ATTACK_COOLDOWN,
    PLAYER_IDLE_FPS,
    PLAYER_RADIUS,
    PLAYER_SPEED,
    PLAYER_WALK_FPS,
    WIDTH,
    WORLD_SIZE,
    AllyBolt,
    Companion,
    Enemy,
    LightRing,
    Particle,
    Projectile,
    Relic,
    TreasureChest,
    stage,
)


ALLY_STYLES = {
    "ミラ": ("#e7b94c", "ミラ"),
    "灰騎士レオン": ("#9aa7bd", "レオン"),
    "星詠みノア": ("#9d7de2", "ノア"),
}

# Companion configuration lives here so loading, movement, and combat code do
# not each maintain their own copy of character names and tuning values.
ALLY_DIRECTIONS = ("down", "up", "left", "right")
ALLY_ANIMATION_FRAME_COUNTS = {
    **{f"idle_{direction}": 1 for direction in ALLY_DIRECTIONS},
    **{f"walk_{direction}": 2 for direction in ALLY_DIRECTIONS},
    "attack": 2,
    "heal": 1,
}
ALLY_IMAGE_ZOOM = 7
ALLY_IMAGE_SUBSAMPLE = 8
ALLY_FOLLOW_DISTANCE = 52
ALLY_FACING_CONFIRM_SECONDS = 0.12

RELIC_KEYS = (
    "blade", "lantern", "heart", "chalice", "gauntlet",
    "wing", "ember", "ward", "dew",
)
POTION_NAMES = {"heal": "回復薬", "attack": "攻撃力アップのポーション", "dispel": "盾封じの薬"}
HEAL_POTION_HP = 35
ATTACK_POTION_BONUS = 15
ATTACK_POTION_DURATION = 20.0
DISPEL_POTION_DURATION = 8.0
DISPEL_POTION_RANGE = 280
CHEST_OPEN_RANGE = 68
TANK_SHIELD_RADIUS = 165
TANK_SHIELD_FRONT_GAP = 30
TANK_SHIELD_HALF_ANGLE = math.radians(100)
TANK_SHIELD_COLOR = "#a8dbff"
TANK_SHIELD_WIDTH = 6
TANK_SHIELD_PLAYER_CLEARANCE = PLAYER_RADIUS + TANK_SHIELD_WIDTH / 2
ENEMY_TYPES = {
    "soldier": ("灰の兵士", 45, 10, 95, 23, "#9e3129", "normal"),
    "charger": ("灰の突撃兵", 50, 13, 100, 23, "#db7945", "charger"),
    "healer": ("灰の祈祷師", 38, 8, 75, 22, "#68c98e", "healer"),
    "knight": ("廃騎士", 70, 16, 78, 29, "#6f2623", "normal"),
    "shield": ("盾の廃騎士", 80, 14, 68, 29, "#85a4bc", "shield"),
    "shadow": ("さまよう影", 32, 14, 125, 20, "#63377d", "normal"),
}
# The player's approach is from the south. Keep the tank on that side.
SQUAD_OFFSETS = ((0, 68), (0, -68), (-70, 0), (70, 0), (0, 0), (70, -68))
SQUAD_DEPLOYMENTS = (
    (420, 1330, ("soldier", "soldier")),
    (1500, 1270, ("knight", "soldier")),
    (370, 790, ("knight", "soldier")),
    (1500, 780, ("knight", "soldier", "soldier")),
    (980, 1110, ("soldier", "soldier", "soldier")),
    (960, 810, ("soldier", "knight", "soldier")),
)
BOSS_PROJECTILE_STYLES = ("fan", "ring", "lance", "spiral", "wave")
BOSS_PROJECTILE_DIRECTIONS = 16
WEAPON_TECHNIQUES = {
    "sword": ("踏み込み斬り", 4, 110, math.pi / 3, 1.25),
    "spear": ("貫通突き", 5, 255, math.pi / 18, 1.4),
    "axe": ("盾砕き", 6, 150, math.pi / 2, 1.2),
}
RANGED_ENEMY_SIGHT_RANGE = 1100
RANGED_ENEMY_ATTACK_RANGE = 1000
RANGED_ENEMY_PROJECTILE_SPEED = 330.0
ARENA_EXIT = (stage(960), stage(230))
INSCRIPTION_POSITION = (stage(1110), stage(560))
STAIR_RADIUS = 38
BOSS_ALTARS = ((stage(705), stage(510)), (stage(1215), stage(510)))
BOSS_COVER = (
    (stage(745), stage(290), stage(68), stage(100)),
    (stage(1135), stage(425), stage(68), stage(100)),
)
HELP_TABS = ("戦闘・防御", "探索・遺物", "メニュー・設定")
DEBUG_KEYS = frozenset({"f3", "f4", "f5", "f6", "f7", "f8"})
SECONDARY_RELIC_EFFECTS = {
    "blade": "攻撃 +5 / 攻撃間隔 -10%",
    "lantern": "影・ボスへ +4 / 被ダメージ -2",
    "dark": "攻撃 +9 / 吸収による回復量半減（最大5）",
    "chalice": "命中時 HP回復 +3",
    "gauntlet": "攻撃 +11 / 通常敵を追加で9px吹き飛ばす",
    "wing": "被ダメージ -4 / 回避の待ち時間 -1.5秒",
    "ember": "攻撃 +15 / 敵のHP半分以下でさらに +6",
    "ward": "被ダメージ -5 / 自分のHP半分以下で -9",
    "dew": "近接攻撃で敵を倒すと HP回復 +9",
}
ATTACK_FORECAST_STIPPLE = "gray12"
MELEE_FORECAST_CIRCLE = tuple(
    (math.cos(math.tau * step / 64), math.sin(math.tau * step / 64))
    for step in range(64)
)
ATTACK_FORECAST_COLORS = {
    "melee": "#ff8282",       # Red: melee
    "ranged": "#92baff",      # Blue: ordinary ranged attack
    "charge": "#99e5ac",      # Green: charge
    "boss_fan": "#c59aff",    # Purple: fan
    "boss_ring": "#ff9dd2",   # Pink: ring
    "boss_lance": "#88e7ef",  # Cyan: lance
    "boss_spiral": "#ffc18a", # Orange: spiral
    "boss_wave": "#f5e58a",   # Yellow: wave
}
PLAYER_ATTACK_RADIUS = 110
ALLY_SHIELD_AMOUNT = 20
ALLY_SHIELD_PER_EXTRA_ALLY = 5
ALLY_SHIELD_COOLDOWN = 12.0

PLAYER_ATTACK_HALF_ANGLE = math.pi / 3
INPUT_BUFFER_SECONDS = 0.15
MINIMAP_INTERVAL = 0.1
MINIMAP_MARGIN = 18
MINIMAP_TOP = 52
MINIMAP_FRAME_PADDING = 5
MINIMAP_FOOTER = 24
MAX_PARTICLES = 160
MAX_LIGHT_RINGS = 24
MAX_CATCH_UP_SECONDS = 1.0
PERFECT_DODGE_WINDOW = 0.12
PERFECT_GUARD_WINDOW = 0.12
GUARD_COOLDOWN = 4.0
GUARD_REDUCTION = 0.4
GUARD_STAGGER = 1.0
TUTORIAL_GUARD_STEP = 12
TRAINING_HIT_INTERVAL = 3.0
PERFECT_DODGE_REFUND = 3.0
PERFECT_DODGE_BOOST_DURATION = 3.0
ALLY_COMMANDS = {"follow": "追従", "attack": "攻撃", "guard": "護衛"}

# One condition is rolled from the stage seed whenever a new ruin is created.
# Keeping the data in one place makes both combat tuning and HUD copy agree.
STAGE_EVENTS = {
    "calm": ("静穏", "特別な変化はない", "#aab3c2"),
    "fog": ("濃霧", "視界が大きく制限される", "#9fb8c8"),
    "fortified": ("堅牢な群れ", "敵のHPが35%増加", "#e0a866"),
    "ferocious": ("凶暴化", "敵の攻撃力が30%増加", "#ef6f65"),
    "haste": ("影走り", "敵の移動速度が25%増加", "#c88cff"),
    "swarm": ("群体発生", "敵部隊が2組増加", "#d7c56b"),
    "twin_boss": ("双王の影", "守護者が2体出現", "#ff83c6"),
    "undying": ("不死者の契約", "通常敵が一度だけ復活", "#80d6a6"),
    "blood_price": ("血の代償", "攻撃力+25%・攻撃時HP-2", "#ff596f"),
    "boss_command": ("守護者の号令", "ボス戦中に敵部隊を召喚", "#f0a35b"),
}
STAGE_EVENT_KEYS = tuple(STAGE_EVENTS)
STAGE_EVENT_WEIGHTS = {
    "calm": 18,
    "fog": 20,
    "fortified": 20,
    "ferocious": 20,
    "haste": 18,
    "swarm": 15,
    "twin_boss": 4,
    "undying": 13,
    "blood_price": 13,
    "boss_command": 10,
}


class FrameCanvas(tk.Canvas):
    """Reuse canvas items in draw order instead of rebuilding them every frame."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._frame_items = []
        self._frame_cursor = 0
        self._background_items = []
        self._background_key = None
        self._drawing_background = False
        self._groups = {}
        self._active_groups = set()
        self._draw_order = []
        self._previous_order = []
        self._in_group = False

    @contextmanager
    def group(self, key, reuse=False):
        """Retain an entity's items even when other entities appear/disappear."""
        self._active_groups.add(key)
        items = self._groups.setdefault(key, [])
        if reuse and items:
            self._draw_order.extend(item[1] for item in items)
            yield False
            return
        saved = self._frame_items, self._frame_cursor, self._in_group
        self._frame_items, self._frame_cursor, self._in_group = items, 0, True
        try:
            yield True
            self.end_frame()
        finally:
            self._frame_items, self._frame_cursor, self._in_group = saved

    def _record_item(self, item):
        if not self._drawing_background:
            self._draw_order.append(item)
        return item

    def draw_background(self, key, draw):
        """Keep terrain independent of the variable number of actors and effects."""
        if key == self._background_key:
            return
        foreground, cursor = self._frame_items, self._frame_cursor
        self._frame_items = self._background_items
        self._frame_cursor = 0
        self._drawing_background = True
        try:
            draw()
            self.end_frame()
            self._background_items = self._frame_items
            for _, item, _, _ in reversed(self._background_items):
                self.tag_lower(item)
            self._background_key = key
        finally:
            self._frame_items, self._frame_cursor = foreground, cursor
            self._drawing_background = False

    def hide_background(self):
        if self._background_key is not None:
            for _, item, _, _ in self._background_items:
                self.itemconfigure(item, state="hidden")
            # Hidden options must be restored on the next terrain draw.
            for index, (kind, item, args, kw) in enumerate(self._background_items):
                self._background_items[index] = (kind, item, args, {**kw, "state": "hidden"})
            self._background_key = None

    def begin_frame(self):
        self._frame_cursor = 0
        self._active_groups.clear()
        self._draw_order = []

    def _create(self, itemType, args, kw):
        if self._drawing_background:
            kw["state"] = "normal"
        index = self._frame_cursor
        self._frame_cursor += 1
        if index < len(self._frame_items):
            kind, item, old_args, old_kw = self._frame_items[index]
            if kind == itemType:
                if args != old_args:
                    self.coords(item, *args)
                if kw != old_kw:
                    # Recreate if an option disappeared, restoring Tk defaults.
                    if old_kw.keys() - kw.keys():
                        self.delete(item)
                    else:
                        self.itemconfigure(item, **kw)
                        self._frame_items[index] = (kind, item, args, dict(kw))
                        return self._record_item(item)
                else:
                    self._frame_items[index] = (kind, item, args, dict(kw))
                    return self._record_item(item)
            else:
                self.delete(item)
        item = super()._create(itemType, args, kw)
        if index < len(self._frame_items):
            self._frame_items[index] = (itemType, item, args, dict(kw))
            if index:
                self.tag_raise(item, self._frame_items[index - 1][1])
            else:
                if self._background_items and not self._drawing_background:
                    self.tag_raise(item, self._background_items[-1][1])
                else:
                    self.tag_lower(item)
        else:
            self._frame_items.append((itemType, item, args, dict(kw)))
        return self._record_item(item)

    def end_frame(self):
        for _, item, _, _ in self._frame_items[self._frame_cursor:]:
            self.delete(item)
        del self._frame_items[self._frame_cursor:]
        if self._drawing_background or self._in_group:
            return
        for key in self._groups.keys() - self._active_groups:
            for _, item, _, _ in self._groups.pop(key):
                self.delete(item)
        # Reorder only after the scene structure changed. Normal coordinate or
        # sprite updates preserve stacking and need no Tcl stacking calls.
        if self._draw_order != self._previous_order:
            prefix = 0
            for old, new in zip(self._previous_order, self._draw_order):
                if old != new:
                    break
                prefix += 1
            for item in self._draw_order[prefix:]:
                self.tag_raise(item)
            self._previous_order = list(self._draw_order)


class DarkRuins2D:
    """Coordinate the game state, update loop, input, and rendering."""

    def __init__(self, hidden: bool = False) -> None:
        self.root = tk.Tk()
        if hidden:
            self.root.withdraw()
        self.root.title("灰の王国と記憶の遺物 - 2D")
        self.root.geometry(f"{WIDTH}x{HEIGHT}")
        self.root.minsize(900, 560)
        self.canvas = FrameCanvas(self.root, bg="#303541", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.environment_textures = self._load_environment_textures()
        self.landmark_sprites = self._load_landmark_sprites()
        self.floor_texture_canvases: dict[tuple[int, int], tk.PhotoImage] = {}
        self.wall_texture_sizes: dict[tuple[int, int], tk.PhotoImage] = {}
        self.player_sprites = self._load_player_sprites()
        self.enemy_sprites = self._load_enemy_sprites()
        self.training_dummy_sprite = self._load_training_dummy_sprite()
        self.ally_sprites = self._load_ally_sprites()
        self.ally_animations = self._load_ally_animations()
        self.relic_sprites = self._load_relic_sprites()
        self.boss_sprite = self._load_boss_sprite()
        self.boss_attack_sprites = self._load_boss_attack_sprites()
        self.boss_walk_sprites = self._load_boss_walk_sprites()
        self.boss_projectile_sprites = self._load_boss_projectile_sprites()

        self.options = GameOptions()
        self.retry_used = False
        self._reset_game()
        self.ui_mode = "title"
        self.menu_index = 0
        self.menu_return_mode = "title"

        self.root.bind("<KeyPress>", self._key_down)
        self.root.bind("<KeyRelease>", self._key_up)
        self.root.bind("<FocusOut>", lambda event: self._clear_input())
        self.canvas.bind("<Motion>", self._aim_with_mouse)
        self.canvas.bind("<Button-1>", self._mouse_attack)
        self.canvas.bind("<ButtonRelease-1>", self._release_mouse_attack)
        self.canvas.bind("<Button-3>", self._mouse_guard)
        self.canvas.bind("<ButtonRelease-3>", self._release_guard)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self.last_time = time.perf_counter()
        self.root.after(16, self._loop)

    def _load_landmark_sprites(self) -> dict[str, tk.PhotoImage]:
        """Load small transparent landmarks once; retain shape fallbacks."""
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "landmarks"
        sprites = {}
        self.landmark_ground_offsets = {}
        for name in ("shrine", "stairs", "exit"):
            try:
                sprite = tk.PhotoImage(master=self.root, file=str(root / f"{name}.png"))
                sprites[name] = sprite
                # Align the visible base, rather than assuming equal PNG padding.
                bottom = next((y + 1 for y in range(sprite.height() - 1, -1, -1)
                               if any(not sprite.transparency_get(x, y)
                                      for x in range(sprite.width()))), sprite.height() - 8)
                self.landmark_ground_offsets[name] = sprite.height() - bottom
            except (tk.TclError, OSError) as exc:
                print(f"Could not load landmark {name}: {exc}", file=sys.stderr)
        return sprites

    def _load_environment_textures(self) -> dict[str, tk.PhotoImage]:
        """Load optimized floor and wall tiles, with colored-shape fallbacks."""
        root = Path(__file__).resolve().parent.parent / "assets" / "environment"
        try:
            return {
                name: self._opaque_texture(
                    tk.PhotoImage(file=str(root / filename)), background,
                )
                for name, filename, background in (
                    ("floor", "floor_tile.png", "#303541"),
                    ("wall", "wall_tile.png", "#626978"),
                )
            }
        except (tk.TclError, OSError):
            return {}

    @staticmethod
    def _opaque_texture(source: tk.PhotoImage, background: str) -> tk.PhotoImage:
        """Flatten terrain alpha once, rather than blend it on every repaint."""
        flat = tk.PhotoImage(master=source.tk, width=source.width(), height=source.height())
        flat.put(background, to=(0, 0, source.width(), source.height()))
        flat.tk.call(flat, "copy", source, "-compositingrule", "overlay")
        return tk.PhotoImage(master=source.tk, data=flat.data(format="ppm"), format="ppm")

    @staticmethod
    def _build_tiled_image(
        source: tk.PhotoImage, width: int, height: int, tile_size: int,
    ) -> tk.PhotoImage:
        """Compose many tiles once so each surface needs one Canvas item per frame."""
        result = tk.PhotoImage(width=width, height=height)
        for y in range(0, height, tile_size):
            for x in range(0, width, tile_size):
                result.tk.call(result, "copy", source, "-to", x, y)
        return result

    def _floor_texture_for_view(self, width: int, height: int) -> tk.PhotoImage:
        padded_width = math.ceil(width / 96) * 96 + 96
        padded_height = math.ceil(height / 96) * 96 + 96
        key = (padded_width, padded_height)
        if key not in self.floor_texture_canvases:
            self.floor_texture_canvases[key] = self._build_tiled_image(
                self.environment_textures["floor"], padded_width, padded_height, 96,
            )
        return self.floor_texture_canvases[key]

    def _wall_texture_for_size(self, width: int, height: int) -> tk.PhotoImage:
        """Return one cached, exactly sized texture for a complete wall rectangle."""
        key = (width, height)
        if key not in self.wall_texture_sizes:
            self.wall_texture_sizes[key] = self._build_tiled_image(
                self.environment_textures["wall"], width, height, 32,
            )
        return self.wall_texture_sizes[key]

    def _load_player_sprites(self) -> dict[str, list[tk.PhotoImage]]:
        """Load normalized 96 px PNG frames, with a shape fallback."""
        frames_path = (
            Path(__file__).resolve().parent.parent
            / "assets" / "sprites" / "player"
            / "frames_v5"
        )
        if not frames_path.exists():
            return {}
        try:
            frames: dict[str, list[tk.PhotoImage]] = {}
            for direction in ("up", "down", "left", "right"):
                for animation in ("idle", "walk", "attack"):
                    key = f"{animation}_{direction}"
                    frames[key] = [
                        tk.PhotoImage(
                            file=str(frames_path / direction / animation / f"{index:02}.png")
                        )
                        for index in range(1, 5)
                    ]
            return frames
        except (tk.TclError, OSError) as exc:
            print(f"Could not load player animation: {exc}", file=sys.stderr)
            return {}

    def _player_sprite(self) -> tk.PhotoImage | None:
        if not self.player_sprites:
            return None
        fx, fy = self.attack_direction if self.attack_flash > 0 else self.facing
        if abs(fx) > abs(fy):
            direction = "right" if fx >= 0 else "left"
        else:
            direction = "down" if fy >= 0 else "up"
        moving = not self._guarding() and any(
            key in self.keys for key in ("w", "a", "s", "d", "up", "down", "left", "right")
        )
        if self.attack_flash > 0:
            animation = "attack"
            progress = 1.0 - self.attack_flash / PLAYER_ATTACK_ANIMATION_DURATION
            frame_index = min(3, max(0, int(progress * 4)))
        elif moving:
            animation = "walk"
            frame_index = int(time.perf_counter() * PLAYER_WALK_FPS) % 4
        else:
            animation = "idle"
            frame_index = int(time.perf_counter() * PLAYER_IDLE_FPS) % 4
        return self.player_sprites[f"{animation}_{direction}"][frame_index]

    def _load_ally_sprites(self) -> dict[str, tk.PhotoImage]:
        """Keep transparent companion sprites alive for the Canvas."""
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "allies"
        sprites = {}
        for name, filename in (("ミラ", "mira"), ("灰騎士レオン", "leon"), ("星詠みノア", "noa")):
            try:
                image = tk.PhotoImage(master=self.root, file=str(root / f"{filename}_v2.png"))
                sprites[name] = self._scale_ally_image(image)
            except (tk.TclError, OSError) as exc:
                print(f"Could not load companion {name}: {exc}", file=sys.stderr)
        return sprites

    def _load_ally_animations(self) -> dict:
        root = Path(__file__).resolve().parent.parent / "assets/sprites/allies/frames_v2"
        if not root.exists():
            return {}
        result = {}
        for name, folder in (("ミラ", "mira"), ("灰騎士レオン", "leon"), ("星詠みノア", "noa")):
            try:
                result[name] = {
                    key: [self._scale_ally_image(tk.PhotoImage(
                              master=self.root, file=str(root / folder / key / f"{i:02}.png")
                          ))
                          for i in range(count)]
                    for key, count in ALLY_ANIMATION_FRAME_COUNTS.items()
                }
            except (tk.TclError, OSError) as exc:
                print(f"Could not load companion animation {name}: {exc}", file=sys.stderr)
        return result

    @staticmethod
    def _scale_ally_image(image: tk.PhotoImage) -> tk.PhotoImage:
        """Render companions just below the player's apparent sprite size."""
        return image.zoom(ALLY_IMAGE_ZOOM, ALLY_IMAGE_ZOOM).subsample(
            ALLY_IMAGE_SUBSAMPLE, ALLY_IMAGE_SUBSAMPLE,
        )

    def _ally_sprite(self, name: str, companion: Companion | None = None):
        frames = self.ally_animations.get(name)
        if not frames:
            return self.ally_sprites.get(name)
        if companion is None:
            return frames["idle_down"][0]
        if companion.pose_time > 0:
            poses = frames[companion.pose]
            return poses[min(len(poses) - 1, int((0.45 - companion.pose_time) * len(poses) / 0.45))]
        state = "walk" if companion.moving else "idle"
        poses = frames[f"{state}_{companion.facing}"]
        return poses[int(companion.walk_time * 7) % len(poses)]

    def _draw_ally(self, name: str, x: float, y: float, companion: Companion | None = None) -> int | None:
        color, label = ALLY_STYLES.get(name, ("#e7b94c", name))
        sprite = self._ally_sprite(name, companion)
        self.canvas.create_polygon(
            x - 25, y + 12, x, y + 2, x + 25, y + 12, x, y + 22,
            fill="#30291b", outline="#f2ca70", width=2,
        )
        if sprite is None:
            self._draw_actor(x, y, 18, color, "")
            item = None
        else:
            item = self.canvas.create_image(x, y + 12, image=sprite, anchor="s")
        display_label = label if companion is not None else f"加入前 · {label}"
        self._draw_role_label(x, y - 91, display_label, "#f2ca70")
        return item

    def _draw_role_label(self, x: float, y: float, text: str, color: str) -> None:
        """Draw a readable role badge without creating image assets."""
        half_width = max(32, len(text) * 7 + 8)
        self.canvas.create_rectangle(
            x - half_width, y - 11, x + half_width, y + 11,
            fill="#101722", outline=color, width=1,
        )
        self.canvas.create_text(
            x, y, text=text, fill=color, font=("Yu Gothic UI", 10, "bold"),
        )

    def _load_relic_sprites(self) -> dict[str, tk.PhotoImage]:
        """Load compact field/HUD sprites for every collectible relic."""
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "relics"
        sprites = {}
        for key in RELIC_KEYS:
            try:
                image = tk.PhotoImage(master=self.root, file=str(root / f"{key}.png"))
                sprites[key] = image.subsample(2, 2)
            except (tk.TclError, OSError) as exc:
                print(f"Could not load relic {key}: {exc}", file=sys.stderr)
        return sprites

    def _draw_relic(self, relic: Relic, x: float, y: float) -> None:
        """Draw a collectible with a ground marker and its localized name."""
        sprite = self.relic_sprites.get(relic.key)
        if sprite is None:
            self._draw_marker(x, y, 18, relic.color, relic.name)
            return
        self.canvas.create_oval(
            x - 14, y + 7, x + 14, y + 15,
            fill="#171923", outline=relic.color,
        )
        self.canvas.create_image(x, y + 12, image=sprite, anchor="s")
        self.canvas.create_text(
            x, y + 29, text=relic.name, fill="#e7dfca",
            font=("Yu Gothic UI", 9),
        )

    def _load_boss_sprite(self) -> tk.PhotoImage | None:
        """Load and scale the guardian once, keeping frame rendering inexpensive."""
        path = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "boss" / "kingdom_guardian_spellblade.png"
        try:
            return tk.PhotoImage(master=self.root, file=str(path)).subsample(8, 8)
        except (tk.TclError, OSError) as exc:
            print(f"Could not load boss sprite: {exc}", file=sys.stderr)
            return None

    def _load_boss_attack_sprites(self) -> dict[str, tk.PhotoImage]:
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "boss" / "attacks"
        sprites = {}
        for attack in ("melee", "boss_fan", "boss_ring", "boss_lance", "boss_spiral", "boss_wave"):
            try:
                sprites[attack] = tk.PhotoImage(master=self.root, file=str(root / f"{attack}.png"))
            except (tk.TclError, OSError) as exc:
                print(f"Could not load boss attack {attack}: {exc}", file=sys.stderr)
        return sprites

    def _load_boss_walk_sprites(self) -> list[tk.PhotoImage]:
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "boss" / "walk"
        try:
            return [tk.PhotoImage(master=self.root, file=str(root / f"{i:02}.png")) for i in range(1, 5)]
        except (tk.TclError, OSError) as exc:
            print(f"Could not load boss walk cycle: {exc}", file=sys.stderr)
            return []

    def _load_boss_projectile_sprites(self) -> dict[str, list[tk.PhotoImage]]:
        """Load pre-rotated boss projectiles so drawing stays inexpensive."""
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "boss_projectiles"
        sprites = {}
        for style in BOSS_PROJECTILE_STYLES:
            try:
                sprites[style] = [
                    tk.PhotoImage(master=self.root, file=str(root / style / f"{index:02}.png"))
                    for index in range(BOSS_PROJECTILE_DIRECTIONS)
                ]
            except (tk.TclError, OSError) as exc:
                print(f"Could not load boss projectile {style}: {exc}", file=sys.stderr)
        return sprites

    def _boss_projectile_sprite(self, projectile: Projectile) -> tk.PhotoImage | None:
        """Select the nearest pre-rotated frame for a projectile's velocity."""
        frames = self.boss_projectile_sprites.get(projectile.style)
        if not frames:
            return None
        angle = math.atan2(projectile.vy, projectile.vx) % math.tau
        index = round(angle / math.tau * BOSS_PROJECTILE_DIRECTIONS) % BOSS_PROJECTILE_DIRECTIONS
        return frames[index]

    def _boss_sprite_for_attack(self, enemy: Enemy) -> tk.PhotoImage | None:
        if enemy.windup > 0:
            return self.boss_attack_sprites.get(enemy.pending_attack, self.boss_sprite)
        if enemy.attack_pose_time > 0:
            return self.boss_attack_sprites.get(enemy.attack_pose, self.boss_sprite)
        if enemy.moving and self.boss_walk_sprites:
            return self.boss_walk_sprites[int(enemy.walk_time * 6) % len(self.boss_walk_sprites)]
        return self.boss_sprite

    def _load_enemy_sprites(self) -> dict[str, dict[str, list[tk.PhotoImage]]]:
        """Load complete sets independently; one missing asset cannot disable others."""
        root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "enemies" / "frames_v6"
        enemy_ids = {
            "灰の兵士": "ash_soldier",
            "廃騎士": "ruined_knight",
            "さまよう影": "wandering_shadow",
            "灰の突撃兵": "ash_charger",
            "灰の祈祷師": "ash_healer",
            "盾の廃騎士": "shield_knight",
        }
        loaded: dict[str, dict[str, list[tk.PhotoImage]]] = {}
        for enemy_name, enemy_id in enemy_ids.items():
            frame_root = root if enemy_id in {"ash_soldier", "ruined_knight", "wandering_shadow"} else root.parent / "frames_added_v1"
            try:
                animations = {}
                for direction in ("up", "down", "left", "right"):
                    for animation in ("idle", "walk", "attack"):
                        frames = []
                        for index in range(1, 5):
                            path = frame_root / enemy_id / direction / animation / f"{index:02}.png"
                            image = tk.PhotoImage(master=self.root, file=str(path))
                            if (image.width(), image.height()) != (96, 96):
                                raise ValueError(f"Expected 96x96 enemy frame: {path}")
                            frames.append(image)
                        animations[f"{animation}_{direction}"] = frames
                loaded[enemy_name] = animations
            except (tk.TclError, OSError, ValueError) as exc:
                print(f"Could not load enemy {enemy_id}: {exc}", file=sys.stderr)
        return loaded

    def _load_training_dummy_sprite(self) -> tk.PhotoImage | None:
        """Load the static tutorial target, retaining the shape fallback."""
        path = (
            Path(__file__).resolve().parent.parent
            / "assets" / "sprites" / "enemies" / "training_dummy.png"
        )
        try:
            image = tk.PhotoImage(master=self.root, file=str(path))
            if (image.width(), image.height()) != (96, 96):
                raise ValueError(f"Expected 96x96 training dummy sprite: {path}")
            return image
        except (tk.TclError, OSError, ValueError) as exc:
            print(f"Could not load training dummy sprite: {exc}", file=sys.stderr)
            return None

    def _enemy_sprite(self, enemy: Enemy) -> tk.PhotoImage | None:
        if enemy.name == "訓練人形":
            return getattr(self, "training_dummy_sprite", None)
        sprites = self.enemy_sprites.get(enemy.name)
        if not sprites:
            return None
        dx, dy = self.px - enemy.x, self.py - enemy.y
        if abs(dx) > abs(dy):
            direction = "right" if dx >= 0 else "left"
        else:
            direction = "down" if dy >= 0 else "up"
        if enemy.windup > 0 or enemy.pending_attack:
            animation = "attack"
            progress = 1.0 - enemy.windup / max(0.001, enemy.windup_max)
            frame_index = min(3, max(0, int(progress * 4)))
        elif self._distance(self.px, self.py, enemy.x, enemy.y) < 360:
            animation = "walk"
            frame_index = int(time.perf_counter() * ENEMY_WALK_FPS) % 4
        else:
            animation = "idle"
            frame_index = int(time.perf_counter() * ENEMY_IDLE_FPS) % 4
        return sprites[f"{animation}_{direction}"][frame_index]

    def _player_sprite_offset(self) -> int:
        """Keep each direction's feet on the collision position."""
        # The 84 px runtime frames retain the source contact point and leave
        # a seven-pixel transparent gap below the player's feet.
        return 7

    def _enemy_sprite_offset(self) -> int:
        """Keep the normalized enemy frame's contact point on its world position."""
        # Enemy frames use a foot/hover contact point at y=84 on a 96 px
        # canvas.  With a south anchor the 12 px transparent bottom margin
        # must sit below the enemy's collision position.
        return 12

    # ------------------------------------------------------------------
    # Game setup and map generation
    # ------------------------------------------------------------------

    def _reset_game(
        self,
        stage_seed: int | None = None,
        restart_message: str | None = None,
        preserve_progress: bool = False,
    ) -> None:
        if not preserve_progress:
            self.weapon = "sword"
            self.equipment = {"sword"}
            self.debug_mode = False
            self.debug_invincible = False
            self.debug_hitboxes = False
        progress = None
        if preserve_progress:
            progress = {
                "relics": {relic.key for relic in self.relics if relic.collected},
                "skill": self.skill,
                "secondary_skill": self.secondary_skill,
                "attack": self.attack,
                "max_hp": self.max_hp,
                "armor_bonus": self.armor_bonus,
                "truth": self.truth,
                "allies": set(self.allies),
                "ally_command": self.ally_command,
                "potions": self.potions.copy(),
                "attack_potion_time": self.attack_potion_time,
                "dungeon_number": getattr(self, "dungeon_number", 1) + 1,
                "stage_events": tuple(getattr(self, "stage_events", (self.stage_event,))),
            }
        self.dungeon_number = progress["dungeon_number"] if progress else 1
        self.tutorial_active = False
        self.tutorial_step = 0
        self.tutorial_start = (stage(960), stage(1840))
        self.tutorial_relic_key: str | None = None
        self.tutorial_attack_hits = 0
        self.tutorial_transition_pending = False
        self.keys: set[str] = set()
        self.attack_input_until = self.dodge_input_until = 0.0
        self.ally_command = progress["ally_command"] if progress else "follow"
        self.perfect_dodge_awarded = False
        self.perfect_dodge_boost = 0.0
        self._swing_multiplier = 1.0
        self._minimap_key = None
        self._minimap_next_update = 0.0
        self.px, self.py = stage(960), stage(1840)
        self.exploration = Exploration()
        self.facing = (0.0, -1.0)
        self.attack_direction = self.facing
        self.dodge_direction = self.facing
        self.hp = self.max_hp = 100
        self.player_shield = 0
        self.ally_shield_cd = 0.0
        self.attack = 18
        self.potions = progress["potions"] if progress else dict.fromkeys(POTION_NAMES, 0)
        self.attack_potion_time = progress["attack_potion_time"] if progress else 0.0
        self.armor_bonus = 0
        self.truth = 0
        self.skill = "none"
        self.secondary_skill = "none"
        self.technique_cd = 0.0
        self.attack_shape = self._weapon_stats()[1:3]
        self.technique_flash = False
        self.disabled_altars: set[int] = set()
        self.message = restart_message or "遺跡を探索せよ。左クリックで攻撃。"
        self.message_until = time.perf_counter() + 5
        self.story_queue: deque[tuple[str, str, float]] = deque()
        self.story_time_left = 0.0
        self.attack_cd = self.dodge_time = self.dodge_cd = 0.0
        self.guard_time: float | None = None
        self.guard_effect_time = 0.0
        self.guard_cd = 0.0
        self.perfect_guard = False
        self.attack_flash = 0.0
        self.hurt_invincible = 0.0
        self.hit_stop_time = 0.0
        self.screen_shake_time = 0.0
        self.screen_shake_strength = 0.0
        self.interact_cd = 0.0
        self.game_over = False
        self.ending_message: str | None = None
        self.stairs_unlocked = False
        self.pending_revives: list[tuple[Enemy, float]] = []
        self.boss_summon_timer = 8.0
        self.boss_summon_index = 0
        self.has_ally = False
        self.allies: set[str] = set()
        ally_by_dungeon = {1: "ミラ", 2: "灰騎士レオン", 3: "星詠みノア"}
        self.ally_candidate_name = ally_by_dungeon.get(self.dungeon_number, "")
        self.inscription_found = False
        self.door_open = False
        self.boss_gate_locked = False
        self.stage_seed = stage_seed if stage_seed is not None else random.randrange(1_000_000)
        self.rng = random.Random(self.stage_seed)
        previous_events = list(progress["stage_events"]) if progress else []
        previous_events.append(self._roll_stage_event(
            previous_events, self.rng, self.dungeon_number,
        ))
        self.stage_events = tuple(previous_events)
        # Retain the latest event as a convenience for older tooling.
        self.stage_event = self.stage_events[-1]
        self.event_intro_key = self.stage_event
        self.event_intro_until = time.perf_counter() + 4.0

        self.walls = self._make_walls()
        if self.dungeon_number == 3:
            self.walls.extend(BOSS_COVER)
        self.reachable_cells = self._reachable_cells(self.walls, door_open=False)
        self.ally_candidate_x, self.ally_candidate_y = self._random_open_position(30)
        self.relics = [
            Relic("blade", "灰刃の欠片", 0, 0, "#ef6246", 1),
            Relic("lantern", "灯火の小瓶", 0, 0, "#ffd65c", 1),
            Relic("heart", "黒い心臓石", 0, 0, "#7d269d", 2),
        ]
        if self.dungeon_number >= 2:
            self.relics.extend((
                Relic("chalice", "命脈の聖杯", 0, 0, "#69d6b0", 1),
                Relic("gauntlet", "巨人の籠手", 0, 0, "#d98b52", 1),
                Relic("wing", "白銀の翼章", 0, 0, "#b8d8ef", 1),
            ))
        if self.dungeon_number >= 3:
            self.relics.extend((
                Relic("ember", "暁火の結晶", 0, 0, "#ff765c", 1),
                Relic("ward", "古王の護符", 0, 0, "#9e8bd8", 1),
                Relic("dew", "月雫の宝珠", 0, 0, "#75c8ef", 1),
            ))
        occupied = [(self.ally_candidate_x, self.ally_candidate_y)]
        for relic in self.relics:
            relic.x, relic.y = self._random_open_position(24, occupied)
            occupied.append((relic.x, relic.y))
        if progress:
            for relic in self.relics:
                relic.collected = relic.key in progress["relics"]
            self.skill = progress["skill"]
            self.secondary_skill = progress["secondary_skill"]
            self.attack = progress["attack"]
            self.max_hp = progress["max_hp"]
            self.hp = self.max_hp
            self.armor_bonus = progress["armor_bonus"]
            self.truth = progress["truth"]
            self.allies = progress["allies"]
            self.has_ally = bool(self.allies)
            self.door_open = self._has("lantern")
            if self.ally_candidate_name in self.allies:
                self.ally_candidate_name = ""
        self.companions = {
            name: Companion(name, self.px + index * 12, self.py + index * 12)
            for index, name in enumerate(sorted(self.allies))
        }
        self.enemies = self._make_enemies()
        occupied.extend((enemy.x, enemy.y) for enemy in self.enemies)
        loot = {
            1: ["heal", "heal", "heal", "attack", "dispel"],
            2: ["heal", "heal", "attack", "attack", "dispel"],
            3: ["heal", "attack", "attack", "dispel", "dispel"],
        }[self.dungeon_number]
        self.rng.shuffle(loot)
        self.chests: list[TreasureChest] = []
        for potion in loot:
            x, y = self._random_open_position(28, occupied, exclude_shrine_room=True)
            self.chests.append(TreasureChest(x, y, potion))
            occupied.append((x, y))
        self.rng.choice(self.chests).equipment = {
            1: "shield", 2: "spear", 3: "axe",
        }[self.dungeon_number]
        self.projectiles: list[Projectile] = []
        self.ally_bolts: list[AllyBolt] = []
        self.particles: list[Particle] = []
        self.light_rings: list[LightRing] = []
        self.screen_flash_color = "#ffffff"
        self.screen_flash_time = 0.0
        self.screen_flash_duration = 0.0
        self.last_time = time.perf_counter()

    @staticmethod
    def _roll_stage_event(
        previous_events: list[str], rng: random.Random, dungeon_number: int = 3,
    ) -> str:
        """Choose a weighted, non-repeating event for the next floor."""
        if dungeon_number == 1:
            return "calm"
        event_pool = [
            event for event in STAGE_EVENT_KEYS
            if event not in previous_events and (not previous_events or event != "calm")
        ]
        if not event_pool:
            event_pool = list(STAGE_EVENT_KEYS)
        return rng.choices(
            event_pool,
            weights=[STAGE_EVENT_WEIGHTS[event] for event in event_pool],
            k=1,
        )[0]

    def _make_walls(self) -> list[tuple[float, float, float, float]]:
        border = stage(35)
        walls = [
            (0, 0, WORLD_SIZE, border),
            (0, WORLD_SIZE - border, WORLD_SIZE, border),
            (0, 0, border, WORLD_SIZE),
            (WORLD_SIZE - border, 0, border, WORLD_SIZE),
            # Boss chamber: the opening in the south wall is the sealed door.
            (stage(560), stage(120), stage(800), stage(35)),
            (stage(560), stage(120), stage(35), stage(565)),
            (stage(1325), stage(120), stage(35), stage(565)),
            (stage(560), stage(650), stage(200), stage(35)),
            (stage(1160), stage(650), stage(200), stage(35)),
            # Shrine room: the gap in the south wall is its entrance.
            (stage(720), stage(1480), stage(480), stage(35)),
            (stage(720), stage(1480), stage(35), stage(300)),
            (stage(1165), stage(1480), stage(35), stage(300)),
            (stage(720), stage(1745), stage(200), stage(35)),
            (stage(1000), stage(1745), stage(200), stage(35)),
        ]

        protected = [
            (self.px, self.py),
            (stage(960), stage(1660)),  # shrine
            ARENA_EXIT,
            (stage(960), stage(430)),   # boss
            (stage(960), stage(650)),   # sealed door
        ]
        boss_chamber = (stage(560), stage(120), stage(800), stage(565))
        shrine_room = (stage(720), stage(1480), stage(480), stage(300))
        attempts = 0
        while len(walls) < 38 and attempts < 500:
            attempts += 1
            if self.rng.random() < 0.55:
                width = self.rng.randint(180, 460)
                height = self.rng.randint(38, 64)
            else:
                width = self.rng.randint(38, 64)
                height = self.rng.randint(180, 460)
            x = self.rng.randint(int(border + 90), int(WORLD_SIZE - border - width - 90))
            y = self.rng.randint(int(border + 90), int(WORLD_SIZE - border - height - 90))
            candidate = (float(x), float(y), float(width), float(height))
            if any(self._point_near_rect(px, py, candidate, 150) for px, py in protected):
                continue
            if self._rects_overlap(candidate, boss_chamber, 70):
                continue
            if self._rects_overlap(candidate, shrine_room, 70):
                continue
            if any(self._rects_overlap(candidate, wall, 55) for wall in walls[4:]):
                continue
            walls.append(candidate)
        # Remove the newest random obstacles until every required route is open.
        while len(walls) > 14 and not self._stage_routes_valid(walls):
            walls.pop()
        return walls

    def _stage_routes_valid(
        self,
        walls: list[tuple[float, float, float, float]],
    ) -> bool:
        """Check required routes on a coarse navigation grid."""
        snap = lambda point: (round(point[0] / 48), round(point[1] / 48))

        outside_targets = [
            (stage(960), stage(1660)),  # shrine
            (stage(960), stage(740)),   # outside the boss door
        ]
        inside_targets = [
            (stage(960), stage(430)),   # boss
            ARENA_EXIT,
        ]
        outside_cells = self._reachable_cells(walls, door_open=False)
        inside_cells = self._reachable_cells(walls, door_open=True)
        return (
            {snap(target) for target in outside_targets}.issubset(outside_cells)
            and {snap(target) for target in inside_targets}.issubset(inside_cells)
        )

    def _reachable_cells(
        self,
        walls: list[tuple[float, float, float, float]],
        door_open: bool,
    ) -> set[tuple[int, int]]:
        cell, radius = 48, 24
        start = (round(self.px / cell), round(self.py / cell))
        queue = [start]
        visited = {start}
        while queue:
            gx, gy = queue.pop()
            for nx, ny in ((gx + 1, gy), (gx - 1, gy), (gx, gy + 1), (gx, gy - 1)):
                if (nx, ny) in visited:
                    continue
                x, y = nx * cell, ny * cell
                if not (radius < x < WORLD_SIZE - radius and radius < y < WORLD_SIZE - radius):
                    continue
                if any(
                    wx - radius < x < wx + ww + radius
                    and wy - radius < y < wy + wh + radius
                    for wx, wy, ww, wh in walls
                ):
                    continue
                if (
                    not door_open
                    and stage(760) - radius < x < stage(1160) + radius
                    and stage(615) - radius < y < stage(685) + radius
                ):
                    continue
                visited.add((nx, ny))
                queue.append((nx, ny))
        return visited

    def _make_enemies(self) -> list[Enemy]:
        tier = self.dungeon_number - 1
        stage_events = set(getattr(self, "stage_events", (getattr(self, "stage_event", "calm"),)))
        event_hp, event_damage, event_speed = self._event_enemy_multipliers(stage_events)
        difficulty = getattr(self, "options", GameOptions())
        hp_scale = (0.85, 1.35, 1.85)[tier] * event_hp * difficulty.enemy_hp_multiplier
        damage_scale = (0.75, 1.05, 1.35)[tier] * event_damage
        speed_scale = (1.0 + tier * 0.10) * event_speed
        enemies = self._deploy_enemy_squads("swarm" in stage_events, (hp_scale, damage_scale, speed_scale))
        boss_hp = 240 + tier * 240
        boss_damage = 22 + tier * 12
        boss_shield = round(180 * (1.0 + tier * 0.70))
        boss_hp = round(boss_hp * event_hp * difficulty.enemy_hp_multiplier)
        boss_shield = round(boss_shield * event_hp * difficulty.enemy_hp_multiplier)
        boss_damage = round(boss_damage * event_damage)
        boss_positions = (
            (stage(840), stage(430)),
            (stage(1080), stage(430)),
        ) if "twin_boss" in stage_events else ((stage(960), stage(430)),)
        for boss_x, boss_y in boss_positions:
            enemies.append(Enemy(
                "王国の守護者", boss_x, boss_y,
                boss_hp,
                boss_damage,
                68 * speed_scale,
                46, "#17151e", True,
                max_hp=boss_hp, shield=boss_shield, max_shield=boss_shield,
            ))
        return enemies

    def _deploy_enemy_squads(self, swarm: bool, scales: tuple[float, float, float]) -> list[Enemy]:
        """Place whole squads near fixed map locations, adapting to generated walls."""
        reachable = getattr(self, "reachable_cells", ())
        if not reachable:
            return []
        centers = [
            (gx * 48, gy * 48) for gx, gy in reachable
            if not self._inside_boss_chamber(gx * 48, gy * 48, 100)
            and not self._inside_shrine_room(gx * 48, gy * 48, 100)
            and self._distance(self.px, self.py, gx * 48, gy * 48) >= 360
        ]
        protected = [(self.ally_candidate_x, self.ally_candidate_y)]
        protected.extend((relic.x, relic.y) for relic in self.relics)
        deployed = []
        enemies = []
        dungeon = getattr(self, "dungeon_number", 3)
        base_count = (2, 3, 4)[min(2, max(0, dungeon - 1))]
        deployment_count = min(len(SQUAD_DEPLOYMENTS), base_count + (2 if swarm else 0))
        deployments = SQUAD_DEPLOYMENTS[:deployment_count]
        rng = random.Random(self.stage_seed)
        reinforcements = {}
        if dungeon >= 2:
            ranged_squad, charger_squad = rng.sample(range(len(deployments)), 2)
            reinforcements = {ranged_squad: ("shadow",), charger_squad: ("charger",)}
        for index, (ax, ay, attackers) in enumerate(deployments):
            if dungeon == 1:
                roles = ((*attackers, "healer") if index else attackers)
            else:
                roles = ("shield", "healer", *attackers, *reinforcements.get(index, ()))
            progress = index / max(1, len(deployments) - 1)
            squad_scales = (
                scales[0] * (1.0 + progress * 0.25),
                scales[1] * (1.0 + progress * 0.15),
                scales[2],
            )
            for x, y in sorted(centers, key=lambda p: (self._distance(*p, stage(ax), stage(ay)), p)):
                if any(self._distance(x, y, *other) < 300 for other in deployed):
                    continue
                if any(self._distance(x, y, *other) < 140 for other in protected):
                    continue
                slots = self._squad_slots(x, y, roles)
                if slots is None or any((round(sx / 48), round(sy / 48)) not in reachable for sx, sy in slots):
                    continue
                squad = self._build_squad(roles, slots, squad_scales, squad_id=index)
                for member in squad:
                    member.progression = progress
                enemies.extend(squad)
                deployed.append((x, y))
                break
        return enemies

    def _squad_slots(self, x: float, y: float, roles: tuple[str, ...]) -> list[tuple[float, float]] | None:
        slots = []
        for role, (dx, dy) in zip(roles, SQUAD_OFFSETS):
            sx, sy = x + dx, y + dy
            radius = ENEMY_TYPES[role][4]
            if self._line_blocked(x, y, sx, sy, radius):
                return None
            slots.append((sx, sy))
        return slots

    @staticmethod
    def _build_squad(
        roles: tuple[str, ...], slots: list[tuple[float, float]],
        scales: tuple[float, float, float], *, squad_id: int, summoned: bool = False,
    ) -> list[Enemy]:
        hp_scale, damage_scale, speed_scale = scales
        enemies = []
        for index, (role, (x, y)) in enumerate(zip(roles, slots)):
            name, hp, damage, speed, radius, color, behavior = ENEMY_TYPES[role]
            enemies.append(Enemy(
                name, x, y, round(hp * hp_scale), round(damage * damage_scale),
                speed * speed_scale, radius, color, ranged=role == "shadow",
                behavior=behavior, summoned=summoned, squad_id=squad_id,
                squad_flank=(0, 0, -1, 1, 0, 1)[index],
            ))
        return enemies

    @staticmethod
    def _event_enemy_multipliers(events: set[str]) -> tuple[float, float, float]:
        """Return event bonuses with safeguards for punishing combinations."""
        hp = 1.25 if {"fortified", "ferocious"}.issubset(events) else 1.35
        damage = 1.20 if {"fortified", "ferocious"}.issubset(events) else 1.30
        speed = 1.15 if {"fog", "haste"}.issubset(events) else 1.25
        return (
            hp if "fortified" in events else 1.0,
            damage if "ferocious" in events else 1.0,
            speed if "haste" in events else 1.0,
        )

    def _random_open_position(
        self,
        radius: float,
        occupied: list[tuple[float, float]] | None = None,
        exclude_shrine_room: bool = False,
    ) -> tuple[float, float]:
        """Find a clear generated position away from important objects."""
        occupied = occupied or []
        margin = int(stage(70) + radius)
        for _ in range(800):
            x = float(self.rng.randint(margin, WORLD_SIZE - margin))
            y = float(self.rng.randint(margin, WORLD_SIZE - margin))
            reachable = getattr(self, "reachable_cells", None)
            if reachable is not None and (round(x / 48), round(y / 48)) not in reachable:
                continue
            if self._inside_boss_chamber(x, y, radius + 30):
                continue
            if exclude_shrine_room and self._inside_shrine_room(x, y, radius):
                continue
            if self._blocked(x, y, radius + 18):
                continue
            if self._distance(x, y, self.px, self.py) < 260:
                continue
            if any(self._distance(x, y, ox, oy) < 180 for ox, oy in occupied):
                continue
            return x, y
        # The sparse generator should never need this, but keep a safe fallback.
        return WORLD_SIZE / 2, WORLD_SIZE / 2

    @staticmethod
    def _inside_boss_chamber(x: float, y: float, margin: float = 0) -> bool:
        """Keep generated objects out of the boss arena."""
        left, top = stage(560), stage(120)
        right, bottom = stage(1360), stage(685)
        return (
            left - margin < x < right + margin
            and top - margin < y < bottom + margin
        )

    @staticmethod
    def _inside_shrine_room(x: float, y: float, margin: float = 0) -> bool:
        """Return whether a spawn circle overlaps the healing shrine room."""
        left, top = stage(720), stage(1480)
        right, bottom = stage(1200), stage(1780)
        return (
            left - margin < x < right + margin
            and top - margin < y < bottom + margin
        )

    @staticmethod
    def _inside_boss_arena(x: float, y: float, radius: float = 0) -> bool:
        """Return whether a circle is fully inside the boss room's inner walls."""
        left, top = stage(595), stage(155)
        right, bottom = stage(1325), stage(650)
        return (
            left + radius <= x <= right - radius
            and top + radius <= y <= bottom - radius
        )

    @staticmethod
    def _point_near_rect(
        x: float,
        y: float,
        rect: tuple[float, float, float, float],
        margin: float,
    ) -> bool:
        rx, ry, rw, rh = rect
        return rx - margin <= x <= rx + rw + margin and ry - margin <= y <= ry + rh + margin

    @staticmethod
    def _rects_overlap(
        first: tuple[float, float, float, float],
        second: tuple[float, float, float, float],
        margin: float,
    ) -> bool:
        ax, ay, aw, ah = first
        bx, by, bw, bh = second
        return (
            ax < bx + bw + margin
            and ax + aw + margin > bx
            and ay < by + bh + margin
            and ay + ah + margin > by
        )

    # ------------------------------------------------------------------
    # Input and menu state
    # ------------------------------------------------------------------

    def _key_down(self, event: tk.Event) -> None:
        if self.ui_mode == "settings":
            return
        key = event.keysym.lower()
        if key == "f2" and self.ui_mode in {"title", "playing", "paused"}:
            self._open_settings()
            return
        if key in DEBUG_KEYS:
            if self.ui_mode == "playing" and not self.game_over and key not in self.keys:
                self._handle_debug_key(key)
                self.keys.add(key)
            return
        key = self.options.bindings.get(key, key)
        if self.ui_mode != "playing":
            self._handle_menu_key(key)
            return
        if key == "escape" and getattr(self, "tutorial_active", False):
            self._skip_tutorial()
            return
        if key in {"p", "escape"} and not self.game_over:
            self.ui_mode = "paused"
            self.menu_index = 0
            self._clear_input()
            return
        if self.game_over and key in {"r", "n"}:
            if key in self.keys:
                return
            if self.ending_message is None or not self.story_queue:
                self._restart(new_stage=key == "n")
            return
        if self._guarding():
            return
        if key == "q" and key not in self.keys and not self.game_over and self.attack_cd == 0:
            names = [w for w in WEAPONS if self.tutorial_active or w in self.equipment]
            if len(names) == 1:
                self._say("第2遺跡の宝箱に槍、第3遺跡の宝箱に大斧がある。")
            else:
                self.weapon = names[(names.index(self.weapon) + 1) % len(names)]
                self._say(f"武器を{self._weapon_stats()[0]}に切り替えた。")
            if getattr(self, "tutorial_active", False) and self.tutorial_step == 4:
                self._advance_tutorial()
        if key == "c" and key not in self.keys and not self.game_over:
            commands = tuple(ALLY_COMMANDS)
            self.ally_command = commands[(commands.index(self.ally_command) + 1) % len(commands)]
            for companion in self.companions.values():
                companion.path.clear()
                companion.path_timer = 0.0
            self._say(f"仲間への指示：{ALLY_COMMANDS[self.ally_command]}")
        if key == "v" and key not in self.keys and not self.game_over:
            self._use_potion()
        first_press = key not in self.keys
        self.keys.add(key)
        if key == "g" and first_press:
            self._attack(technique=True)
        if key == "space":
            self.dodge_input_until = time.perf_counter() + INPUT_BUFFER_SECONDS
        if key in {"1", "2", "3", "4", "5", "6", "7", "8", "9"}:
            if first_press and not self.game_over:
                self._select_skill(key, secondary="x" in self.keys)
        elif key == "escape":
            self.root.destroy()

    def _handle_debug_key(self, key: str) -> None:
        if key == "f3":
            self.debug_mode = not self.debug_mode
            if not self.debug_mode:
                self.debug_invincible = False
                self.debug_hitboxes = False
            return
        if not self.debug_mode:
            return
        if key == "f4":
            self.debug_invincible = not self.debug_invincible
        elif key == "f5":
            self.hp = self.max_hp
            self.hurt_invincible = 0.0
            self.attack_cd = self.dodge_cd = self.technique_cd = 0.0
            self._say("デバッグ：HPとクールタイムを回復した。")
        elif key == "f6":
            if not any(enemy.boss and enemy.hp > 0 for enemy in self.enemies):
                self._say("デバッグ：この遺跡の守護者は撃破済み。")
                return
            if self.boss_gate_locked:
                return
            self.door_open = True
            self.px, self.py = stage(960), stage(580)
            self._update_boss_gate()
        elif key == "f7":
            if self.dungeon_number < 3:
                self._reset_game(restart_message="デバッグ：次の遺跡へ移動した。", preserve_progress=True)
            else:
                self._say("デバッグ：第3遺跡は最終階層。")
        elif key == "f8":
            self.debug_hitboxes = not self.debug_hitboxes

    def _handle_menu_key(self, key: str) -> None:
        if self.ui_mode == "help":
            if key in {"left", "right"}:
                step = 1 if key == "right" else -1
                self.help_page = (self.help_page + step) % len(HELP_TABS)
            elif key in {"escape", "backspace", "return", "space"}:
                self.ui_mode = self.menu_return_mode
            return

        options = 3 if self.ui_mode == "title" else 5
        if key in {"up", "w"}:
            self.menu_index = (self.menu_index - 1) % options
            return
        if key in {"down", "s"}:
            self.menu_index = (self.menu_index + 1) % options
            return
        if key == "escape":
            if self.ui_mode == "paused":
                self.ui_mode = "playing"
                self.last_time = time.perf_counter()
            else:
                self.root.destroy()
            return
        if key not in {"return", "space"}:
            return

        if self.ui_mode == "title":
            if self.menu_index == 0:
                self._reset_game()
                self._setup_tutorial_arena()
                self.ui_mode = "playing"
                self.last_time = time.perf_counter()
            elif self.menu_index == 1:
                self.menu_return_mode = "title"
                self.help_page = 0
                self.ui_mode = "help"
            else:
                self.root.destroy()
        elif self.ui_mode == "paused":
            if self.menu_index == 0:
                self.ui_mode = "playing"
                self.last_time = time.perf_counter()
            elif self.menu_index == 1:
                self.menu_return_mode = "paused"
                self.help_page = 0
                self.ui_mode = "help"
            elif self.menu_index == 2:
                self._open_settings()
            elif self.menu_index == 3:
                self.ui_mode = "title"
                self.menu_index = 0
            else:
                self.root.destroy()

    def _update_enemy_ability(self, enemy, distance, dt, *, allow_charge=True):
        if enemy.behavior == "shield":
            desired = math.atan2(self.py-enemy.y, self.px-enemy.x)
            delta = (desired-enemy.guard_angle+math.pi) % math.tau-math.pi
            angle = enemy.guard_angle + max(-1.4*dt, min(1.4*dt, delta))
            if not self._tank_shield_active(enemy) or not self._shield_closes_on_player(enemy, self.px, self.py, angle):
                enemy.guard_angle = angle
        if enemy.behavior == "healer" and distance < 600 and enemy.ability_cd == 0:
            targets = [other for other in self.enemies if other is not enemy
                       and not other.boss and 0 < other.hp < other.max_hp
                       and (enemy.squad_id is None or other.squad_id == enemy.squad_id)
                       and self._distance(enemy.x, enemy.y, other.x, other.y) < 260
                       and not self._line_blocked(enemy.x, enemy.y, other.x, other.y)]
            if targets:
                target = min(targets, key=lambda other: other.hp/other.max_hp)
                target.hp = min(target.max_hp, target.hp + 15)
                enemy.ability_cd = 5.0
                self._spawn_visual_effect(target.x, target.y, "#79eea4", 8, 35, "#79eea4", 0)
        if enemy.behavior != "charger":
            return False
        if enemy.charge_time > 0:
            duration = min(dt, enemy.charge_time)
            enemy.charge_time = max(0, enemy.charge_time-dt)
            steps = max(1, math.ceil(480*duration/6))
            for _ in range(steps):
                nx = enemy.x + enemy.charge_dx*480*duration/steps
                ny = enemy.y + enemy.charge_dy*480*duration/steps
                if self._blocked(nx, ny, enemy.radius):
                    enemy.charge_time = 0
                    break
                enemy.x, enemy.y = nx, ny
                enemy.moving = True
                if self._distance(self.px, self.py, nx, ny) <= enemy.radius+PLAYER_RADIUS:
                    self._damage_player(enemy.damage+6, "突撃を受けた！", nx, ny, attacker=enemy)
                    enemy.charge_time = 0
                    break
            enemy.walk_time += duration
            return True
        if allow_charge and 130 < distance < 420 and enemy.ability_cd == 0 and not self._line_blocked(enemy.x, enemy.y, self.px, self.py, enemy.radius):
            self._start_enemy_attack(enemy, "charge", 0.8)
            return True
        return False

    def _weapon_stats(self):
        return WEAPONS[getattr(self, "weapon", "sword")]

    def _draw_enemy_forecast(self, enemy, sx, sy):
        """Show melee reach and the actual initial projectile lanes."""
        kind = enemy.pending_attack
        color = ATTACK_FORECAST_COLORS.get(kind, "#d5d9e2")
        if kind == "melee":
            radius = enemy.radius + (130 if enemy.boss else 55)
            # Tk on Windows can ignore stipple on ovals; polygon fills support it.
            points = [
                (sx(enemy.x + dx * radius), sy(enemy.y + dy * radius))
                for dx, dy in MELEE_FORECAST_CIRCLE
            ]
            self.canvas.create_polygon(
                points, fill=color, stipple=ATTACK_FORECAST_STIPPLE, outline="",
            )
        elif kind in {"ranged", "charge"}:
            angle = math.atan2(enemy.aim_y-enemy.y, enemy.aim_x-enemy.x)
            length = 264 if kind == "charge" else RANGED_ENEMY_ATTACK_RANGE
            self.canvas.create_line(sx(enemy.x), sy(enemy.y),
                                    sx(enemy.x+math.cos(angle)*length), sy(enemy.y+math.sin(angle)*length),
                                    fill=color,
                                    width=enemy.radius*2 if kind == "charge" else 16,
                                    stipple=ATTACK_FORECAST_STIPPLE, arrow="last")
        else:
            factory = {"boss_fan": create_fan, "boss_ring": create_ring,
                       "boss_lance": create_lance, "boss_spiral": create_spiral,
                       "boss_wave": create_wave}.get(kind)
            if factory:
                key = (kind, enemy.x, enemy.y, enemy.aim_x, enemy.aim_y,
                       enemy.boss_phase, enemy.radius, enemy.damage)
                if getattr(enemy, "_forecast_key", None) != key:
                    enemy._forecast_shots = factory(enemy, enemy.aim_x, enemy.aim_y)
                    enemy._forecast_key = key
                for shot in enemy._forecast_shots:
                    length = 0.65 if kind == "boss_spiral" else 1.25
                    self.canvas.create_line(sx(shot.x), sy(shot.y),
                                            sx(shot.x+shot.vx*length), sy(shot.y+shot.vy*length),
                                            fill=color,
                                            width=shot.radius*2, stipple=ATTACK_FORECAST_STIPPLE, arrow="last")
        label = "（初期方向・発射後に旋回）" if kind == "boss_spiral" else ""
        self.canvas.create_text(sx(enemy.x), sy(enemy.y)-enemy.radius-48,
                                text=f"発動まで {enemy.windup:.1f}秒{label}", fill=color)

    def _open_settings(self):
        previous_mode = self.ui_mode
        self.ui_mode = "settings"
        self._clear_input()
        dialog = tk.Toplevel(self.root)
        dialog.title("設定")
        dialog.transient(self.root)
        dialog.grab_set()
        difficulty = tk.StringVar(value=self.options.difficulty)
        volume = tk.IntVar(value=self.options.volume)
        shake = tk.BooleanVar(value=self.options.shake)
        tk.Label(dialog, text="難易度（被ダメージ・敵HP・攻撃予告・回復量）").pack(padx=24, pady=8)
        tk.OptionMenu(dialog, difficulty, "やさしい", "標準", "難しい").pack()
        tk.Scale(dialog, from_=0, to=100, orient="horizontal", variable=volume,
                 label="効果音の音量", length=280).pack(pady=8)
        tk.Checkbutton(dialog, text="画面揺れを有効にする", variable=shake).pack()
        tk.Label(dialog, text="キー割り当て：欄を選んでキーを押す\n移動はWASD／矢印キー、F2は設定専用").pack(pady=8)
        entries = {}
        for action, label in (("space", "回避"), ("e", "調べる"), ("q", "武器切替"), ("c", "仲間の指示"), ("v", "ポーション")):
            row = tk.Frame(dialog)
            row.pack(pady=3)
            tk.Label(row, text=label, width=12).pack(side="left")
            value = tk.StringVar(value=next((k for k, v in self.options.bindings.items() if v == action), action))
            field = tk.Entry(row, textvariable=value, state="readonly", width=18)
            field.pack(side="left")
            field.bind("<KeyPress>", lambda event, var=value: (var.set(event.keysym.lower()), "break")[1])
            entries[action] = value

        def close():
            self.ui_mode = previous_mode
            self._clear_input()
            self.last_time = time.perf_counter()
            dialog.destroy()

        def apply():
            keys = [value.get() for value in entries.values()]
            reserved = {"w", "a", "s", "d", "up", "down", "left", "right", "escape", "p", "f2", "return", "r", "n", "g", "x", *DEBUG_KEYS, *map(str, range(1, 10))}
            if len(set(keys)) != len(keys) or any(k in reserved for k in keys):
                messagebox.showerror("キー割り当て", "キーの重複、移動・メニュー用キーは使用できません。", parent=dialog)
                return
            bindings = {action: "unbound_" + action for action in entries}
            bindings.update({value.get(): action for action, value in entries.items()})
            self.options.bindings = bindings
            self.options.difficulty = difficulty.get()
            self.options.volume = volume.get()
            self.options.shake = shake.get()
            if self.options.volume == 0:
                try:
                    import winsound
                    winsound.PlaySound(None, 0)
                except (ImportError, RuntimeError):
                    pass
            close()

        tk.Button(dialog, text="適用して戻る", command=apply).pack(pady=12)
        tk.Button(dialog, text="キャンセル", command=close).pack(pady=4)
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda event: close())

    def _restart(self, new_stage: bool) -> None:
        if not new_stage and getattr(self, "retry_used", False):
            self._say("同じステージへの再挑戦は1回までです。N: 新しい遺跡  Esc: 終了", 999)
            return
        if new_stage:
            self.retry_used = False
        else:
            self.retry_used = True
        seed = None if new_stage else self.stage_seed
        message = (
            "新しい遺跡を生成した。探索を始めよう。"
            if new_stage
            else "同じ遺跡への再挑戦を開始した。"
        )
        self._reset_game(seed, message)

    def _end_options(self) -> str:
        if self.retry_used:
            return "N: 新しい遺跡  Esc: 終了"
        return "R: 再挑戦  N: 新しい遺跡  Esc: 終了"

    def _key_up(self, event: tk.Event) -> None:
        key = event.keysym.lower()
        action = key if key in DEBUG_KEYS else self.options.bindings.get(key, key)
        self.keys.discard(action)

    def _mouse_guard(self, event: tk.Event) -> None:
        if self.ui_mode != "playing" or self.game_over or self._guarding():
            return
        if "shield" not in self.equipment or self.guard_cd or self.dodge_time:
            return
        self.guard_time = 0.0
        self.attack_flash = 0.0
        self.perfect_guard = False
        self.attack_input_until = self.dodge_input_until = 0.0

    def _release_guard(self, event: tk.Event | None = None) -> None:
        if self._guarding():
            self.guard_time = None
            self.guard_cd = 0.0 if self.perfect_guard else GUARD_COOLDOWN
            self.perfect_guard = False

    def _clear_input(self) -> None:
        self._release_guard()
        self.keys.clear()
        self.attack_input_until = self.dodge_input_until = 0.0

    def _aim_with_mouse(self, event: tk.Event) -> None:
        """Turn the player toward the mouse cursor."""
        if self.ui_mode in {"title", "paused"}:
            self._select_menu_with_mouse(event.y)
            return
        if self.ui_mode != "playing" or self._guarding():
            return
        self._set_cursor_aim(event.x, event.y)

    def _aim_at_cursor(self) -> None:
        """Refresh aim even when the cursor stayed still while the player moved."""
        x, y = self.canvas.winfo_pointerxy()
        self._set_cursor_aim(
            x - self.canvas.winfo_rootx(), y - self.canvas.winfo_rooty(),
        )

    def _set_cursor_aim(self, x: float, y: float) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        cam_x = min(max(self.px - width / 2, 0), WORLD_SIZE - width)
        cam_y = min(max(self.py - height / 2, 0), WORLD_SIZE - height)
        mouse_world_x = x + cam_x
        mouse_world_y = y + cam_y
        dx = mouse_world_x - self.px
        dy = mouse_world_y - self.py
        length = math.hypot(dx, dy)
        if length > 1:
            self.facing = (dx / length, dy / length)

    def _mouse_attack(self, event: tk.Event) -> None:
        if self.ui_mode != "playing":
            if self.ui_mode == "help":
                width = self.canvas.winfo_width()
                panel = min(width - 48, 1080)
                offset = event.x - (width - panel) / 2
                if 60 <= event.y <= 100 and 0 <= offset < panel:
                    self.help_page = int(offset * len(HELP_TABS) / panel)
                    return
                self.ui_mode = self.menu_return_mode
                return
            if self._select_menu_with_mouse(event.y):
                self._handle_menu_key("return")
            return
        if self.game_over or self._guarding():
            return
        self.keys.add("mouse_left")
        self._aim_with_mouse(event)
        self._attack()

    def _release_mouse_attack(self, event: tk.Event) -> None:
        self.keys.discard("mouse_left")

    def _select_menu_with_mouse(self, mouse_y: float) -> bool:
        if self.ui_mode == "title":
            start_y = self.canvas.winfo_height() * 0.48
            option_count = 3
        elif self.ui_mode == "paused":
            start_y = 205
            option_count = 5
        else:
            return False
        for index in range(option_count):
            option_y = start_y + index * 58
            if option_y - 25 <= mouse_y <= option_y + 25:
                self.menu_index = index
                return True
        return False

    # ------------------------------------------------------------------
    # Main update loop and movement
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        now = time.perf_counter()
        dt = max(0.0, now - self.last_time)
        self.last_time = now
        if dt > MAX_CATCH_UP_SECONDS:
            # Treat sleep, a debugger stop, or a long window drag as a pause.
            # Never simulate minutes of combat before accepting the next input.
            dt = 0.0
            self._clear_input()
            if self.ui_mode == "playing" and not self.game_over:
                self.ui_mode = "paused"
                self.menu_index = 0
        # Consume elapsed time instead of dropping it on slow frames. Small
        # steps keep a dodge from jumping over a wall during catch-up.
        steps = max(1, math.ceil(dt / 0.025))
        step = dt / steps
        for _ in range(steps):
            if self.hit_stop_time > 0:
                self.hit_stop_time = max(0.0, self.hit_stop_time - step)
                if self.ui_mode == "playing" and not self.game_over:
                    self._update_player_input(step)
                    self._update_boss_gate()
            elif self.ui_mode == "playing" and not self.game_over:
                generation = getattr(self, "stage_seed", None)
                self._update(step)
                if generation != getattr(self, "stage_seed", None):
                    break
            elif self.ui_mode == "playing" and self.ending_message is not None:
                self._update_story(step)
            self._update_effects(step)
        self._draw()
        elapsed = time.perf_counter() - now
        self.root.after(max(1, math.ceil((1 / 60 - elapsed) * 1000)), self._loop)

    def _update(self, dt: float) -> None:
        if self.tutorial_transition_pending:
            self._reset_game(restart_message="訓練を終え、灰の遺跡へ足を踏み入れた。")
            return
        self._update_story(dt)
        self.hurt_invincible = max(0.0, self.hurt_invincible - dt)
        self.interact_cd = max(0.0, self.interact_cd - dt)
        self.guard_effect_time = max(0.0, getattr(self, "guard_effect_time", 0.0) - dt)

        self._update_player_input(dt)
        self._update_tutorial(dt)
        if self.ending_message is not None:
            return

        self._update_boss_gate()
        self._collect_relics()
        self.exploration.update(self.px, self.py, WORLD_SIZE, self._line_blocked,
                                (self.door_open, self.boss_gate_locked))
        if not self._guarding():
            self._interact()
        self._update_ally(dt)
        self._update_ally_bolts(dt)
        if self.ending_message is not None:
            return
        self._update_enemies(dt)
        self._update_projectiles(dt)
        self._check_stairs()

    def _update_tutorial(self, dt: float) -> None:
        """Advance objectives that can be observed from the live game state."""
        if not getattr(self, "tutorial_active", False):
            return
        if self.tutorial_step == 0 and self._distance(
            self.px, self.py, *self.tutorial_start,
        ) >= 70:
            self._advance_tutorial()
        elif self.tutorial_step == TUTORIAL_GUARD_STEP:
            if self.training_blocked:
                if not self._guarding():
                    self._advance_tutorial()
                return
            if self.guard_cd:
                return
            self.training_hit_time -= dt
            if self.training_hit_time > 0:
                return
            self.training_hit_time = TRAINING_HIT_INTERVAL
            # Simulate the impact without taking HP from the trainee.
            self.training_blocked = self._guarding()
            if self.training_blocked and self.guard_time <= PERFECT_GUARD_WINDOW:
                self._award_perfect_guard(self.enemies[0] if self.enemies else None)
            else:
                color = "#77ddff" if self.training_blocked else "#ff9466"
                self._spawn_visual_effect(self.px, self.py, color, 16, 80, color, 0.08)

    def _advance_tutorial(self) -> None:
        self.tutorial_step += 1
        self._play_sound("warning")
        if self.tutorial_step == TUTORIAL_GUARD_STEP:
            self.equipment.add("shield")
            self.training_hit_time = TRAINING_HIT_INTERVAL
            self.training_blocked = False
        elif self.tutorial_step > TUTORIAL_GUARD_STEP:
            self.tutorial_active = False
            self.tutorial_transition_pending = True

    def _skip_tutorial(self) -> None:
        """Leave training at any point and generate a clean first ruin."""
        self.tutorial_active = False
        self.tutorial_transition_pending = True
        self._clear_input()

    def _setup_tutorial_arena(self) -> None:
        """Replace the generated ruin with a safe room used only for training."""
        self.tutorial_active = True
        self.tutorial_step = 0
        self.tutorial_relic_key = None
        self.tutorial_attack_hits = 0
        self.tutorial_transition_pending = False
        self.px, self.py = stage(960), stage(1180)
        self.tutorial_start = (self.px, self.py)
        left, top, right, bottom = stage(560), stage(650), stage(1360), stage(1380)
        thickness = stage(36)
        self.walls = [
            (left, top, right - left, thickness),
            (left, bottom - thickness, right - left, thickness),
            (left, top, thickness, bottom - top),
            (right - thickness, top, thickness, bottom - top),
        ]
        self.reachable_cells = self._reachable_cells(self.walls, door_open=True)
        self.relics = [
            Relic("blade", "訓練用の灰刃", stage(960), stage(900), "#ef6246", 0),
            Relic("lantern", "訓練用の灯火", stage(760), stage(790), "#ffd65c", 0),
        ]
        self.enemies = [
            Enemy("訓練人形", stage(960), stage(1100), 999, 0, 0, 24, "#b89062", cooldown=float("inf")),
        ]
        self.chests = [TreasureChest(stage(1160), stage(790), "attack")]
        self.projectiles = []
        self.ally_bolts = []
        self.allies.clear()
        self.companions.clear()
        self.ally_candidate_name = ""
        self.door_open = True
        self.boss_gate_locked = False
        # The training room is isolated from every randomly rolled stage event.
        self.stage_events = ()
        self.stage_event = "calm"
        self.event_intro_until = 0.0
        self.story_queue.clear()
        self.story_time_left = 0.0
        self.pending_revives.clear()
        self.disabled_altars.clear()
        self.exploration = Exploration()
        self.message = "ここは探索者の訓練室。上の課題を順番に試そう。"
        self.message_until = time.perf_counter() + 5.0

    def _update_player_input(self, dt: float) -> None:
        """Poll the left mouse button each frame, including during hit-stop."""
        self.ally_shield_cd = max(0.0, self.ally_shield_cd - dt)
        self.attack_cd = max(0.0, self.attack_cd - dt)
        self.technique_cd = max(0.0, getattr(self, "technique_cd", 0.0) - dt)
        self.attack_flash = max(0.0, self.attack_flash - dt)
        self.perfect_dodge_boost = max(0.0, getattr(self, "perfect_dodge_boost", 0.0) - dt)
        self.attack_potion_time = max(0.0, getattr(self, "attack_potion_time", 0.0) - dt)
        self._update_player_movement(dt)
        if self._guarding():
            self.guard_time += dt
            return
        self.guard_cd = max(0.0, getattr(self, "guard_cd", 0.0) - dt)
        buffered_attack = getattr(self, "attack_input_until", 0.0) > time.perf_counter()
        if ("mouse_left" in self.keys or buffered_attack) and self.attack_cd == 0:
            self._attack()

    def _update_player_movement(self, dt: float) -> None:
        """Keep movement and dodge responsive even during combat hit-stop."""
        self.dodge_time = max(0.0, self.dodge_time - dt)
        self.dodge_cd = max(0.0, self.dodge_cd - dt)
        if self._guarding():
            return
        dx = float("d" in self.keys or "right" in self.keys) - float("a" in self.keys or "left" in self.keys)
        dy = float("s" in self.keys or "down" in self.keys) - float("w" in self.keys or "up" in self.keys)
        if dx or dy:
            length = math.hypot(dx, dy)
            dx, dy = dx / length, dy / length
            self.facing = (dx, dy)
        buffered_dodge = getattr(self, "dodge_input_until", 0.0) > time.perf_counter()
        if ("space" in self.keys or buffered_dodge) and self.dodge_cd == 0:
            self.dodge_input_until = 0.0
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            cam_x = min(max(self.px - width / 2, 0), WORLD_SIZE - width)
            cam_y = min(max(self.py - height / 2, 0), WORLD_SIZE - height)
            cursor_dx = self.canvas.winfo_pointerx() - self.canvas.winfo_rootx() + cam_x - self.px
            cursor_dy = self.canvas.winfo_pointery() - self.canvas.winfo_rooty() + cam_y - self.py
            length = math.hypot(cursor_dx, cursor_dy)
            self.dodge_direction = (
                (cursor_dx / length, cursor_dy / length) if length > 1 else self.facing
            )
            self.dodge_time = DODGE_DURATION
            self.dodge_cd = DODGE_COOLDOWN - 3 * self._relic_strength("wing")
            self.perfect_dodge_awarded = False
            if getattr(self, "tutorial_active", False) and self.tutorial_step == 3:
                self._advance_tutorial()
            if not getattr(self, "hurt_invincible", 0.0) and self._imminent_dodge_threat():
                self._award_perfect_dodge()
        if self.dodge_time:
            dx, dy = self.dodge_direction
            self.facing = self.dodge_direction
        speed = DODGE_SPEED if self.dodge_time else PLAYER_SPEED
        if dx or dy:
            self._move_player(dx * speed * dt, dy * speed * dt)

    def _imminent_dodge_threat(self) -> bool:
        """Check attacks that would hit the current position within 120 ms."""
        for enemy in self.enemies:
            if (enemy.hp > 0 and enemy.pending_attack == "melee"
                    and 0 < enemy.windup <= PERFECT_DODGE_WINDOW
                    and self._distance(self.px, self.py, enemy.x, enemy.y)
                    <= enemy.radius + (130 if enemy.boss else 55)
                    and not self._line_blocked(enemy.x, enemy.y, self.px, self.py, 3)):
                return True
        threats = [(p.x, p.y, p.vx, p.vy, p.radius, p.life)
                   for p in getattr(self, "projectiles", ())]
        threats.extend((e.x, e.y, e.charge_dx * 480, e.charge_dy * 480,
                        e.radius, e.charge_time)
                       for e in self.enemies if e.hp > 0 and e.charge_time > 0)
        for x, y, vx, vy, radius, life in threats:
            dx, dy = x - self.px, y - self.py
            speed_sq = vx * vx + vy * vy
            if speed_sq == 0 or life <= 0:
                continue
            projection = dx * vx + dy * vy
            overlap = dx * dx + dy * dy - (radius + PLAYER_RADIUS) ** 2
            discriminant = projection * projection - speed_sq * overlap
            if discriminant < 0:
                continue
            impact = max(0.0, (-projection - math.sqrt(discriminant)) / speed_sq)
            if overlap > 0 and projection >= 0:
                continue
            if (impact <= min(PERFECT_DODGE_WINDOW, life)
                    and not self._line_blocked(x, y, x + vx * impact, y + vy * impact, radius)):
                return True
        return False

    def _award_perfect_dodge(self) -> None:
        if getattr(self, "perfect_dodge_awarded", False):
            return
        self.perfect_dodge_awarded = True
        self.dodge_cd = max(0.0, self.dodge_cd - PERFECT_DODGE_REFUND)
        self.perfect_dodge_boost = PERFECT_DODGE_BOOST_DURATION
        self._spawn_visual_effect(self.px, self.py, "#ffe18a", 12, 75, "#fff0bd", 0.06)

    def _move_player(self, dx: float, dy: float) -> None:
        tanks = [enemy for enemy in self.enemies if self._tank_shield_active(enemy)]
        # Use short steps for dodges and knockback, keeping the circle on its side of the arc.
        steps = max(1, math.ceil(max(abs(dx), abs(dy)) / 8))
        step_x, step_y = dx / steps, dy / steps
        for _ in range(steps):
            nx = self.px + step_x
            if (step_x and not self._blocked(nx, self.py, PLAYER_RADIUS)
                    and not any(self._shield_closes_on_player(tank, nx, self.py, tank.guard_angle) for tank in tanks)):
                self.px = nx
            ny = self.py + step_y
            if (step_y and not self._blocked(self.px, ny, PLAYER_RADIUS)
                    and not any(self._shield_closes_on_player(tank, self.px, ny, tank.guard_angle) for tank in tanks)):
                self.py = ny

    def _enemy_position_blocked(self, enemy: Enemy, x: float, y: float) -> bool:
        return self._blocked(x, y, enemy.radius) or (
            self._tank_shield_active(enemy)
            and self._shield_closes_on_player(enemy, self.px - (x - enemy.x), self.py - (y - enemy.y), enemy.guard_angle)
        )

    def _blocked(self, x: float, y: float, radius: float) -> bool:
        for wx, wy, ww, wh in self.walls:
            if wx - radius < x < wx + ww + radius and wy - radius < y < wy + wh + radius:
                return True
        if (
            (not self.door_open or self.boss_gate_locked)
            and stage(760) < x < stage(1160)
            and stage(615) - radius < y < stage(685) + radius
        ):
            return True
        return False

    def _update_boss_gate(self) -> None:
        """Seal the entrance after the player has fully crossed into the arena."""
        if (
            self.door_open
            and not self.boss_gate_locked
            and any(enemy.boss for enemy in self.enemies)
            and stage(760) < self.px < stage(1160)
            and self.py <= stage(615) - PLAYER_RADIUS
            and self._inside_boss_arena(self.px, self.py)
        ):
            self.boss_gate_locked = True
            for index, companion in enumerate(self.companions.values()):
                companion.x = self.px + (index - len(self.companions) / 2) * 24
                companion.y = self.py - 35
                companion.path.clear()
            self._play_sound("warning")
            hint = {
                1: "斬撃をかわし、隙ができた守護者の盾を攻撃しよう。",
                2: "左右の祭壇を調べると、守護者の盾を弱められる。",
                3: "光の波が来たら、石柱の陰へ！",
            }[self.dungeon_number]
            self._say(hint, 4.0)

    def _line_blocked(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        radius: float = 0,
    ) -> bool:
        """Return whether a wall intersects the complete attack path."""
        distance = self._distance(x1, y1, x2, y2)
        steps = max(1, math.ceil(distance / 8))
        for step_number in range(1, steps + 1):
            ratio = step_number / steps
            x = x1 + (x2 - x1) * ratio
            y = y1 + (y2 - y1) * ratio
            if self._blocked(x, y, radius):
                return True
        return False

    def _collect_relics(self) -> None:
        for relic in self.relics:
            if not relic.collected and self._distance(self.px, self.py, relic.x, relic.y) < 45:
                relic.collected = True
                if (getattr(self, "tutorial_active", False)
                        and ((self.tutorial_step == 6 and relic.key == "blade")
                             or (self.tutorial_step == 8 and relic.key == "lantern"))):
                    self.tutorial_relic_key = relic.key
                    self._advance_tutorial()
                self._spawn_visual_effect(
                    relic.x, relic.y, relic.color,
                    particle_count=24, ring_size=105,
                    flash_color="#fff0a6", flash_duration=0.16,
                )
                self.truth += relic.truth
                if (relic.key == "lantern" and self.dungeon_number == 1
                        and not getattr(self, "tutorial_active", False)):
                    self._queue_story(
                        "灯火の小瓶に残った声",
                        "「急いで、広間の奥へ！ 子どもを先に通して！」\n小瓶が灯ると、封印扉の向こうから声がした。",
                        5.5,
                    )
                if relic.key == "blade":
                    self.attack += 12
                if relic.key == "heart":
                    self.skill = "dark"
                if relic.key == "chalice":
                    self.max_hp += 30
                    self.hp += 30
                    if self.dungeon_number == 2:
                        self._queue_story(
                            "命脈の聖杯に残った声",
                            "「一口ずつでいい。みんなの分がある。\n歩けるようになったら、星の印がある扉まで行こう」",
                            5.5,
                        )
                if relic.key == "gauntlet":
                    self.attack += 16
                if relic.key == "wing":
                    self.armor_bonus += 5
                if relic.key == "ember":
                    self.attack += 24
                if relic.key == "ward":
                    self.armor_bonus += 8
                    self._queue_story(
                        "古王の護符に残った記憶",
                        "「星見の間を封じよ。中に残る者の記憶は、護符に収める」\n命令書には、見覚えのある署名があった。",
                        6.0,
                    )
                if relic.key == "dew":
                    self.max_hp += 50
                    self.hp += 50
                self._say(f"遺物「{relic.name}」を入手した。")
        if self._has("lantern") and not self.door_open:
            self.door_open = True
            self._say("灯火が封印を暴き、扉が開いた。")

    def _interact(self) -> None:
        if "e" not in self.keys or self.interact_cd:
            return
        self.interact_cd = 0.6
        if self._deactivate_boss_altar():
            return
        if self._distance(self.px, self.py, stage(960), stage(1660)) < 90:
            self.hp = self.max_hp
            self._spawn_visual_effect(
                stage(960), stage(1660), "#72d8ff",
                particle_count=30, ring_size=135,
                flash_color="#b9efff", flash_duration=0.2,
            )
            self._say("壊れた祠の光が傷を癒やした。")
        elif (
            self.dungeon_number == 1
            and self._has("lantern")
            and not self.inscription_found
            and self._distance(self.px, self.py, *INSCRIPTION_POSITION) < 75
        ):
            self.inscription_found = True
            self.truth += 1
            self._say("隠された碑文を発見した。真相度が上昇。")
            self._queue_story(
                "隠された碑文",
                "「王命により、避難民を広間に留め置く。\n最後の一人が入ったら、内側から扉を封じよ」",
                6.0,
            )
        else:
            chest = self._nearby_chest()
            if chest is not None:
                chest.opened = True
                self.potions[chest.potion] += 1
                self._spawn_visual_effect(chest.x, chest.y, "#ffd581", 12, 55, "#fff0b0", 0.08)
                reward = POTION_NAMES[chest.potion]
                item = chest.equipment
                if item and item not in self.equipment:
                    self.equipment.add(item)
                    if item == "shield":
                        reward += f"と盾（右ボタン長押しで{GUARD_REDUCTION:.0%}軽減、直前防御で無効）"
                    else:
                        reward += f"と{WEAPONS[item][0]}（[{self._action_key('q')}] で切替）"
                self._say(f"宝箱から{reward}を入手した。")
                if getattr(self, "tutorial_active", False) and self.tutorial_step == 10:
                    self._advance_tutorial()

    def _deactivate_boss_altar(self) -> bool:
        if self.dungeon_number != 2 or not self.boss_gate_locked:
            return False
        for index, (x, y) in enumerate(BOSS_ALTARS):
            if (index in self.disabled_altars or self._distance(self.px, self.py, x, y) > 65
                    or self._line_blocked(self.px, self.py, x, y)):
                continue
            self.disabled_altars.add(index)
            for enemy in self.enemies:
                if enemy.boss:
                    # Each altar removes one quarter of the original shield.
                    loss = enemy.max_shield // (5 - len(self.disabled_altars))
                    enemy.max_shield -= loss
                    enemy.shield = max(0, enemy.shield - loss)
            self._spawn_visual_effect(x, y, "#a9dcff", 16, 75, "#d5efff", 0.14)
            self._say(f"祭壇を停止した。守護者のシールドが弱まった（{len(self.disabled_altars)}/2）。")
            if len(self.disabled_altars) == 1:
                self._queue_story(
                    "祭壇に残った声",
                    "「みんな先へ。ここは私が守る。\n戻ってくる者が通れるよう、扉は開けておいてくれ」",
                    5.5,
                )
            return True
        return False

    def _nearby_chest(self) -> TreasureChest | None:
        return next((
            chest for chest in getattr(self, "chests", ())
            if not chest.opened
            and self._distance(self.px, self.py, chest.x, chest.y) <= CHEST_OPEN_RANGE
            and not self._line_blocked(self.px, self.py, chest.x, chest.y)
        ), None)

    def _use_potion(self) -> None:
        if self.potions["dispel"] and self._use_dispel_potion():
            return
        if self.potions["heal"] and self.hp < self.max_hp:
            healing = round(
                HEAL_POTION_HP
                * getattr(self, "options", GameOptions()).healing_multiplier
            )
            healed = min(healing, self.max_hp - self.hp)
            self.potions["heal"] -= 1
            self.hp += healed
            self._spawn_visual_effect(self.px, self.py, "#72efae", 12, 58, "#bfffd8", 0.08)
            self._say(f"回復薬でHPが{healed}回復した。")
        elif self.potions["attack"] and self.attack_potion_time == 0:
            self.potions["attack"] -= 1
            self.attack_potion_time = ATTACK_POTION_DURATION
            self._spawn_visual_effect(self.px, self.py, "#ff9564", 12, 58, "#ffca9c", 0.08)
            self._say(f"{ATTACK_POTION_DURATION:g}秒間、攻撃力が{ATTACK_POTION_BONUS}上昇した。")
            if getattr(self, "tutorial_active", False) and self.tutorial_step == 11:
                self._advance_tutorial()
        elif self.potions["attack"]:
            self._say("攻撃力アップの効果が続いている。")
        elif self.potions["dispel"]:
            self._say("盾封じの薬を使うには、展開中の盾に近づいてください。")
        elif self.potions["heal"]:
            self._say("HPは満タンです。")
        else:
            self._say("ポーションを持っていない。")

    def _use_dispel_potion(self) -> bool:
        tanks = (enemy for enemy in self.enemies if self._tank_shield_active(enemy)
                 and self._distance(self.px, self.py, enemy.x, enemy.y) <= DISPEL_POTION_RANGE
                 and not self._line_blocked(self.px, self.py, enemy.x, enemy.y))
        tank = min(tanks, key=lambda enemy: self._shield_clearance(enemy, self.px, self.py, enemy.guard_angle),
                   default=None)
        if tank is None:
            return False
        self.potions["dispel"] -= 1
        tank.shield_disabled_time = DISPEL_POTION_DURATION
        self._spawn_visual_effect(tank.x, tank.y, "#d7a6ff", 18, 90, "#ecd2ff", 0.12)
        self._say(f"盾封じの薬で廃騎士の盾を{DISPEL_POTION_DURATION:g}秒間無効化した！")
        return True

    # ------------------------------------------------------------------
    # Ally behavior
    # ------------------------------------------------------------------

    def _update_ally(self, dt: float) -> None:
        if self.ally_candidate_name and self._distance(
            self.px, self.py, self.ally_candidate_x, self.ally_candidate_y,
        ) < 60:
            joined_name = self.ally_candidate_name
            self.allies.add(joined_name)
            self.companions[joined_name] = Companion(
                joined_name, self.ally_candidate_x, self.ally_candidate_y,
            )
            self.ally_candidate_name = ""
            self.has_ally = True
            self.truth += 1
            self._say(f"{joined_name}が仲間になった。")
            if joined_name == "ミラ":
                self._queue_story(
                    "ミラ",
                    "「封印扉を見てきたんだけど、鍵穴がこっち側にないの。\nいったい誰が、あの扉を閉めたんだろう？」",
                    5.5,
                )
            elif joined_name == "灰騎士レオン":
                self._queue_story(
                    "灰騎士レオン",
                    "「あの夜、私はここの見張りだった。\n避難してきた子に水を取りに行くと約束した。だが、戻ると誰もいなかった」",
                    6.5,
                )
            elif joined_name == "星詠みノア":
                self._queue_story(
                    "星詠みノア",
                    "「子どもたちは星見の間の裏口から逃がしたわ。\nでも、残った人たちの声は今もこの部屋から聞こえる」",
                    6.0,
                )
        if not self.has_ally:
            return
        companions = [self.companions[name] for name in sorted(self.companions)]
        for index, companion in enumerate(companions):
            angle = math.tau * index / max(1, len(companions))
            command = getattr(self, "ally_command", "follow")
            distance = 32 if command == "guard" else ALLY_FOLLOW_DISTANCE
            target_x = self.px + math.cos(angle) * distance
            target_y = self.py + math.sin(angle) * distance
            if command == "attack":
                targets = self._companion_targets(companion, 520, from_player=True)
                if targets:
                    enemy = min(targets, key=lambda e: self._distance(companion.x, companion.y, e.x, e.y))
                    spacing = {"ミラ": 170, "灰騎士レオン": 90, "星詠みノア": 260}.get(companion.name, 170)
                    dx, dy = companion.x - enemy.x, companion.y - enemy.y
                    length = max(1, math.hypot(dx, dy))
                    target_x, target_y = enemy.x + dx / length * spacing, enemy.y + dy / length * spacing
            self._update_one_companion(companion, target_x, target_y, dt)

    def _companion_targets(self, companion, attack_range, *, from_player=False):
        command = getattr(self, "ally_command", "follow")
        x, y = (self.px, self.py) if from_player else (companion.x, companion.y)
        return [enemy for enemy in self.enemies
                if enemy.hp > 0 and (not enemy.boss or self.door_open)
                and self._distance(x, y, enemy.x, enemy.y) < attack_range
                and (command != "guard" or self._distance(self.px, self.py, enemy.x, enemy.y) <= 200)
                and not self._line_blocked(companion.x, companion.y, enemy.x, enemy.y, 4)]

    def _update_one_companion(
        self, companion: Companion, target_x: float, target_y: float, dt: float,
    ) -> None:
        """Advance timers, follow movement, animation state, and combat for one ally."""
        companion.pose_time = max(0.0, companion.pose_time - dt)
        companion.cooldown = max(0.0, companion.cooldown - dt)
        companion.path_timer = max(0.0, companion.path_timer - dt)

        old_x, old_y = companion.x, companion.y
        self._update_companion_movement(companion, target_x, target_y, dt)
        dx, dy = companion.x - old_x, companion.y - old_y
        companion.moving = math.hypot(dx, dy) > 0.15
        if companion.moving:
            self._update_companion_facing(companion, dx, dy, dt)
            companion.walk_time += dt
        else:
            companion.walk_time = 0.0
        if companion.cooldown == 0:
            self._perform_companion_action(companion)

    @staticmethod
    def _update_companion_facing(
        companion: Companion, dx: float, dy: float, dt: float,
    ) -> None:
        """Change direction only after it stays stable, avoiding left/right flicker."""
        desired = (
            ("right" if dx > 0 else "left")
            if abs(dx) > abs(dy)
            else ("down" if dy > 0 else "up")
        )
        if desired == companion.facing:
            companion.facing_candidate = ""
            companion.facing_candidate_time = 0.0
            return
        if desired != companion.facing_candidate:
            companion.facing_candidate = desired
            companion.facing_candidate_time = 0.0
        companion.facing_candidate_time += dt
        if companion.facing_candidate_time >= ALLY_FACING_CONFIRM_SECONDS:
            companion.facing = desired
            companion.facing_candidate = ""
            companion.facing_candidate_time = 0.0

    def _update_companion_movement(
        self, companion: Companion, target_x: float, target_y: float, dt: float,
    ) -> None:
        if not self._line_blocked(companion.x, companion.y, target_x, target_y, 18):
            companion.path.clear()
            self._move_ally_toward(companion, target_x, target_y, dt)
            return
        if companion.path_timer == 0:
            companion.path = self._find_ally_path(companion, target_x, target_y)
            companion.path_timer = 0.35
        if companion.path:
            for index in range(len(companion.path) - 1, 0, -1):
                if not self._line_blocked(companion.x, companion.y, *companion.path[index], 18):
                    del companion.path[:index]
                    break
            waypoint_x, waypoint_y = companion.path[0]
            if self._distance(companion.x, companion.y, waypoint_x, waypoint_y) < 14:
                companion.path.pop(0)
            if companion.path:
                self._move_ally_toward(companion, *companion.path[0], dt)

    def _player_shield_capacity(self) -> int:
        """Start at 20 shield points and add 5 per additional ally."""
        if not self.allies:
            return 0
        return ALLY_SHIELD_AMOUNT + ALLY_SHIELD_PER_EXTRA_ALLY * (len(self.allies) - 1)

    def _perform_companion_action(self, companion: Companion) -> None:
        command = getattr(self, "ally_command", "follow")
        can_support = (self._distance(companion.x, companion.y, self.px, self.py) <= 240
                       and not self._line_blocked(companion.x, companion.y, self.px, self.py, 4))
        if companion.name == "ミラ" and self.hp <= self.max_hp * 0.55 and can_support:
            healed = min(14, self.max_hp - self.hp)
            self.hp += healed
            companion.cooldown = companion.cooldown_max = 4.0
            companion.pose, companion.pose_time = "heal", 0.45
            self._spawn_visual_effect(
                self.px, self.py, "#72efae", 12, 58, "#bfffd8", 0.08,
            )
            return
        if (
            command != "attack"
            and
            self.player_shield == 0 and self.ally_shield_cd == 0
            and self._distance(companion.x, companion.y, self.px, self.py) <= 240
            and not self._line_blocked(companion.x, companion.y, self.px, self.py, 4)
        ):
            self.player_shield = self._player_shield_capacity()
            companion.cooldown = companion.cooldown_max = 1.0
            companion.pose, companion.pose_time = "heal", 0.45
            self._spawn_visual_effect(
                self.px, self.py, "#70dfff", 12, 60, "#c9f6ff", 0.08,
            )
            return
        ranges = {"ミラ": 250, "灰騎士レオン": 150, "星詠みノア": 380}
        damages = {"ミラ": 8, "灰騎士レオン": 18, "星詠みノア": 13}
        cooldowns = {"ミラ": 2.0, "灰騎士レオン": 1.15, "星詠みノア": 2.35}
        attack_range = ranges.get(companion.name, 250)
        targets = self._companion_targets(companion, attack_range)
        if not targets:
            return
        target = min(
            targets,
            key=lambda enemy: self._distance(
                self.px if command == "guard" else companion.x,
                self.py if command == "guard" else companion.y, enemy.x, enemy.y),
        )
        damage = damages.get(companion.name, 8)
        if companion.name == "ミラ" and self.skill == "lantern":
            damage += 6
        self.ally_bolts.append(AllyBolt(companion.x, companion.y, target, damage))
        companion.pose, companion.pose_time = "attack", 0.45
        companion.cooldown = companion.cooldown_max = cooldowns.get(companion.name, 2.0)

    def _find_ally_path(
        self, companion: Companion, target_x: float, target_y: float,
    ) -> list[tuple[float, float]]:
        """Find a short collision-safe grid path around walls using A*."""
        return find_path(
            (companion.x, companion.y),
            (target_x, target_y),
            self._blocked,
            WORLD_SIZE,
        )

    def _update_ally_bolts(self, dt: float) -> None:
        for bolt in self.ally_bolts[:]:
            bolt.life -= dt
            if bolt.life <= 0 or bolt.target not in self.enemies:
                self.ally_bolts.remove(bolt)
                continue
            dx, dy = bolt.target.x - bolt.x, bolt.target.y - bolt.y
            distance = math.hypot(dx, dy)
            remaining = max(0.0, distance - bolt.target.radius - 8)
            travel = min(remaining, bolt.speed * dt)
            old_x, old_y = bolt.x, bolt.y
            bolt.x += dx / max(1.0, distance) * travel
            bolt.y += dy / max(1.0, distance) * travel
            if self._line_blocked(old_x, old_y, bolt.x, bolt.y, 4):
                self.ally_bolts.remove(bolt)
                continue
            guard_hit = self._intercepting_shield(old_x, old_y, bolt.x, bolt.y, bolt.target)
            if guard_hit is not None:
                self._show_shield_block(guard_hit)
                self.ally_bolts.remove(bolt)
                continue
            if travel == remaining:
                self._damage_enemy(bolt.target, bolt.damage)
                self._spawn_visual_effect(
                    bolt.target.x, bolt.target.y, "#8de7ff", 6, 28, "#c9f6ff", 0.03,
                )
                self.ally_bolts.remove(bolt)
                self._remove_dead()

    def _move_ally_toward(
        self, companion: Companion, target_x: float, target_y: float, dt: float,
    ) -> None:
        """Move the ally without tunnelling into or through walls."""
        radius = 18.0
        if self._blocked(companion.x, companion.y, radius):
            self._recover_ally_from_wall(companion, radius)

        dx = (target_x - companion.x) * min(1.0, dt * 5.0)
        dy = (target_y - companion.y) * min(1.0, dt * 5.0)
        steps = max(1, math.ceil(math.hypot(dx, dy) / 8.0))
        step_x, step_y = dx / steps, dy / steps
        for _ in range(steps):
            next_x = companion.x + step_x
            if not self._blocked(next_x, companion.y, radius):
                companion.x = next_x
            next_y = companion.y + step_y
            if not self._blocked(companion.x, next_y, radius):
                companion.y = next_y

    def _recover_ally_from_wall(self, companion: Companion, radius: float) -> None:
        """Place an already-overlapping ally at the nearest open position."""
        origin_x, origin_y = companion.x, companion.y
        for distance in range(8, 169, 8):
            for direction in range(16):
                angle = math.tau * direction / 16
                x = origin_x + math.cos(angle) * distance
                y = origin_y + math.sin(angle) * distance
                if not self._blocked(x, y, radius):
                    companion.x, companion.y = x, y
                    return

        if not self._blocked(self.px, self.py, radius):
            companion.x, companion.y = self.px, self.py

    # ------------------------------------------------------------------
    # Enemy and boss behavior
    # ------------------------------------------------------------------

    def _update_enemies(self, dt: float) -> None:
        self._update_enemy_revives(dt)
        difficulty = getattr(self, "options", GameOptions()).difficulty
        dungeon = getattr(self, "dungeon_number", 2)
        attack_limit = (1, 2, 3)[min(2, max(0, dungeon - 1))]
        if difficulty == "難しい":
            attack_limit += 1
        if "boss_command" in self.stage_events and self.boss_gate_locked:
            self.boss_summon_timer = max(0.0, self.boss_summon_timer - dt)
            if self.boss_summon_timer == 0:
                self._summon_boss_reinforcements()
                self.boss_summon_timer = 12.0 if "twin_boss" in self.stage_events else 9.0
        active_squads = self._active_enemy_squads()
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            if enemy.shield_disabled_time > 0:
                remaining = enemy.shield_disabled_time - dt
                # Wait for the player to clear the arc before restoring it.
                if remaining <= 0 and self._shield_clearance(enemy, self.px, self.py, enemy.guard_angle) < TANK_SHIELD_PLAYER_CLEARANCE:
                    remaining = enemy.shield_disabled_time
                enemy.shield_disabled_time = max(0.0, remaining)
            enemy.ability_cd = max(0.0, enemy.ability_cd - dt)
            enemy.cooldown = max(0.0, enemy.cooldown - dt)
            enemy.attack_pose_time = max(0.0, enemy.attack_pose_time - dt)
            enemy.moving = False
            if enemy.stagger_time > 0:
                enemy.stagger_time = max(0.0, enemy.stagger_time - dt)
                continue
            if enemy.boss and not self.door_open:
                continue
            if (
                enemy.boss
                and enemy.hp <= enemy.max_hp / 2
                and enemy.boss_phase == 1
            ):
                enemy.boss_phase = 2
                enemy.hp = enemy.max_hp
                enemy.shield = enemy.max_shield
                event_speed = self._event_enemy_multipliers(set(self.stage_events))[2]
                enemy.speed = 88 * (1.0 + (self.dungeon_number - 1) * 0.10) * event_speed
                enemy.cooldown = 0.7
                self._spawn_visual_effect(
                    enemy.x, enemy.y, "#df65ff", 30, 135, "#b22cff", 0.22,
                )
                self._start_screen_shake(0.45, 15)
                self._play_sound("phase")
            if enemy.windup > 0:
                enemy.windup = max(0.0, enemy.windup - dt)
                if enemy.windup == 0:
                    self._release_enemy_attack(enemy)
                continue
            distance = self._distance(self.px, self.py, enemy.x, enemy.y)
            can_begin_attack = (
                enemy.boss
                or sum(other.windup > 0 for other in self.enemies if not other.boss) < attack_limit
            )
            grouped = enemy.squad_id is not None
            active = not grouped or enemy.squad_id in active_squads
            frontline = active_squads.get(enemy.squad_id)
            allow_charge = active and can_begin_attack and (frontline is None or frontline is enemy or
                                       self._distance(self.px, self.py, frontline.x, frontline.y) < 230)
            if self._update_enemy_ability(enemy, distance, dt, allow_charge=allow_charge) or not active:
                continue
            # Keep the boss's full move set available at the edge of melee
            # range. Only a true point-blank approach forces a melee cleave.
            boss_special_min_range = enemy.radius + 60
            if (
                enemy.boss
                and can_begin_attack
                and boss_special_min_range < distance < 680
                and not enemy.cooldown
            ):
                attack_pool = self._boss_attack_pool(enemy)
                choices = [
                    attack for attack in attack_pool
                    if attack != enemy.last_boss_attack
                ]
                attack_type = self.rng.choice(choices)
                enemy.last_boss_attack = attack_type
                windup = {
                    "boss_fan": 0.8,
                    "boss_ring": 1.05,
                    "boss_lance": 0.58,
                    "boss_spiral": 1.15,
                    "boss_wave": 0.9,
                }[attack_type]
                if enemy.boss_phase == 2:
                    windup *= 0.8
                self._start_enemy_attack(enemy, attack_type, windup)
                continue
            elif (can_begin_attack and enemy.ranged and 150 < distance < RANGED_ENEMY_ATTACK_RANGE and not enemy.cooldown
                  and (not grouped or not self._line_blocked(enemy.x, enemy.y, self.px, self.py))):
                self._start_enemy_attack(enemy, "ranged", 0.58)
                continue
            if grouped:
                target = self._squad_movement_target(enemy, frontline, distance)
                if target is not None:
                    self._move_enemy_toward(enemy, *target, dt, slide=True)
            elif enemy.ranged:
                if 230 < distance < RANGED_ENEMY_SIGHT_RANGE and (
                    distance < 360 or not self._line_blocked(enemy.x, enemy.y, self.px, self.py)
                ):
                    self._move_enemy_toward(enemy, self.px, self.py, dt)
            elif 0 < distance < 360:
                self._move_enemy_toward(enemy, self.px, self.py, dt)
            distance = self._distance(self.px, self.py, enemy.x, enemy.y)
            # The boss cleave covers the player's melee range.  Previously the
            # 55px reach left a safe ring where the player could orbit and hit
            # the boss without ever provoking an attack.
            melee_reach = 120 if enemy.boss else 55
            if (can_begin_attack and distance <= enemy.radius + melee_reach and not enemy.cooldown
                    and (not grouped or not self._line_blocked(enemy.x, enemy.y, self.px, self.py))):
                self._start_enemy_attack(enemy, "melee", 0.38 if not enemy.boss else 0.55)
        self._separate_enemies()

    def _active_enemy_squads(self) -> dict[int, Enemy | None]:
        """Share player sightings and pick a living front-line enemy for each squad."""
        squads: dict[int, list[Enemy]] = {}
        for enemy in self.enemies:
            if enemy.squad_id is not None and enemy.hp > 0:
                squads.setdefault(enemy.squad_id, []).append(enemy)
        active = {}
        for squad_id, members in squads.items():
            if any(self._distance(member.x, member.y, self.px, self.py) < (RANGED_ENEMY_SIGHT_RANGE if member.ranged else 420)
                   and not self._line_blocked(member.x, member.y, self.px, self.py)
                   for member in members):
                frontline = [member for member in members if member.behavior != "healer" and not member.ranged]
                active[squad_id] = next((member for member in frontline if member.behavior == "shield"),
                                        frontline[0] if frontline else None)
        return active

    def _squad_movement_target(
        self, enemy: Enemy, frontline: Enemy | None, distance: float,
    ) -> tuple[float, float] | None:
        if enemy is frontline:
            if distance > enemy.radius + PLAYER_RADIUS + 12:
                return self.px, self.py
            return None

        ranged = enemy.ranged
        healer = enemy.behavior == "healer"
        if frontline is None:
            if distance == 0:
                return None
            spacing = 250 if ranged else 145
            return (self.px + (enemy.x - self.px) / distance * spacing,
                    self.py + (enemy.y - self.py) / distance * spacing)

        dx, dy = self.px - frontline.x, self.py - frontline.y
        front_distance = max(1.0, math.hypot(dx, dy))
        fx, fy = dx / front_distance, dy / front_distance
        flank = enemy.squad_flank
        if ranged:
            depth, lateral = -160, 50 * (flank or 1)
        elif healer:
            depth, lateral = -105, -30
        elif flank:
            depth, lateral = (34 if front_distance < 135 else -28), 58 * flank
        else:
            depth, lateral = -65, 52
        return frontline.x + fx * depth + fy * lateral, frontline.y + fy * depth - fx * lateral

    def _move_enemy_toward(self, enemy: Enemy, x: float, y: float, dt: float, *, slide: bool = False) -> None:
        dx, dy = x - enemy.x, y - enemy.y
        distance = math.hypot(dx, dy)
        if distance <= (10 if slide else 0):
            return
        scale = min(enemy.speed * dt / distance, 1.0)
        nx, ny = enemy.x + dx * scale, enemy.y + dy * scale
        if self._enemy_position_blocked(enemy, nx, ny):
            if not slide:
                return
            if self._enemy_position_blocked(enemy, nx, enemy.y):
                nx = enemy.x
            if self._enemy_position_blocked(enemy, nx, ny):
                ny = enemy.y
        enemy.moving = self._distance(enemy.x, enemy.y, nx, ny) > 0.001
        enemy.x, enemy.y = nx, ny
        if enemy.moving:
            enemy.walk_time += dt

    def _update_enemy_revives(self, dt: float) -> None:
        """Return contracted normal enemies once after a short delay."""
        for index in range(len(self.pending_revives) - 1, -1, -1):
            enemy, timer = self.pending_revives[index]
            timer -= dt
            if timer > 0:
                self.pending_revives[index] = (enemy, timer)
                continue
            self.pending_revives.pop(index)
            revive_ratio = 0.35 if "swarm" in self.stage_events else 0.5
            enemy.hp = max(1, round(enemy.max_hp * revive_ratio))
            enemy.cooldown = 0.8
            enemy.windup = 0.0
            enemy.pending_attack = ""
            enemy.charge_time = 0.0
            enemy.ability_cd = max(enemy.ability_cd, 0.8)
            self.enemies.append(enemy)
            self._spawn_visual_effect(
                enemy.x, enemy.y, "#79e0a1", 16, 72, "#b9ffd1", 0.12,
            )

    def _summon_boss_reinforcements(self) -> None:
        """Summon a full squad when the arena and the active-enemy cap allow it."""
        bosses = [enemy for enemy in self.enemies if enemy.boss]
        summoned_count = sum(enemy.summoned for enemy in self.enemies)
        twin_command = "twin_boss" in self.stage_events
        summon_cap = 6 if twin_command else 10
        roles = ("shield", "healer", "soldier")
        if not bosses or summoned_count + len(roles) > summon_cap:
            return
        tier = self.dungeon_number - 1
        event_hp, event_damage, event_speed = self._event_enemy_multipliers(set(self.stage_events))
        hp_scale = (1.0 + tier * 0.70) * event_hp
        damage_scale = (1.0 + tier * 0.40) * event_damage
        speed_scale = (1.0 + tier * 0.10) * event_speed
        index = getattr(self, "boss_summon_index", 0)
        boss = bosses[index % len(bosses)]
        for distance in (155, 225):
            for step in range(8):
                angle = (step + index) * math.pi / 4
                x, y = boss.x + math.cos(angle) * distance, boss.y + math.sin(angle) * distance
                slots = self._squad_slots(x, y, roles)
                if slots is None:
                    continue
                squad = self._build_squad(roles, slots, (hp_scale, damage_scale, speed_scale),
                                          squad_id=-index - 1, summoned=True)
                tank = squad[0]
                if self._shield_clearance(tank, self.px, self.py, tank.guard_angle) < TANK_SHIELD_PLAYER_CLEARANCE:
                    continue
                if any(not self._inside_boss_chamber(member.x, member.y, -member.radius)
                       or self._distance(member.x, member.y, self.px, self.py) < member.radius + PLAYER_RADIUS
                       or any(self._distance(member.x, member.y, enemy.x, enemy.y) < member.radius + enemy.radius
                              for enemy in self.enemies) for member in squad):
                    continue
                self.enemies.extend(squad)
                self.boss_summon_index = index + 1
                for member in squad:
                    self._spawn_visual_effect(member.x, member.y, "#f0a35b", 12, 58, "#ffd19a", 0.1)
                return

    def _boss_attack_pool(self, enemy: Enemy) -> list[str]:
        """Retain earlier attacks and unlock one more in each second phase."""
        attacks = ["boss_fan", "boss_ring", "boss_lance", "boss_wave", "boss_spiral"]
        tier = min(3, max(1, self.dungeon_number))
        count = tier + 1 + (enemy.boss_phase >= 2)
        return attacks[:count]

    def _start_enemy_attack(self, enemy: Enemy, attack_type: str, windup: float) -> None:
        difficulty = getattr(self, "options", GameOptions())
        dungeon = min(3, max(1, getattr(self, "dungeon_number", 2)))
        stage_warning = (1.25, 1.0, 0.90)[dungeon - 1]
        squad_warning = 1.0 - 0.10 * getattr(enemy, "progression", 0.0)
        windup *= difficulty.windup_multiplier * stage_warning * squad_warning
        enemy.pending_attack = attack_type
        enemy.windup = enemy.windup_max = windup
        enemy.aim_x, enemy.aim_y = self.px, self.py
        if attack_type == "boss_spiral":
            enemy.spiral_shots_remaining = 4
        if attack_type.startswith("boss_"):
            self._play_sound("warning")

    def _release_enemy_attack(self, enemy: Enemy) -> None:
        attack_type = enemy.pending_attack
        if attack_type == "charge":
            distance = max(1, self._distance(enemy.x, enemy.y, enemy.aim_x, enemy.aim_y))
            enemy.charge_dx = (enemy.aim_x - enemy.x) / distance
            enemy.charge_dy = (enemy.aim_y - enemy.y) / distance
            enemy.charge_time = 0.55
            enemy.pending_attack = ""
            enemy.cooldown = enemy.ability_cd = 3.5
            return
        if enemy.boss:
            self._play_sound("boss_melee" if attack_type == "melee" else attack_type)
            enemy.attack_pose = attack_type
            enemy.attack_pose_time = 0.25
        elif attack_type in ("melee", "ranged"):
            self._play_sound(f"enemy_{attack_type}")
        enemy.pending_attack = ""
        if attack_type == "melee":
            enemy.cooldown = 0.8 if enemy.boss else 1.1
            melee_reach = 130 if enemy.boss else 55
            if (
                self._distance(self.px, self.py, enemy.x, enemy.y) <= enemy.radius + melee_reach
                and not self._line_blocked(enemy.x, enemy.y, self.px, self.py, 3)
            ):
                self._damage_player(
                    enemy.damage, f"{enemy.name}の攻撃！", enemy.x, enemy.y, attacker=enemy,
                )
        elif attack_type == "ranged":
            self._fire_projectile(enemy, enemy.aim_x, enemy.aim_y)
            enemy.cooldown = 1.7
        elif attack_type == "boss_fan":
            self._fire_boss_volley(enemy, enemy.aim_x, enemy.aim_y)
            enemy.cooldown = 0.95 if enemy.boss_phase == 2 else 1.5
        elif attack_type == "boss_ring":
            self._fire_boss_ring(enemy, enemy.aim_x, enemy.aim_y)
            enemy.cooldown = 1.15 if enemy.boss_phase == 2 else 1.8
        elif attack_type == "boss_lance":
            self._fire_boss_lance(enemy, enemy.aim_x, enemy.aim_y)
            enemy.cooldown = 0.85 if enemy.boss_phase == 2 else 1.3
        elif attack_type == "boss_spiral":
            self._fire_boss_spiral(enemy, enemy.aim_x, enemy.aim_y)
            enemy.spiral_shots_remaining -= 1
            if enemy.spiral_shots_remaining > 0:
                enemy.pending_attack = "boss_spiral"
                enemy.windup = enemy.windup_max = 0.22
                enemy.aim_x, enemy.aim_y = self.px, self.py
            else:
                enemy.cooldown = 1.45
        elif attack_type == "boss_wave":
            self._fire_boss_wave(enemy, enemy.aim_x, enemy.aim_y)
            enemy.cooldown = 1.2

    def _guarding(self) -> bool:
        return getattr(self, "guard_time", None) is not None

    def _award_perfect_guard(self, attacker: Enemy | None) -> None:
        if attacker is not None and attacker.hp > 0:
            attacker.stagger_time = GUARD_STAGGER
            attacker.moving = False
            attacker.windup = attacker.charge_time = attacker.attack_pose_time = 0.0
            attacker.pending_attack = attacker.attack_pose = ""
            attacker.spiral_shots_remaining = 0
        if not self.perfect_guard:
            self.perfect_guard = True
            self.guard_effect_time = 0.75
            self._spawn_visual_effect(self.px, self.py, "#ffda61", 32, 125, "#fff2b0", 0.12)

    def _damage_player(
        self,
        base_damage: int,
        source: str,
        source_x: float | None = None,
        source_y: float | None = None,
        *,
        invincibility_duration: float = 0.55,
        attacker: Enemy | None = None,
    ) -> None:
        if self.dodge_time:
            if (DODGE_DURATION - self.dodge_time <= PERFECT_DODGE_WINDOW
                    and self.hurt_invincible <= 0):
                self._award_perfect_dodge()
            return
        if self.hurt_invincible > 0 or getattr(self, "debug_invincible", False):
            return
        if self._guarding() and self.guard_time <= PERFECT_GUARD_WINDOW:
            self._award_perfect_guard(attacker)
            return
        guard = (
            (5 if self.has_ally else 0)
            + (3 if "灰騎士レオン" in self.allies else 0)
            + self.armor_bonus
            + self._relic_amount("lantern", 4)
            + self._relic_amount("wing", 7)
        )
        if self._relic_strength("ward"):
            guard += self._relic_amount("ward", 18 if self.hp * 2 <= self.max_hp else 10)
        base_damage = round(base_damage * getattr(self, "options", GameOptions()).damage_multiplier)
        damage = max(2, base_damage - guard)
        if self._guarding():
            damage = round(damage * (1 - GUARD_REDUCTION))
        absorbed = min(self.player_shield, damage)
        self.player_shield -= absorbed
        if absorbed > 0 and self.player_shield == 0:
            self.ally_shield_cd = ALLY_SHIELD_COOLDOWN
        hp_damage = damage - absorbed
        self.hp = max(0, self.hp - hp_damage)
        self.hurt_invincible = invincibility_duration
        self.hit_stop_time = max(self.hit_stop_time, 0.045)
        self._start_screen_shake(0.18, 11)
        self._play_sound("hurt")
        if source_x is not None and source_y is not None:
            self._knockback_player(source_x, source_y, 34)
        if self.hp == 0:
            self.game_over = True
            self._say(f"灰の中に倒れた。{self._end_options()}", 999)

    @staticmethod
    def _damage_enemy(enemy: Enemy, damage: int) -> tuple[int, int]:
        """Apply damage to an enemy's shield before reducing its HP."""
        shield_damage = min(enemy.shield, damage)
        enemy.shield -= shield_damage
        hp_damage = damage - shield_damage
        enemy.hp = max(0, enemy.hp - hp_damage)
        return shield_damage, hp_damage

    def _fire_projectile(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        speed = RANGED_ENEMY_PROJECTILE_SPEED
        distance = max(1.0, self._distance(enemy.x, enemy.y, target_x, target_y))
        dx = (target_x - enemy.x) / distance
        dy = (target_y - enemy.y) / distance
        muzzle_offset = enemy.radius + 10
        self.projectiles.append(Projectile(
            enemy.x + dx * muzzle_offset,
            enemy.y + dy * muzzle_offset,
            dx * speed,
            dy * speed,
            enemy.damage,
            life=(RANGED_ENEMY_ATTACK_RANGE - muzzle_offset) / speed,
            attacker=enemy,
        ))

    def _fire_boss_volley(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        """Fire a widening fan; below half HP the boss fires five shots."""
        self.projectiles.extend(create_fan(enemy, target_x, target_y))

    def _fire_boss_ring(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        """Fire projectiles in every direction, rotated toward the player."""
        self.projectiles.extend(create_ring(enemy, target_x, target_y))

    def _fire_boss_lance(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        """Fire a tight sequence of aimed shots with different speeds."""
        self.projectiles.extend(create_lance(enemy, target_x, target_y))

    def _fire_boss_spiral(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        self.projectiles.extend(create_spiral(enemy, target_x, target_y))

    def _fire_boss_wave(self, enemy: Enemy, target_x: float, target_y: float) -> None:
        self.projectiles.extend(create_wave(enemy, target_x, target_y))

    def _separate_enemies(self) -> None:
        """Push overlapping enemies apart without moving them through walls."""
        if len(self.enemies) < 2:
            return
        cell_size = max(enemy.radius for enemy in self.enemies) * 2 + 6
        cells = {}

        def cell(enemy):
            return math.floor(enemy.x / cell_size), math.floor(enemy.y / cell_size)

        for index, enemy in enumerate(self.enemies):
            cells.setdefault(cell(enemy), set()).add(index)

        def nearby(first, after):
            cx, cy = cell(first)
            return {index
                    for x in range(cx - 1, cx + 2)
                    for y in range(cy - 1, cy + 2)
                    for index in cells.get((x, y), ())
                    if index > after}

        for index, first in enumerate(self.enemies):
            first_cell = cell(first)
            pending = sorted(nearby(first, index), reverse=True)
            while pending:
                second_index = pending.pop()
                second = self.enemies[second_index]
                dx, dy = second.x - first.x, second.y - first.y
                minimum = first.radius + second.radius + 6
                # Most pairs are far apart; avoid a square root for each pair.
                if dx * dx + dy * dy >= minimum * minimum:
                    continue
                distance = math.hypot(dx, dy)
                if distance < 0.001:
                    angle = self.rng.random() * math.tau
                    ux, uy = math.cos(angle), math.sin(angle)
                    push = minimum / 2
                else:
                    ux, uy = dx / distance, dy / distance
                    push = (minimum - distance) / 2
                first_x, first_y = first.x - ux * push, first.y - uy * push
                second_x, second_y = second.x + ux * push, second.y + uy * push
                if not self._enemy_position_blocked(first, first_x, first_y):
                    first.x, first.y = first_x, first_y
                    # A push can bring another pair into range in this pass.
                    # Keep the original list order, including those new pairs.
                    pending = sorted(set(pending) | nearby(first, second_index), reverse=True)
                if not self._enemy_position_blocked(second, second_x, second_y):
                    old_cell = cell(second)
                    second.x, second.y = second_x, second_y
                    new_cell = cell(second)
                    if old_cell != new_cell:
                        cells[old_cell].remove(second_index)
                        cells.setdefault(new_cell, set()).add(second_index)
            new_cell = cell(first)
            if first_cell != new_cell:
                cells[first_cell].remove(index)
                cells.setdefault(new_cell, set()).add(index)

    def _update_projectiles(self, dt: float) -> None:
        # Compact once instead of searching/shifting the list for every removal.
        survivors = []
        for projectile in self.projectiles:
            projectile.life -= dt
            old_x, old_y = projectile.x, projectile.y
            if projectile.turn_rate:
                turn = projectile.turn_rate * dt
                cos_turn, sin_turn = math.cos(turn), math.sin(turn)
                projectile.vx, projectile.vy = (
                    projectile.vx * cos_turn - projectile.vy * sin_turn,
                    projectile.vx * sin_turn + projectile.vy * cos_turn,
                )
            projectile.x += projectile.vx * dt
            projectile.y += projectile.vy * dt
            if (
                projectile.life <= 0
                or (
                    projectile.boss_attack
                    and not self._inside_boss_arena(
                        projectile.x, projectile.y, projectile.radius,
                    )
                )
                or self._line_blocked(
                    old_x, old_y, projectile.x, projectile.y, projectile.radius,
                )
            ):
                continue
            if self._distance(self.px, self.py, projectile.x, projectile.y) < PLAYER_RADIUS + projectile.radius:
                self._damage_player(
                    projectile.damage,
                    "闇の弾を受けた！",
                    projectile.x - projectile.vx,
                    projectile.y - projectile.vy,
                    attacker=projectile.attacker,
                    invincibility_duration=(
                        0.0 if projectile.boss_attack and projectile.style in {"lance", "spiral"}
                        else 0.55
                    ),
                )
            else:
                survivors.append(projectile)
        self.projectiles[:] = survivors

    def _knockback_player(self, source_x: float, source_y: float, strength: float) -> None:
        dx, dy = self.px - source_x, self.py - source_y
        distance = math.hypot(dx, dy)
        if distance < 0.001:
            return
        self._move_player(dx / distance * strength, dy / distance * strength)

    def _start_screen_shake(self, duration: float, strength: float) -> None:
        if self.screen_shake_time <= 0:
            self.screen_shake_strength = 0.0
        self.screen_shake_time = max(self.screen_shake_time, duration)
        self.screen_shake_strength = max(self.screen_shake_strength, strength)

    def _play_sound(self, cue: str) -> None:
        """Play a short WAV asynchronously so audio never delays input handling."""
        path = Path(__file__).resolve().parent.parent / "assets" / "sounds" / f"{cue}.wav"
        if not path.is_file() or self.options.volume == 0:
            return
        try:
            import winsound
            winsound.PlaySound(
                str(volume_sound(path, self.options.volume)), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except (ImportError, RuntimeError, OSError, ValueError):
            # Sound is optional on platforms without the Windows audio backend.
            pass

    # ------------------------------------------------------------------
    # Combat feedback and player attacks
    # ------------------------------------------------------------------

    def _spawn_visual_effect(
        self,
        x: float,
        y: float,
        color: str,
        particle_count: int,
        ring_size: float,
        flash_color: str,
        flash_duration: float,
    ) -> None:
        count = min(particle_count, max(0, MAX_PARTICLES - len(self.particles)))
        for _ in range(count):
            angle = self.rng.random() * math.tau
            speed = self.rng.uniform(65, 210)
            life = self.rng.uniform(0.45, 0.9)
            self.particles.append(Particle(
                x, y,
                math.cos(angle) * speed,
                math.sin(angle) * speed,
                color,
                life,
                life,
                self.rng.uniform(2.5, 6.0),
            ))
        if len(self.light_rings) >= MAX_LIGHT_RINGS:
            del self.light_rings[0]
        self.light_rings.append(LightRing(
            x, y, color,
            life=0.65,
            max_life=0.65,
            start_radius=10,
            end_radius=ring_size,
        ))
        if flash_duration >= self.screen_flash_time:
            self.screen_flash_color = flash_color
            self.screen_flash_time = flash_duration
            self.screen_flash_duration = flash_duration

    def _update_effects(self, dt: float) -> None:
        self.screen_flash_time = max(0.0, self.screen_flash_time - dt)
        self.screen_shake_time = max(0.0, self.screen_shake_time - dt)
        if self.screen_shake_time == 0:
            self.screen_shake_strength = 0.0
        for particle in self.particles[:]:
            particle.life -= dt
            if particle.life <= 0:
                self.particles.remove(particle)
                continue
            particle.x += particle.vx * dt
            particle.y += particle.vy * dt
            particle.vx *= max(0.0, 1.0 - dt * 2.2)
            particle.vy = particle.vy * max(0.0, 1.0 - dt * 2.2) + 25 * dt
        for ring in self.light_rings[:]:
            ring.life -= dt
            if ring.life <= 0:
                self.light_rings.remove(ring)

    def _attack(self, *, technique: bool = False) -> None:
        if self.game_over or self._guarding():
            return
        if self.attack_cd:
            if not technique:
                self.attack_input_until = time.perf_counter() + INPUT_BUFFER_SECONDS
            return
        weapon = getattr(self, "weapon", "sword")
        multiplier = 1.0
        reach, half_angle = self._weapon_stats()[1:3]
        if technique:
            if self.technique_cd:
                return
            if weapon == "sword" and self.perfect_dodge_boost <= 0:
                self._say("踏み込み斬りは直前回避から3秒以内に使える。")
                return
            _, self.technique_cd, reach, half_angle, multiplier = WEAPON_TECHNIQUES[weapon]
        self.attack_input_until = 0.0
        self._aim_at_cursor()
        self.attack_direction = self.facing
        if technique and weapon == "sword":
            fx, fy = self.attack_direction
            lunge = 75.0
            for enemy in self.enemies:
                dx, dy = enemy.x - self.px, enemy.y - self.py
                forward = dx * fx + dy * fy
                if forward >= 0 and abs(dx * fy - dy * fx) < PLAYER_RADIUS + enemy.radius:
                    lunge = min(lunge, max(0.0, forward - enemy.radius - PLAYER_RADIUS))
            self._move_player(fx * lunge, fy * lunge)
        self.attack_shape = reach, half_angle
        self.technique_flash = technique
        self.attack_cd = self._weapon_stats()[3] * (1 - 0.2 * self._relic_strength("blade"))
        self.attack_flash = PLAYER_ATTACK_ANIMATION_DURATION
        if getattr(self, "tutorial_active", False) and self.tutorial_step == 5 and technique:
            self._advance_tutorial()
        if "blood_price" in getattr(self, "stage_events", ()) and not getattr(self, "debug_invincible", False):
            self.hp = max(1, self.hp - 2)
        candidates = [enemy for enemy in self.enemies if self._in_attack_sector(enemy, reach, half_angle)
                      and not self._line_blocked(self.px, self.py, enemy.x, enemy.y, 5)]
        if getattr(self, "tutorial_active", False) and not technique and candidates:
            if self.tutorial_step == 1:
                self.tutorial_attack_hits = 0
                self._advance_tutorial()
            elif self.tutorial_step == 2:
                self.tutorial_attack_hits += 1
                if self.tutorial_attack_hits >= 2:
                    self._advance_tutorial()
        if not candidates:
            self.perfect_dodge_boost = 0.0
            self._play_sound("swing")
            return
        self._swing_multiplier = multiplier * (1.5 if getattr(self, "perfect_dodge_boost", 0.0) > 0 else 1.0)
        self.perfect_dodge_boost = 0.0
        # Resolve cover for the whole swing before any knockback or deaths change it.
        hits = [(enemy, self._intercepting_shield(self.px, self.py, enemy.x, enemy.y, enemy))
                for enemy in candidates]
        try:
            for enemy, guard_hit in hits:
                if guard_hit is None:
                    if technique and weapon == "axe":
                        self._hit_enemy(enemy, break_guard=True)
                    else:
                        self._hit_enemy(enemy)
            guard_hit = next((point for _, point in hits if point is not None), None)
            if guard_hit is not None:
                self._show_shield_block(guard_hit)
        finally:
            self._swing_multiplier = 1.0
        self._remove_dead()

    def _in_attack_sector(
        self, enemy: Enemy, reach: float | None = None, half_angle: float | None = None,
    ) -> bool:
        """Test the enemy circle against the entire filled attack sector."""
        if reach is None:
            reach = self._weapon_stats()[1]
        if half_angle is None:
            half_angle = self._weapon_stats()[2]
        dx, dy = enemy.x - self.px, enemy.y - self.py
        distance = math.hypot(dx, dy)
        angle = math.atan2(dy, dx) - math.atan2(self.attack_direction[1], self.attack_direction[0])
        angle = abs((angle + math.pi) % math.tau - math.pi)
        if angle <= half_angle:
            return distance <= reach + enemy.radius
        # Outside the angle, overlap with either radial edge still counts.
        delta = angle - half_angle
        along = min(reach, max(0.0, distance * math.cos(delta)))
        separation = math.hypot(distance * math.cos(delta) - along,
                                distance * math.sin(delta))
        return separation <= enemy.radius

    @staticmethod
    def _tank_shield_active(enemy: Enemy) -> bool:
        return enemy.behavior == "shield" and enemy.hp > 0 and enemy.shield_disabled_time == 0

    @staticmethod
    def _shield_faces(tank: Enemy, x: float, y: float) -> bool:
        angle = math.atan2(y - tank.y, x - tank.x) - tank.guard_angle
        return abs((angle + math.pi) % math.tau - math.pi) <= TANK_SHIELD_HALF_ANGLE

    @staticmethod
    def _shield_center(tank: Enemy, angle: float) -> tuple[float, float]:
        # Keeping the front near the tank lets players strike it from outside the barrier.
        offset = TANK_SHIELD_RADIUS - tank.radius - TANK_SHIELD_FRONT_GAP
        return tank.x - math.cos(angle) * offset, tank.y - math.sin(angle) * offset

    def _shield_clearance(self, tank: Enemy, x: float, y: float, angle: float) -> float:
        cx, cy = self._shield_center(tank, angle)
        dx, dy = x - cx, y - cy
        relative = (math.atan2(dy, dx) - angle + math.pi) % math.tau - math.pi
        if abs(relative) <= TANK_SHIELD_HALF_ANGLE:
            return abs(math.hypot(dx, dy) - TANK_SHIELD_RADIUS)
        end = angle + math.copysign(TANK_SHIELD_HALF_ANGLE, relative)
        return math.hypot(dx - math.cos(end) * TANK_SHIELD_RADIUS,
                          dy - math.sin(end) * TANK_SHIELD_RADIUS)

    def _shield_closes_on_player(self, tank: Enemy, x: float, y: float, angle: float) -> bool:
        clearance = self._shield_clearance(tank, x, y, angle)
        return (clearance < TANK_SHIELD_PLAYER_CLEARANCE
                and clearance < self._shield_clearance(tank, self.px, self.py, tank.guard_angle))

    def _intercepting_shield(
        self, x1: float, y1: float, x2: float, y2: float, target: Enemy,
    ) -> tuple[float, float] | None:
        """Find the first barrier arc crossed along an attack segment."""
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length == 0:
            return None
        fx, fy = dx / length, dy / length
        closest, hit = length, None
        for tank in self.enemies:
            if tank is target or not self._tank_shield_active(tank):
                continue
            cx, cy = self._shield_center(tank, tank.guard_angle)
            tx, ty = cx - x1, cy - y1
            lateral = tx * fy - ty * fx
            if abs(lateral) > TANK_SHIELD_RADIUS:
                continue
            along = tx * fx + ty * fy
            half_chord = math.sqrt(TANK_SHIELD_RADIUS ** 2 - lateral ** 2)
            for crossing in (along - half_chord, along + half_chord):
                if not 0 <= crossing <= closest:
                    continue
                x, y = x1 + fx * crossing, y1 + fy * crossing
                angle = math.atan2(y - cy, x - cx) - tank.guard_angle
                if abs((angle + math.pi) % math.tau - math.pi) <= TANK_SHIELD_HALF_ANGLE:
                    closest, hit = crossing, (x, y)
                    break
        return hit

    def _show_shield_block(self, point: tuple[float, float]) -> None:
        self._spawn_visual_effect(*point, TANK_SHIELD_COLOR, 6, 28, "#d8f2ff", 0.03)

    def _hit_enemy(self, enemy: Enemy, *, break_guard: bool = False) -> None:
        """Apply one melee hit to an enemy overlapping the attack sector."""
        skill_damage = (
            self._relic_amount("blade", 10)
            + self._relic_amount("dark", 18)
            + self._relic_amount("gauntlet", 22)
            + self._relic_amount("ember", 42 if enemy.hp * 2 <= enemy.max_hp else 30)
        )
        potion_bonus = ATTACK_POTION_BONUS if getattr(self, "attack_potion_time", 0) > 0 else 0
        damage = round((self.attack + skill_damage + potion_bonus) * self._weapon_stats()[4])
        if self._tank_shield_active(enemy):
            if break_guard:
                enemy.shield_disabled_time = 3.0
            elif self._shield_faces(enemy, self.px, self.py):
                damage = max(1, round(damage * 0.35))
        if "影" in enemy.name or enemy.boss:
            damage += self._relic_amount("lantern", 8)
        if "blood_price" in getattr(self, "stage_events", ()):
            damage = round(damage * 1.25)
        damage = round(damage * getattr(self, "_swing_multiplier", 1.0))
        previous_hp = enemy.hp
        shield_bonus = 0
        if break_guard or self._boss_guard_open(enemy):
            shield_bonus = min(enemy.shield, damage // 2)
            enemy.shield -= shield_bonus
        _, hp_damage = self._damage_enemy(enemy, damage)
        if enemy.name != "訓練人形":
            dx, dy = enemy.x - self.px, enemy.y - self.py
            hit_distance = max(1.0, math.hypot(dx, dy))
            knockback = 12 if enemy.boss else 28
            enemy_x = enemy.x + dx / hit_distance * knockback
            enemy_y = enemy.y + dy / hit_distance * knockback
            if not self._enemy_position_blocked(enemy, enemy_x, enemy_y):
                enemy.x, enemy.y = enemy_x, enemy_y
                extra_knockback = self._relic_amount("gauntlet", 18)
                if extra_knockback and not enemy.boss:
                    enemy_x += dx / hit_distance * extra_knockback
                    enemy_y += dy / hit_distance * extra_knockback
                    if not self._enemy_position_blocked(enemy, enemy_x, enemy_y):
                        enemy.x, enemy.y = enemy_x, enemy_y
        self.hit_stop_time = 0.065 if enemy.boss else 0.045
        self._start_screen_shake(0.12, 7 if enemy.boss else 4)
        self._play_sound("hit")
        self._spawn_visual_effect(
            enemy.x, enemy.y, "#ffe39a", 7, 34, "#fff1bf", 0.04,
        )
        healing = self._relic_amount("chalice", 5)
        if hp_damage > 0:
            drained = min(10, max(1, min(hp_damage, previous_hp) * 15 // 100))
            healing += self._relic_amount("dark", drained)
        if previous_hp > 0 and enemy.hp == 0:
            healing += self._relic_amount("dew", 18)
        self.hp = min(self.max_hp, self.hp + healing)

    def _remove_dead(self) -> None:
        defeated = [e for e in self.enemies if e.hp <= 0]
        boss_defeated = any(enemy.boss for enemy in defeated)
        for enemy in defeated:
            self._spawn_visual_effect(
                enemy.x, enemy.y, enemy.color,
                particle_count=38 if enemy.boss else 18,
                ring_size=150 if enemy.boss else 75,
                flash_color="#e7c5ff" if enemy.boss else "#ffb09b",
                flash_duration=0.28 if enemy.boss else 0.1,
            )
            self.enemies.remove(enemy)
            if (
                "undying" in self.stage_events
                and not enemy.boss
                and not enemy.revived_once
            ):
                enemy.revived_once = True
                self.pending_revives.append((enemy, 3.0))
        if boss_defeated and not any(enemy.boss for enemy in self.enemies):
            self.boss_gate_locked = False
            self.stairs_unlocked = True
            if self.dungeon_number >= 3:
                self._queue_story(
                    "王国の守護者",
                    "「子どもたちは夜明け前に逃げた。\n扉の奥から聞こえるのは、あの日ここに残った人たちの声だ」",
                    6.0,
                )
                self._say("守護者を倒した。部屋の奥の出口に触れて脱出しよう。", 8.0)
            else:
                self._say("王国の守護者を倒した。部屋の奥にある階段へ進もう。", 5.0)
                if self.dungeon_number == 1:
                    self._queue_story(
                        "王国の守護者",
                        "「まだ、中に人がいる。広間の奥だ……頼む、捜してくれ」",
                        5.0,
                    )
                else:
                    self._queue_story(
                        "王国の守護者",
                        "「避難民は星見の間へ通した。奥の階段を降りろ。\nあの夜、扉の向こうで何が起きたか……星詠みなら知っている」",
                        6.0,
                    )

    def _boss_guard_open(self, enemy: Enemy) -> bool:
        return (
            enemy.boss and getattr(self, "boss_gate_locked", False) and self.dungeon_number == 1
            and enemy.attack_pose == "melee" and enemy.cooldown > 0 and enemy.windup == 0
        )

    def _relic_strength(self, skill: str) -> float:
        if getattr(self, "skill", "none") == skill:
            return 1.0
        return 0.5 if getattr(self, "secondary_skill", "none") == skill else 0.0

    def _relic_amount(self, skill: str, amount: int) -> int:
        return math.floor(amount * self._relic_strength(skill) + 0.5)

    def _select_skill(self, number: str, *, secondary: bool = False) -> None:
        skill, relic, name = {
            "1": ("blade", "blade", "灰刃"),
            "2": ("lantern", "lantern", "灯火"),
            "3": ("dark", "heart", "黒心"),
            "4": ("chalice", "chalice", "聖杯"),
            "5": ("gauntlet", "gauntlet", "籠手"),
            "6": ("wing", "wing", "翼章"),
            "7": ("ember", "ember", "暁火"),
            "8": ("ward", "ward", "護符"),
            "9": ("dew", "dew", "月雫"),
        }[number]
        if not self._has(relic):
            self._say("その遺物はまだ見つけていない。")
            return
        if secondary:
            if self.skill == skill:
                self._say("主遺物と同じ遺物は副枠に装備できない。")
            elif self.secondary_skill == skill:
                self.secondary_skill = "none"
                self._say("副遺物を外した。")
            else:
                self.secondary_skill = skill
                self._say(f"副遺物に{name}を装備した。")
                if (getattr(self, "tutorial_active", False) and self.tutorial_step == 9
                        and relic == "lantern"):
                    self._advance_tutorial()
        else:
            if self.secondary_skill == skill:
                self.secondary_skill = self.skill
            self.skill = skill
            self._say(name + "に切り替えた。")
            if (getattr(self, "tutorial_active", False) and self.tutorial_step == 7
                    and relic == "blade"):
                self._advance_tutorial()

    def _equipped_relic_info(self, skill: str | None = None) -> tuple[str, str, str, str]:
        """Return the HUD label, effect, color, and shortcut of the active relic."""
        return {
            "blade": ("灰刃の欠片", "攻撃 +10 / 攻撃間隔 -20%", "#ef6246", "1"),
            "lantern": ("灯火の小瓶", "影・ボスへ +8 / 被ダメージ -4", "#ffd65c", "2"),
            "dark": ("黒い心臓石", "攻撃 +18 / HPダメージの15%吸収（最大10）", "#7d269d", "3"),
            "chalice": ("命脈の聖杯", "命中時 HP回復 +5", "#69d6b0", "4"),
            "gauntlet": ("巨人の籠手", "攻撃 +22 / 通常敵への吹き飛ばし強化", "#d98b52", "5"),
            "wing": ("白銀の翼章", "被ダメージ -7 / 回避の待ち時間 -3秒", "#b8d8ef", "6"),
            "ember": ("暁火の結晶", "攻撃 +30 / 敵のHP半分以下でさらに +12", "#ff765c", "7"),
            "ward": ("古王の護符", "被ダメージ -10 / 自分のHP半分以下で -18", "#9e8bd8", "8"),
            "dew": ("月雫の宝珠", "近接攻撃で敵を倒すと HP回復 +18", "#75c8ef", "9"),
            "none": ("未装備", "数字キーで入手済みの遺物を装備", "#777f91", "-")
        }[self.skill if skill is None else skill]

    def _check_stairs(self) -> None:
        if self.game_over or not self.stairs_unlocked:
            return
        if self._distance(self.px, self.py, *ARENA_EXIT) > PLAYER_RADIUS + STAIR_RADIUS:
            return
        if self.dungeon_number == 3:
            self._complete_game()
            return
        if self.story_queue:
            return
        message = f"第{self.dungeon_number + 1}遺跡へ進んだ。"
        if self.dungeon_number == 1:
            message += "守護者が残した言葉を手がかりに、避難民の行方を探そう。"
        else:
            message += "星見の間を探し、避難民の行方を確かめよう。"
        self._reset_game(restart_message=message, preserve_progress=True)

    def _complete_game(self) -> None:
        """Finish the run when the player reaches the unlocked exit."""
        self.game_over = True
        if self.truth >= 6:
            ending = "真相エンド\n封印の命令書に署名したのは自分だった。あなたは閉じ込めた人々の名を読み上げ、星見の間に残る記憶を解き放った。"
        elif self.truth >= 4:
            ending = "断片エンド\n星見の間の扉を閉める自分の手が見えた。あなたは聞き取れた名前を書き留めた。封印を命じた理由は思い出せなかった。"
        else:
            ending = "通常エンド\nあなたは子どもたちが通った裏口から外に出た。朝の光の中で扉を振り返ると、奥から聞こえていた声は途切れていた。"
        self.ending_message = ending
        self._say("第3遺跡から脱出した。")

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _draw(self) -> None:
        self.canvas.begin_frame()
        self._landmark_order = ([], [])
        try:
            self._draw_scene()
            status = f"F2: 設定  武器: {self._weapon_stats()[0]}"
            if "shield" in self.equipment:
                if self._guarding():
                    status += f"  防御中 −{GUARD_REDUCTION:.0%}" + ("（再使用可）" if self.perfect_guard else "")
                elif self.guard_cd:
                    status += f"  盾 {math.ceil(self.guard_cd * 10) / 10:.1f}秒"
                else:
                    status += "  [右クリック] 盾"
            self.canvas.create_text(self.canvas.winfo_width() - 20, self.canvas.winfo_height() - 18,
                                    anchor="e", text=status,
                                    fill="#9ae7ff" if self._guarding() else "white", font=("Yu Gothic", 11))
            if self.ui_mode in {"playing", "paused"}:
                boost = f"  直前回避強化 {self.perfect_dodge_boost:.1f}秒（次の攻撃×1.5）" if self.perfect_dodge_boost > 0 else ""
                self.canvas.create_text(
                    20, self.canvas.winfo_height() - 18, anchor="w",
                    text=f"仲間 [C]：{ALLY_COMMANDS[self.ally_command]}{boost}",
                    fill="#ffe18a" if boost else "#9de4ff", font=("Yu Gothic UI", 10, "bold"),
                )
        finally:
            self.canvas.end_frame()
            self._order_landmark_overlaps(*self._landmark_order)

    def _draw_terrain(self, width, height, cam_x, cam_y):
        sx, sy = lambda x: x - cam_x, lambda y: y - cam_y
        self.canvas.create_rectangle(0, 0, width, height, fill="#303541", outline="")
        floor_texture = self.environment_textures.get("floor")
        if floor_texture is not None:
            self.canvas.create_image(
                -(cam_x % 96), -(cam_y % 96),
                image=self._floor_texture_for_view(width, height), anchor="nw",
            )
        for x in range(max(0, math.ceil(cam_x / 96) * 96), min(WORLD_SIZE, math.ceil((cam_x + width) / 96) * 96), 96):
            self.canvas.create_line(sx(x), sy(0), sx(x), sy(WORLD_SIZE), fill="#3b4250")
        for y in range(max(0, math.ceil(cam_y / 96) * 96), min(WORLD_SIZE, math.ceil((cam_y + height) / 96) * 96), 96):
            self.canvas.create_line(sx(0), sy(y), sx(WORLD_SIZE), sy(y), fill="#3b4250")
        for wx, wy, ww, wh in self.walls:
            if not self._rect_in_view(sx(wx), sy(wy), ww, wh, width, height, 2):
                continue
            self.canvas.create_rectangle(sx(wx), sy(wy), sx(wx + ww), sy(wy + wh), fill="#626978", outline="#929aaa", width=2)
            wall_texture = self.environment_textures.get("wall")
            if wall_texture is not None and not (
                sx(wx + ww) < 0 or sx(wx) > width or sy(wy + wh) < 0 or sy(wy) > height
            ):
                self.canvas.create_image(
                    sx(wx), sy(wy),
                    image=self._wall_texture_for_size(math.ceil(ww), math.ceil(wh)),
                    anchor="nw",
                )
                self.canvas.create_rectangle(
                    sx(wx), sy(wy), sx(wx + ww), sy(wy + wh),
                    fill="", outline="#929aaa", width=2,
                )


    def _draw_scene(self) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.ui_mode == "title":
            self.canvas.hide_background()
            self._draw_title_screen(width, height)
            return
        if self.ui_mode == "help":
            self.canvas.hide_background()
            self._draw_help_screen(width, height)
            return
        cam_x = min(max(self.px - width / 2, 0), WORLD_SIZE - width)
        cam_y = min(max(self.py - height / 2, 0), WORLD_SIZE - height)
        if self.screen_shake_time > 0 and self.options.shake:
            cam_x += self.rng.uniform(-self.screen_shake_strength, self.screen_shake_strength)
            cam_y += self.rng.uniform(-self.screen_shake_strength, self.screen_shake_strength)
        sx, sy = lambda x: x - cam_x, lambda y: y - cam_y

        terrain_key = (width, height, cam_x, cam_y, tuple(self.walls),
                       tuple(self.environment_textures.items()))
        self.canvas.draw_background(
            terrain_key, lambda: self._draw_terrain(width, height, cam_x, cam_y),
        )

        actor_sprites = []
        landmark_sprites = []
        landmark_x, landmark_y = sx(stage(960)), sy(stage(1660))
        item = self._draw_landmark("shrine", landmark_x, landmark_y, 34, "#4b80ad", "祠")
        landmark_sprites.append((landmark_x, landmark_y, item))
        exit_x, exit_y = ARENA_EXIT
        if self.dungeon_number < 3:
            label = "次の遺跡への階段" if self.stairs_unlocked else "階段（封鎖中）"
            self._draw_landmark("stairs", sx(exit_x), sy(exit_y), STAIR_RADIUS, "#208c70", label)
        else:
            label = "出口" if self.stairs_unlocked else "出口（封鎖中）"
            item = self._draw_landmark("exit", sx(exit_x), sy(exit_y), STAIR_RADIUS, "#208c70", label)
            landmark_sprites.append((sx(exit_x), sy(exit_y), item))
        if self.dungeon_number == 1:
            x, y = INSCRIPTION_POSITION
            color = "#ad8b41" if self.inscription_found else "#292932"
            self._draw_marker(sx(x), sy(y), 23, color, "碑文")
        if not self.door_open or self.boss_gate_locked:
            self.canvas.create_rectangle(sx(stage(760)), sy(stage(615)), sx(stage(1160)), sy(stage(685)), fill="#8f35ad", outline="#e3aaef", width=3)
            gate_label = "戦闘封鎖" if self.boss_gate_locked else "封印扉"
            self.canvas.create_text(sx(stage(960)), sy(stage(650)), text=gate_label, fill="white")
        if self.dungeon_number == 2 and self.boss_gate_locked:
            for index, (x, y) in enumerate(BOSS_ALTARS):
                disabled = index in self.disabled_altars
                action = self._action_key("e")
                self._draw_marker(sx(x), sy(y), 24, "#555866" if disabled else "#a9dcff",
                                  "停止済み" if disabled else f"[{action}] 祭壇")

        for projectile in self.projectiles:
            with self.canvas.group(("projectile", id(projectile))):
                x, y = sx(projectile.x), sy(projectile.y)
                radius = projectile.radius
                # Include the longest fallback shape and the 48px projectile sprites.
                if not self._rect_in_view(x, y, 0, 0, width, height, max(24, radius * 2.2) + 3):
                    continue
                projectile_sprite = self._boss_projectile_sprite(projectile)
                if projectile_sprite is not None:
                    self.canvas.create_image(x, y, image=projectile_sprite)
                elif projectile.style in {"lance", "wave"}:
                    angle = math.atan2(projectile.vy, projectile.vx)
                    ux, uy = math.cos(angle), math.sin(angle)
                    px, py = -uy, ux
                    length = radius * (2.2 if projectile.style == "lance" else 1.4)
                    self.canvas.create_polygon(
                        x + ux * length, y + uy * length,
                        x + px * radius, y + py * radius,
                        x - ux * length, y - uy * length,
                        x - px * radius, y - py * radius,
                        fill=projectile.color, outline=projectile.outline, width=2,
                    )
                else:
                    self.canvas.create_oval(
                        x - radius, y - radius, x + radius, y + radius,
                        fill=projectile.color, outline=projectile.outline,
                        width=3 if projectile.style == "ring" else 2,
                    )

        for bolt in self.ally_bolts:
            with self.canvas.group(("bolt", id(bolt))):
                x, y = sx(bolt.x), sy(bolt.y)
                if not self._rect_in_view(x, y, 0, 0, width, height, 14):
                    continue
                self.canvas.create_oval(
                    x - 7, y - 7, x + 7, y + 7,
                    fill="#70dfff", outline="#e0fbff", width=2,
                )
                self.canvas.create_oval(
                    x - 12, y - 12, x + 12, y + 12,
                    outline="#70dfff", width=1, dash=(3, 3),
                )

        for relic in self.relics:
            if not relic.collected and self._rect_in_view(
                sx(relic.x), sy(relic.y), 0, 0, width, height, 100,
            ):
                self._draw_relic(relic, sx(relic.x), sy(relic.y))
        nearby_chest = self._nearby_chest()
        for chest in self.chests:
            x, y = sx(chest.x), sy(chest.y)
            if self._rect_in_view(x, y, 0, 0, width, height, 60):
                self._draw_chest(chest, x, y, chest is nearby_chest)
        for enemy, revive_timer in self.pending_revives:
            x, y = sx(enemy.x), sy(enemy.y)
            if not self._rect_in_view(x, y, 0, 0, width, height, 80):
                continue
            pulse = 26 + (3.0 - min(3.0, revive_timer)) * 8
            self.canvas.create_oval(
                x - pulse, y - pulse, x + pulse, y + pulse,
                outline="#79e0a1", width=3, dash=(4, 3),
            )
            self.canvas.create_text(
                x, y, text=f"復活 {revive_timer:.1f}",
                fill="#b9ffd1", font=("Yu Gothic UI", 9, "bold"),
            )
        if self.ally_candidate_name and self._rect_in_view(
            sx(self.ally_candidate_x), sy(self.ally_candidate_y), 0, 0,
            width, height, 160,
        ):
            color, _ = ALLY_STYLES.get(
                self.ally_candidate_name, ("#e7b94c", self.ally_candidate_name),
            )
            item = self._draw_ally(
                self.ally_candidate_name, sx(self.ally_candidate_x), sy(self.ally_candidate_y),
            )
            actor_sprites.append((sx(self.ally_candidate_x), sy(self.ally_candidate_y), item))
        # Draw ground warnings before every enemy, including overlapping enemies.
        for enemy in self.enemies:
            if enemy.windup > 0:
                self._draw_enemy_forecast(enemy, sx, sy)
        for enemy in self.enemies:
            # Keep windup indicators: their aim lines can cross the viewport
            # even when the attacking enemy is outside it.
            if enemy.windup <= 0 and not self._rect_in_view(
                sx(enemy.x), sy(enemy.y), 0, 0, width, height,
                300 if enemy.boss or enemy.behavior == "shield" else 160,
            ):
                continue
            with self.canvas.group(("enemy", id(enemy))):
                enemy_color = enemy.color
                enemy_sprite = self._boss_sprite_for_attack(enemy) if enemy.boss else self._enemy_sprite(enemy)
                if enemy_sprite is not None:
                    item = self.canvas.create_image(
                        sx(enemy.x), sy(enemy.y) + (enemy.radius if enemy.boss else self._enemy_sprite_offset()),
                        image=enemy_sprite, anchor="s",
                    )
                    actor_sprites.append((sx(enemy.x), sy(enemy.y), item))
                else:
                    self._draw_actor(sx(enemy.x), sy(enemy.y), enemy.radius, enemy_color, enemy.name)
                if self._boss_guard_open(enemy):
                    self.canvas.create_text(
                        sx(enemy.x), sy(enemy.y) - enemy.radius - 30,
                        text="シールドの隙", fill="#ffe18a", font=("Yu Gothic UI", 10, "bold"),
                    )
                if self._tank_shield_active(enemy):
                    cx, cy = self._shield_center(enemy, enemy.guard_angle)
                    x, y, r = sx(cx), sy(cy), TANK_SHIELD_RADIUS
                    half_angle = math.degrees(TANK_SHIELD_HALF_ANGLE)
                    self.canvas.create_arc(x-r, y-r, x+r, y+r,
                                           start=-math.degrees(enemy.guard_angle)-half_angle, extent=2*half_angle,
                                           style="arc", outline=TANK_SHIELD_COLOR, width=TANK_SHIELD_WIDTH)
                elif enemy.shield_disabled_time > 0:
                    self.canvas.create_text(sx(enemy.x), sy(enemy.y) - enemy.radius - 27,
                                            text=f"盾封じ {math.ceil(enemy.shield_disabled_time)}秒",
                                            fill="#d7a6ff", font=("Yu Gothic UI", 10, "bold"))
                if (
                    enemy.boss
                    and "boss_command" in self.stage_events
                    and self.boss_gate_locked
                    and self.boss_summon_timer <= 2.0
                ):
                    summon_radius = enemy.radius + 42 + (2.0 - self.boss_summon_timer) * 18
                    self.canvas.create_oval(
                        sx(enemy.x) - summon_radius, sy(enemy.y) - summon_radius,
                        sx(enemy.x) + summon_radius, sy(enemy.y) + summon_radius,
                        outline="#f0a35b", width=4, dash=(7, 4),
                    )
                    self.canvas.create_text(
                        sx(enemy.x), sy(enemy.y) - enemy.radius - 55,
                        text=f"召喚 {self.boss_summon_timer:.1f}",
                        fill="#ffd19a", font=("Yu Gothic UI", 10, "bold"),
                    )
                if enemy.stagger_time > 0:
                    self._draw_role_label(sx(enemy.x), sy(enemy.y) - enemy.radius - 40, "★ ひるみ", "#ffda61")
                if enemy.name != "訓練人形":
                    bar = max(0, enemy.hp) / max(1, enemy.max_hp)
                    self.canvas.create_rectangle(sx(enemy.x) - 28, sy(enemy.y) - enemy.radius - 13, sx(enemy.x) + 28, sy(enemy.y) - enemy.radius - 8, fill="#351519", outline="")
                    self.canvas.create_rectangle(sx(enemy.x) - 28, sy(enemy.y) - enemy.radius - 13, sx(enemy.x) - 28 + 56 * bar, sy(enemy.y) - enemy.radius - 8, fill="#d14848", outline="")
                if enemy.max_shield > 0:
                    shield_ratio = enemy.shield / enemy.max_shield
                    shield_top = sy(enemy.y) - enemy.radius - 21
                    self.canvas.create_rectangle(
                        sx(enemy.x) - 28, shield_top,
                        sx(enemy.x) + 28, shield_top + 5,
                        fill="#16263a", outline="",
                    )
                    self.canvas.create_rectangle(
                        sx(enemy.x) - 28, shield_top,
                        sx(enemy.x) - 28 + 56 * shield_ratio, shield_top + 5,
                        fill="#4ab8ed", outline="",
                    )
        if self.has_ally:
            for ally_name in sorted(self.companions):
                companion = self.companions[ally_name]
                if not self._rect_in_view(
                    sx(companion.x), sy(companion.y), 0, 0, width, height, 160,
                ):
                    continue
                with self.canvas.group(("ally", ally_name)):
                    color, label = ALLY_STYLES.get(ally_name, ("#e7b94c", ally_name))
                    item = self._draw_ally(ally_name, sx(companion.x), sy(companion.y), companion)
                    actor_sprites.append((sx(companion.x), sy(companion.y), item))
                    cooldown_ratio = (
                        companion.cooldown / companion.cooldown_max
                        if companion.cooldown_max > 0 else 0.0
                    )
                    bar_left = sx(companion.x) - 22
                    bar_top = sy(companion.y) - 70
                    self.canvas.create_rectangle(
                        bar_left, bar_top, bar_left + 44, bar_top + 5,
                        fill="#252735", outline="#e7d58a",
                    )
                    self.canvas.create_rectangle(
                        bar_left, bar_top,
                        bar_left + 44 * (1.0 - cooldown_ratio), bar_top + 5,
                        fill="#70dfff", outline="",
                    )

        with self.canvas.group("player"):
            player_color = "#74a7e8" if not self.dodge_time else "#d7efff"
            player_visible = (
                self.hurt_invincible <= 0
                or int(self.hurt_invincible * 24) % 2 == 0
            )
            player_x, player_y = sx(self.px), sy(self.py)
            # Keep identity markers visible while the hurt sprite blinks.
            self.canvas.create_oval(
                player_x - 28, player_y + 1, player_x + 28, player_y + 23,
                fill="#142d3b", outline="#63e6ff", width=3,
            )
            self.canvas.create_oval(
                player_x - 22, player_y + 5, player_x + 22, player_y + 19,
                outline="#e5fbff", width=1,
            )
            if player_visible:
                player_sprite = self._player_sprite()
                if player_sprite is not None:
                    item = self.canvas.create_image(
                        sx(self.px), sy(self.py) + self._player_sprite_offset(),
                        image=player_sprite, anchor="s",
                    )
                    actor_sprites.append((player_x, player_y, item))
                else:
                    self._draw_actor(sx(self.px), sy(self.py), PLAYER_RADIUS, player_color, "")
        self._landmark_order = (landmark_sprites, actor_sprites)
        fx, fy = self.attack_direction if self.attack_flash > 0 else self.facing
        if not self.player_sprites:
            self.canvas.create_line(sx(self.px), sy(self.py), sx(self.px + fx * 42), sy(self.py + fy * 42), fill="#e8edf4", width=5)
        if self.attack_flash:
            reach, half_angle = self.attack_shape
            attack_angle = -math.degrees(math.atan2(fy, fx))
            self.canvas.create_arc(
                sx(self.px) - reach, sy(self.py) - reach,
                sx(self.px) + reach, sy(self.py) + reach,
                start=attack_angle - math.degrees(half_angle),
                extent=math.degrees(half_angle) * 2,
                style="arc", outline="#9ae7ff" if self.technique_flash else "#fff0a6", width=6,
            )
        self._draw_effects(sx, sy, width, height)
        if self.player_shield > 0:
            self.canvas.create_oval(
                player_x - 37, player_y - 65, player_x + 37, player_y + 24,
                outline="#70dfff", width=3,
            )
        if self.guard_effect_time > 0:
            self._draw_role_label(player_x, player_y - 115 + 24 * self.guard_effect_time,
                                  "ジャストガード！", "#ffda61")
        else:
            self._draw_role_label(player_x, player_y - 98, "プレイヤー", "#63e6ff")
        self.canvas.create_polygon(
            player_x - 6, player_y - 84, player_x + 6, player_y - 84,
            player_x, player_y - 77, fill="#63e6ff", outline="#101722",
        )
        if self.debug_hitboxes:
            self._draw_debug_hitboxes(sx, sy, width, height)
        if "fog" in self.stage_events:
            self._draw_fog(width, height, player_x, player_y)
        map_left, map_size = self._minimap_layout(width, height, player_x, player_y)
        self._draw_ui(width, height, player_x, player_y, map_left == MINIMAP_MARGIN)
        self._draw_minimap(map_left, map_size)
        if self.debug_mode:
            self._draw_debug_status(width, height)
        if time.perf_counter() < self.event_intro_until:
            self._draw_event_intro(width, height)
        if self.story_queue and (not self.game_over or self.ending_message is not None):
            self._draw_story(width, height)
        elif self.ending_message is not None:
            self._draw_completion_overlay(width, height)
        if getattr(self, "tutorial_active", False) and not self.game_over:
            self._draw_tutorial_guide(width, height)
        if self.ui_mode == "paused":
            self._draw_pause_menu(width, height)

    def _draw_title_screen(self, width: int, height: int) -> None:
        self.canvas.create_rectangle(0, 0, width, height, fill="#080a10", outline="")
        for index in range(9):
            margin = index * 34
            self.canvas.create_rectangle(
                margin, margin, width - margin, height - margin,
                outline="#171c29" if index % 2 else "#202437",
            )
        self.canvas.create_text(
            width / 2, height * 0.24,
            text="灰の王国と記憶の遺物",
            fill="#e9dfc5", font=("Yu Gothic UI", 31, "bold"),
        )
        self.canvas.create_text(
            width / 2, height * 0.32,
            text="DARK RUINS",
            fill="#786f83", font=("Consolas", 14),
        )
        self._draw_menu_options(
            width, height, ("ゲーム開始", "操作説明", "終了"), height * 0.48,
        )
        self.canvas.create_text(
            width / 2, height - 38,
            text="↑↓ / W S：選択　 Enter / Space：決定",
            fill="#777f91", font=("Yu Gothic UI", 10),
        )

    def _draw_completion_overlay(self, width: int, height: int) -> None:
        """Show a persistent, wrapped ending panel independent of notifications."""
        panel_width = min(720, width - 80)
        left, right = (width - panel_width) / 2, (width + panel_width) / 2
        top, bottom = height / 2 - 145, height / 2 + 145
        self.canvas.create_rectangle(
            0, 0, width, height, fill="#05070b", outline="", stipple="gray50",
        )
        self.canvas.create_rectangle(
            left, top, right, bottom,
            fill="#0b0e15", outline="#d5b76f", width=3,
        )
        self.canvas.create_text(
            width / 2, top + 48, text="GAME CLEAR",
            fill="#ffe3a0", font=("Yu Gothic UI", 28, "bold"),
        )
        self.canvas.create_text(
            width / 2, top + 125, text=self.ending_message,
            width=panel_width - 90, justify="center",
            fill="#e8e2d5", font=("Yu Gothic UI", 14, "bold"),
        )
        self.canvas.create_text(
            width / 2, bottom - 42, text=self._end_options(),
            fill="#9fc3e8", font=("Yu Gothic UI", 12, "bold"),
        )

    def _draw_event_intro(self, width: int, height: int) -> None:
        """Announce the newly rolled condition without hiding the HUD for long."""
        event_name, event_effect, event_color = STAGE_EVENTS[self.event_intro_key]
        top, bottom = height / 2 - 72, height / 2 + 72
        self.canvas.create_rectangle(
            width / 2 - 310, top, width / 2 + 310, bottom,
            fill="#090b11", outline=event_color, width=3,
        )
        label = "追加イベント発生" if self.dungeon_number > 1 else "ステージイベント発生"
        self.canvas.create_text(
            width / 2, top + 30, text=label,
            fill="#d8dce7", font=("Yu Gothic UI", 11, "bold"),
        )
        self.canvas.create_text(
            width / 2, top + 68, text=event_name,
            fill=event_color, font=("Yu Gothic UI", 23, "bold"),
        )
        self.canvas.create_text(
            width / 2, bottom - 24, text=event_effect,
            fill="#eee6d6", font=("Yu Gothic UI", 11),
        )

    def _draw_tutorial_guide(self, width: int, height: int) -> None:
        """Show the current hands-on objective without covering gameplay."""
        steps = (
            (
                "移動してみよう",
                "WASD または矢印キーで、好きな方向へ少し移動しよう。",
                "斜め移動では2つのキーを同時に押します。壁には通り抜けられません。",
            ),
            (
                "攻撃してみよう",
                "訓練人形にカーソルを合わせ、左クリックで攻撃を当てよう。",
                "キャラクターはカーソル方向を攻撃します。武器ごとに届く距離と攻撃範囲が異なります。",
            ),
            (
                "連続攻撃してみよう",
                "訓練人形にカーソルを合わせたまま、マウスの左ボタンを長押しして2回当てよう。",
                "押し続けると攻撃の待ち時間が終わり次第、自動で次の攻撃を出します。",
            ),
            (
                "回避してみよう",
                f"逃げたい方向へマウスを動かし、[{self._action_key('space')}] で回避しよう。",
                "回避中は約0.26秒間無敵です。使用後は画面左上の待ち時間が0になるまで再使用できません。",
            ),
            (
                "武器を替えよう",
                f"[{self._action_key('q')}] を押して、剣から槍へ切り替えよう。",
                "訓練中は全武器を試せます。本編では第1遺跡の宝箱で盾、第2で槍、第3で大斧を入手できます。",
            ),
            (
                "武器固有技を使おう",
                "[G] を押して、槍の固有技『貫通突き』を使おう。",
                "固有技は通常攻撃より強力ですが、再使用まで待ち時間があります。待ち時間は武器間で共有されます。",
            ),
            (
                "主遺物を探そう",
                "部屋の奥にある赤く光る『訓練用の灰刃』へ近づき、回収しよう。",
                "遺物は触れると自動で入手します。未回収の遺物はミニマップにも色付きの点で表示されます。",
            ),
            (
                "主遺物を装備しよう",
                "[1] を押して、訓練用の灰刃を主遺物に装備しよう。",
                "主遺物は効果を100%発揮します。灰刃は攻撃力を上げ、攻撃間隔を短縮します。",
            ),
            (
                "もう一つの遺物を探そう",
                "部屋の左奥にある黄色く光る『訓練用の灯火』を回収しよう。",
                "遺物ごとに効果が異なります。灯火は影やボスへの攻撃と防御を強化します。",
            ),
            (
                "副遺物を装備しよう",
                "[X] を押しながら [2] を押し、訓練用の灯火を副遺物に装備しよう。",
                "副遺物は効果を半分だけ発揮します。主遺物と組み合わせて能力を調整できます。",
            ),
            (
                "宝箱を開けよう",
                f"部屋の右奥にある宝箱へ近づき、[{self._action_key('e')}] で開けよう。",
                "調べるキーは、祠・碑文・ボス戦の祭壇などを操作するときにも使います。",
            ),
            (
                "ポーションを使おう",
                f"[{self._action_key('v')}] を押して、宝箱から得た攻撃力アップのポーションを使おう。",
                f"攻撃力が{ATTACK_POTION_DURATION:g}秒間{ATTACK_POTION_BONUS}上昇します。所持数と効果時間は画面左上で確認できます。",
            ),
            (
                "盾で防ごう",
                "右ボタンを長押しして模擬攻撃を防ごう。",
                f"通常は{GUARD_REDUCTION:.0%}軽減、解除後は{GUARD_COOLDOWN:g}秒待機。直前{PERFECT_GUARD_WINDOW:g}秒のジャストガードでダメージと待機時間がゼロに。",
            ),
        )
        title, instruction, detail = steps[min(self.tutorial_step, len(steps) - 1)]
        if self.tutorial_step == TUTORIAL_GUARD_STEP:
            if self.training_blocked:
                result = "ジャストガード成功！" if self.perfect_guard else "防御成功！"
                instruction = f"{result} 右ボタンを離して訓練を終えよう。"
                detail = "本編では第1遺跡の宝箱から盾を入手できます。"
            elif self.guard_cd:
                instruction = f"盾の再使用まであと{self.guard_cd:.1f}秒。もう一度挑戦しよう。"
            else:
                instruction = f"模擬攻撃まで {self.training_hit_time:.1f} 秒　右ボタンを長押しして防ごう。"
        panel_width = min(620, width - 480)
        right = width - 18
        left = right - panel_width
        center = (left + right) / 2
        self.canvas.create_rectangle(left, 18, right, 158, fill="#0a1019", outline="#e1bc70", width=2)
        self.canvas.create_text(center, 38, text=f"実践チュートリアル  {self.tutorial_step + 1} / {len(steps)} － {title}",
                                fill="#ffe2a1", font=("Yu Gothic UI", 12, "bold"))
        self.canvas.create_text(center, 72, text=instruction, width=panel_width - 34,
                                fill="#ffffff", font=("Yu Gothic UI", 10, "bold"))
        self.canvas.create_text(center, 112, text=detail, width=panel_width - 34,
                                fill="#b9c8db", font=("Yu Gothic UI", 9))
        self.canvas.create_text(center, 142, text="[Esc] チュートリアルをスキップ",
                                fill="#e6a6a6", font=("Yu Gothic UI", 9, "bold"))

    def _draw_help_screen(self, width: int, height: int) -> None:
        key = self._action_key
        pages = (
            (
                ("W A S D  /  矢印", "移動。マウスを動かして攻撃・回避の方向を指定。"),
                ("左クリック", "カーソル方向に通常攻撃。マウスの左ボタンを長押しすると連続攻撃。"),
                (key("q"), "入手済みの武器を剣 → 槍 → 大斧の順に切替。攻撃の待ち時間中は不可。"),
                ("G　武器固有技", "剣は直前回避後に踏み込み斬り。槍は貫通突き、大斧は盾砕き。"),
                ("固有技の待ち時間", "剣は4秒、槍は5秒、大斧は6秒。武器を替えても待ち時間は共通。"),
                (key("space"), f"カーソル方向へ回避。無敵は{DODGE_DURATION:g}秒間。再使用まで通常{DODGE_COOLDOWN:g}秒。"),
                ("直前回避", f"被弾前{PERFECT_DODGE_WINDOW:g}秒以内に回避すると、回避の待ち時間を{PERFECT_DODGE_REFUND:g}秒短縮。"),
                ("直前回避の効果", "3秒以内の次の攻撃が1.5倍。空振りでも効果を消費。"),
                ("右ボタン長押し", f"盾でダメージを{GUARD_REDUCTION:.0%}軽減。防御中は移動・攻撃・回避などの行動不可。"),
                ("右ボタンを離す", f"防御を解除。通常は{GUARD_COOLDOWN:g}秒後に再使用可能。残り時間は画面右下に表示。"),
                ("ジャストガード", f"被弾前{PERFECT_GUARD_WINDOW:g}秒以内に盾を構えるとダメージ無効。攻撃した敵が{GUARD_STAGGER:g}秒ひるむ。"),
                ("成功の合図", "金色の光と「ジャストガード！」が表示されたら、盾を離してすぐ再使用可能。"),
            ),
            (
                (key("e"), "近くの宝箱を開ける／祠で全回復／第1遺跡の碑文を調べる。"),
                (f"{key('e')}　祭壇", "第2遺跡のボス戦で左右の祭壇を停止し、守護者のシールドを弱める。"),
                ("装備の宝箱", "各遺跡に1つ。第1遺跡で盾、第2遺跡で槍、第3遺跡で大斧を入手。"),
                (key("v"), "ポーションを1個使用。使用可能な盾封じ → 回復 → 攻撃力アップの順で優先。"),
                (key("c"), "仲間への指示を追従 → 攻撃 → 護衛の順に切替。"),
                ("仲間の行動", "追従は近くで支援、攻撃は敵への接近を優先、護衛は近くの敵を迎撃。"),
                ("1 ～ 9", "触れて入手した遺物を主枠に装備。副枠の遺物を選ぶと主・副を交換。"),
                ("X ＋ 1 ～ 9", "Xを押しながら数字で副枠に装備。同じ数字でもう一度選ぶと外す。"),
                ("遺物の番号", "1 灰刃　 2 灯火　 3 黒心　 4 聖杯　 5 籠手　 6 翼章　 7 暁火　 8 護符　 9 月雫"),
                ("封印と真相度", "灯火の小瓶で封印を解除。遺物・仲間・碑文で真相度が上がり結末が変化。"),
                ("第1・第2遺跡", "守護者をすべて倒し、台詞が終わったら部屋の奥の階段に触れる。"),
                ("第3遺跡", "守護者をすべて倒して出口を開き、部屋の奥の出口に触れるとクリア。"),
            ),
            (
                ("↑ ↓  /  W S", "メニューで項目を選択。マウスを重ねても選択可能。"),
                (f"Enter / {key('space')}", "選択した項目を決定。マウスは左クリックで決定。"),
                ("P  /  Esc", "プレイ中はポーズ。訓練中はPでポーズ、Escで訓練をスキップ。"),
                ("Esc", "ポーズ中はゲームに戻る。タイトル・ゲームオーバー・クリア画面では終了。"),
                ("F2", "タイトル・プレイ中・ポーズ中に設定を開く。難易度・音量・画面揺れを変更。"),
                ("キー変更", "設定の入力欄をクリックして新しいキーを押し、「適用して戻る」で保存。"),
                ("R  /  N", "敗北・クリア後はRで同じ配置に再挑戦（1回まで）、Nで新しい冒険を開始。"),
                ("F3", "プレイ中にデバッグモードを切替。以下のF4～F8は有効時のみ使用可能。"),
                ("F4  /  F5", "F4で無敵を切替。F5でHPを全回復し、攻撃・回避・固有技の待ち時間を解除。"),
                ("F6", "未撃破の守護者がいる場合、封印扉を開いてボス戦へ移動。"),
                ("F7", "所持品を引き継いで次の遺跡へ移動。第3遺跡では使用不可。"),
                ("F8", "プレイヤー・敵・飛び道具の当たり判定の表示を切替。"),
            ),
        )
        canvas = self.canvas
        canvas.create_rectangle(0, 0, width, height, fill="#0b0e15", outline="")
        canvas.create_text(width / 2, 32, text="操作説明", fill="#f0e5c8", font=("Yu Gothic UI", -26, "bold"))
        panel = min(width - 48, 1080)
        left = (width - panel) / 2
        for i, title in enumerate(HELP_TABS):
            x = left + i * panel / len(HELP_TABS)
            span = panel / len(HELP_TABS)
            active = i == self.help_page
            canvas.create_rectangle(x + 2, 60, x + span - 2, 100,
                                    fill="#423724" if active else "#181f2c",
                                    outline="#e1bc70" if active else "#414857")
            canvas.create_text(x + span / 2, 80, text=title, fill="#ffe2a1" if active else "#b9c8db",
                               font=("Yu Gothic UI", -17, "bold"))
        rows = pages[self.help_page]
        row_height = (height - 160) / len(rows)
        size = -min(18, int(panel / 58))
        for i, (action, description) in enumerate(rows):
            y = 110 + i * row_height
            canvas.create_rectangle(left, y, left + panel, y + row_height,
                                    fill="#151c28" if i % 2 == 0 else "#101622", outline="")
            canvas.create_text(left + 16, y + row_height / 2, anchor="w", text=action,
                               fill="#ffd990", font=("Yu Gothic UI", size, "bold"))
            canvas.create_text(left + panel * 0.25, y + row_height / 2, anchor="w", text=description,
                               fill="#e1e7f1", font=("Yu Gothic UI", size))
        canvas.create_text(width / 2, height - 25, fill="#b9c8db", font=("Yu Gothic UI", -14),
                           text=f"← → / タブをクリックで切替　　{self.help_page + 1} / {len(pages)}　　"
                                f"Esc / Backspace / Enter / {key('space')} / タブ以外をクリックで戻る")

    def _draw_pause_menu(self, width: int, height: int) -> None:
        self.canvas.create_rectangle(
            0, 0, width, height, fill="#05070b", outline="", stipple="gray50",
        )
        panel_left, panel_right = width / 2 - 230, width / 2 + 230
        self.canvas.create_rectangle(
            panel_left, 85, panel_right, height - 85,
            fill="#0b0e15", outline="#777081", width=3,
        )
        self.canvas.create_text(
            width / 2, 135, text="PAUSE",
            fill="#eee5d1", font=("Consolas", 27, "bold"),
        )
        self._draw_menu_options(
            width, height,
            ("ゲームに戻る", "操作説明", "設定", "タイトルへ戻る", "終了"),
            205,
        )

    def _draw_menu_options(
        self, width: int, height: int, options: tuple[str, ...], start_y: float,
    ) -> None:
        for index, option in enumerate(options):
            y = start_y + index * 58
            selected = index == self.menu_index
            if selected:
                self.canvas.create_rectangle(
                    width / 2 - 170, y - 21, width / 2 + 170, y + 21,
                    fill="#31263b", outline="#d7a7ef", width=2,
                )
            self.canvas.create_text(
                width / 2, y,
                text=("◆  " if selected else "　　") + option,
                fill="#fff0cc" if selected else "#adb3c0",
                font=("Yu Gothic UI", 14, "bold" if selected else "normal"),
            )

    def _draw_actor(self, x: float, y: float, radius: float, color: str, label: str) -> None:
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=color, outline="#e7e2d8", width=2)
        if label:
            self.canvas.create_text(x, y + radius + 13, text=label, fill="#ddd9ce", font=("Yu Gothic UI", 9))

    def _draw_landmark(self, key: str, x: float, y: float, radius: float, color: str, label: str) -> int | None:
        sprite = self.landmark_sprites.get(key)
        if sprite is None:
            self._draw_marker(x, y, radius, color, label)
            return
        offset = self.landmark_ground_offsets[key]
        item = self.canvas.create_image(x, y + offset, image=sprite, anchor="s")
        self.canvas.create_text(
            x, y + 20, text=label, fill="#e7dfca", font=("Yu Gothic UI", 10, "bold"),
        )
        return item

    def _order_landmark_overlaps(self, landmarks, actors) -> None:
        """Keep stairs on the floor; depth-sort sprites touching tall scenery."""
        stack_order = None
        for x, y, landmark in landmarks:
            if landmark is None:
                continue
            bounds = self.canvas.bbox(landmark)
            nearby = []
            for ax, ay, actor in actors:
                # Limit Tcl queries and stacking changes to the scenery's vicinity.
                if actor is None or abs(ax - x) > 240 or abs(ay - y) > 300:
                    continue
                actor_bounds = self.canvas.bbox(actor)
                if (bounds and actor_bounds
                        and bounds[0] < actor_bounds[2] and actor_bounds[0] < bounds[2]
                        and bounds[1] < actor_bounds[3] and actor_bounds[1] < bounds[3]):
                    nearby.append((ay, actor))
            if nearby:
                ordered = sorted([(y, landmark)] + nearby, key=lambda pair: pair[0])
                if stack_order is None:
                    stack_order = {item: index for index, item in enumerate(self.canvas.find_all())}
                # Reorder within the existing scene stack, below effects and HUD
                # retained from the preceding frame by FrameCanvas.
                previous = max((item for _, item in ordered), key=stack_order.__getitem__)
                for _, item in ordered:
                    if item != previous:
                        self.canvas.tag_raise(item, previous)
                    previous = item

    def _draw_chest(self, chest: TreasureChest, x: float, y: float, nearby: bool) -> None:
        outline = "#79654a" if chest.opened else "#e3bd70"
        self.canvas.create_oval(x - 25, y - 5, x + 25, y + 12, fill="#20202a", outline="")
        if chest.opened:
            self.canvas.create_polygon(x - 21, y - 9, x - 17, y - 25,
                                       x + 17, y - 25, x + 21, y - 9,
                                       fill="#30231d", outline=outline, width=2)
        self.canvas.create_rectangle(x - 21, y - 10, x + 21, y + 7,
                                     fill="#563625", outline=outline, width=2)
        if not chest.opened:
            self.canvas.create_arc(x - 21, y - 22, x + 21, y + 2, start=0, extent=180,
                                   fill="#895632", outline=outline, width=2)
            self.canvas.create_rectangle(x - 4, y - 12, x + 4, y - 3,
                                         fill="#ffd581", outline="#3c251c")
        if nearby:
            key = self._action_key("e")
            self._draw_role_label(x, y - 47, f"[{key}] 宝箱を開ける", "#ffd581")

    def _action_key(self, action: str) -> str:
        return next((key for key, value in self.options.bindings.items() if value == action), action).upper()

    def _draw_marker(self, x: float, y: float, radius: float, color: str, label: str) -> None:
        self.canvas.create_polygon(x, y - radius, x + radius, y, x, y + radius, x - radius, y, fill=color, outline="#eee3bd", width=2)
        self.canvas.create_text(x, y + radius + 13, text=label, fill="#e7dfca", font=("Yu Gothic UI", 9))

    def _draw_effects(self, sx, sy, width: int, height: int) -> None:
        for ring in self.light_rings:
            progress = 1.0 - ring.life / ring.max_life
            radius = ring.start_radius + (ring.end_radius - ring.start_radius) * progress
            line_width = max(1, round(5 * (1.0 - progress)))
            x, y = sx(ring.x), sy(ring.y)
            if not self._rect_in_view(x, y, 0, 0, width, height, radius + line_width):
                continue
            self.canvas.create_oval(
                x - radius, y - radius, x + radius, y + radius,
                outline=ring.color, width=line_width,
            )
            if progress < 0.55:
                inner = radius * 0.68
                self.canvas.create_oval(
                    x - inner, y - inner, x + inner, y + inner,
                    outline="#ffffff", width=1,
                )

        for particle in self.particles:
            life_ratio = particle.life / particle.max_life
            size = max(1.0, particle.size * life_ratio)
            x, y = sx(particle.x), sy(particle.y)
            if not self._rect_in_view(x, y, 0, 0, width, height, size):
                continue
            stipple = "" if life_ratio > 0.55 else "gray50"
            self.canvas.create_oval(
                x - size, y - size, x + size, y + size,
                fill=particle.color, outline="",
                stipple=stipple,
            )

        if self.screen_flash_time > 0:
            ratio = self.screen_flash_time / max(0.001, self.screen_flash_duration)
            stipple = "gray25" if ratio > 0.55 else "gray12"
            self.canvas.create_rectangle(
                0, 0, width, height,
                fill=self.screen_flash_color, outline="",
                stipple=stipple,
            )

    def _draw_ui(
        self, width: int, height: int, player_x: float, player_y: float,
        minimap_on_left: bool = False,
    ) -> None:
        relic_name, relic_effect, relic_color, relic_key = self._equipped_relic_info()
        # Leave the upper-left corner clear for the player or the minimap.
        hud_bottom = minimap_on_left or (player_x < 450 and player_y < 230)
        secondary_effect = SECONDARY_RELIC_EFFECTS.get(self.secondary_skill)
        effect_row_height = 20 if secondary_effect else 0
        offset_y = height - 284 - effect_row_height if hud_bottom else 0
        self.canvas.create_rectangle(18, 18 + offset_y, 430, 257 + effect_row_height + offset_y, fill="#090b11", outline="#454a58", width=2)
        self.canvas.create_rectangle(34, 38 + offset_y, 254, 59 + offset_y, fill="#30141a", outline="")
        self.canvas.create_rectangle(34, 38 + offset_y, 34 + 220 * self.hp / self.max_hp, 59 + offset_y, fill="#b52c3b", outline="")
        self.canvas.create_text(144, 48 + offset_y, text=f"HP {self.hp}/{self.max_hp}", fill="white", font=("Yu Gothic UI", 11, "bold"))
        self.canvas.create_text(270, 48 + offset_y, anchor="w", text=f"攻撃 {self.attack}   真相 {self.truth}", fill="#d8dce7", font=("Yu Gothic UI", 11))
        self.canvas.create_rectangle(30, 70 + offset_y, 418, 122 + offset_y, fill="#151824", outline=relic_color, width=2)
        equipped_sprite = self.relic_sprites.get("heart" if self.skill == "dark" else self.skill)
        if equipped_sprite is None:
            self.canvas.create_polygon(46, 82 + offset_y, 57, 96 + offset_y, 46, 110 + offset_y, 35, 96 + offset_y, fill=relic_color, outline="#fff4cf")
        else:
            self.canvas.create_image(46, 96 + offset_y, image=equipped_sprite)
        self.canvas.create_text(
            68, 83 + offset_y, anchor="w",
            text=f"装備中  [{relic_key}] {relic_name}",
            fill=relic_color, font=("Yu Gothic UI", 12, "bold"),
        )
        self.canvas.create_text(
            68, 108 + offset_y, anchor="w", text=relic_effect,
            fill="#e8e2d5", font=("Yu Gothic UI", 10),
        )
        dodge_status = "READY" if self.dodge_cd == 0 else f"{self.dodge_cd:.1f}秒"
        shield_capacity = self._player_shield_capacity()
        shield_ratio = min(1.0, max(0.0, self.player_shield / max(1, shield_capacity)))
        self.canvas.create_rectangle(
            268, 129 + offset_y, 418, 151 + offset_y,
            fill="#142333", outline="#70dfff", width=1,
        )
        if shield_ratio > 0:
            self.canvas.create_rectangle(
                269, 130 + offset_y, 269 + 148 * shield_ratio, 150 + offset_y,
                fill="#237491", outline="",
            )
        self.canvas.create_text(
            343, 140 + offset_y,
            text=f"シールド {self.player_shield}/{shield_capacity}",
            fill="#e5fbff", font=("Yu Gothic UI", 10, "bold"),
        )
        self.canvas.create_text(
            34, 140 + offset_y, anchor="w", text=f"回避クールタイム: {dodge_status}",
            fill="#8de7ff" if self.dodge_cd == 0 else "#c2a7db",
            font=("Yu Gothic UI", 10, "bold"),
        )
        if self.tutorial_active:
            objective = "訓練室：画面右上の課題を達成する"
        elif self.stairs_unlocked:
            destination = "出口" if self.dungeon_number == 3 else "階段"
            objective = f"第{self.dungeon_number}遺跡：部屋の奥の{destination}に触れる"
        elif self.door_open:
            objective = f"第{self.dungeon_number}遺跡：守護者を倒す"
        else:
            objective = f"第{self.dungeon_number}遺跡：灯火の小瓶を探して封印を解く"
        self.canvas.create_text(34, 168 + offset_y, anchor="w", text=objective, fill="#9fc3e8", font=("Yu Gothic UI", 10))
        potion_status = (f"[{self._action_key('v')}] 回復薬 {self.potions['heal']}   攻撃薬 {self.potions['attack']}"
                         f"   盾封じ {self.potions['dispel']}")
        if self.attack_potion_time > 0:
            potion_status += f"   強化{math.ceil(self.attack_potion_time)}秒"
        self.canvas.create_text(34, 193 + offset_y, anchor="w", text=potion_status,
                                fill="#ffd581", font=("Yu Gothic UI", 10))
        secondary_name, _, secondary_color, _ = self._equipped_relic_info(self.secondary_skill)
        self.canvas.create_text(
            34, 215 + offset_y, anchor="w", text=f"副遺物 [X＋数字]  {secondary_name}",
            fill=secondary_color, font=("Yu Gothic UI", 10),
        )
        if secondary_effect:
            self.canvas.create_text(
                34, 235 + offset_y, anchor="w", text=secondary_effect,
                fill="#e8e2d5", font=("Yu Gothic UI", 10),
            )
        technique_name = WEAPON_TECHNIQUES[self.weapon][0]
        if self.technique_cd:
            technique_status = f"{self.technique_cd:.1f}秒"
        elif self.weapon == "sword" and not self.perfect_dodge_boost:
            technique_status = "直前回避で解放"
        else:
            technique_status = "使用可"
        self.canvas.create_text(
            34, 238 + effect_row_height + offset_y, anchor="w", text=f"[G] {technique_name}  {technique_status}",
            fill="#9ae7ff", font=("Yu Gothic UI", 10),
        )
        event_rows = [STAGE_EVENTS[event] for event in self.stage_events]
        event_bottom = 16 + 28 * len(event_rows)
        self.canvas.create_rectangle(
            width / 2 - 205, 16, width / 2 + 205, event_bottom,
            fill="#090b11", outline="#72664d", width=2,
        )
        for index, (event_name, event_effect, event_color) in enumerate(event_rows):
            prefix = "ステージイベント" if index == 0 else "追加イベント"
            self.canvas.create_text(
                width / 2, 30 + index * 28,
                text=f"{prefix}：{event_name} － {event_effect}",
                fill=event_color, font=("Yu Gothic UI", 10, "bold"),
            )
        if time.perf_counter() < self.message_until:
            message_top = 24 if hud_bottom else height - 72
            self.canvas.create_rectangle(180, message_top, width - 180, message_top + 48, fill="#090b11", outline="#72664d", width=2)
            self.canvas.create_text(width / 2, message_top + 24, text=self.message, fill="#f2d992", font=("Yu Gothic UI", 13, "bold"))

    def _draw_story(self, width: int, height: int) -> None:
        speaker, dialogue, _ = self.story_queue[0]
        panel_width = min(650, width - 64)
        left = (width - panel_width) / 2
        top = height - 222
        self.canvas.create_rectangle(
            left, top, left + panel_width, top + 104,
            fill="#14121a", outline="#b9a370", width=2,
        )
        self.canvas.create_text(
            left + 20, top + 12, anchor="nw", text=speaker,
            fill="#f2d992", font=("Yu Gothic UI", 11, "bold"),
        )
        self.canvas.create_text(
            left + 20, top + 37, anchor="nw", text=dialogue,
            width=panel_width - 40, fill="#f3eee4", font=("Yu Gothic UI", 12),
        )

    def _draw_debug_hitboxes(self, sx, sy, width: int, height: int) -> None:
        circles = [(self.px, self.py, PLAYER_RADIUS, "#60eaff")]
        circles.extend((enemy.x, enemy.y, enemy.radius, "#ff8888") for enemy in self.enemies)
        circles.extend((shot.x, shot.y, shot.radius, "#ffe484") for shot in self.projectiles)
        for x, y, radius, color in circles:
            left, top = sx(x - radius), sy(y - radius)
            diameter = radius * 2
            if self._rect_in_view(left, top, diameter, diameter, width, height, 2):
                self.canvas.create_oval(
                    left, top, left + diameter, top + diameter, outline=color, width=2,
                )

    def _draw_debug_status(self, width: int, height: int) -> None:
        invincibility = "ON" if self.debug_invincible else "OFF"
        hitboxes = "ON" if self.debug_hitboxes else "OFF"
        self.canvas.create_rectangle(
            width / 2 - 252, height - 112, width / 2 + 252, height - 76,
            fill="#141824", outline="#60eaff",
        )
        self.canvas.create_text(
            width / 2, height - 94,
            text=(f"DEBUG [F3]  [F4] 無敵 {invincibility}  [F5] 回復  "
                  f"[F6] ボスへ  [F7] 次の遺跡  [F8] 判定 {hitboxes}"),
            fill="#b9f5ff", font=("Yu Gothic UI", 10, "bold"),
        )

    def _draw_fog(
        self, width: int, height: int, player_x: float, player_y: float,
    ) -> None:
        """Darken the area outside the player view with four cheap draw calls."""
        radius, fade = 190, 30
        inner_left = max(0.0, player_x - radius)
        inner_right = min(float(width), player_x + radius)
        inner_top = max(0.0, player_y - radius)
        inner_bottom = min(float(height), player_y + radius)
        outer_left = max(0.0, inner_left - fade)
        outer_right = min(float(width), inner_right + fade)
        outer_top = max(0.0, inner_top - fade)
        outer_bottom = min(float(height), inner_bottom + fade)
        solid = {"fill": "#05070b", "outline": ""}
        soft = {"fill": "#05070b", "outline": "", "stipple": "gray50"}
        # Eight rectangles are inexpensive for Tk while the inner stippled
        # band prevents the optimized square view from ending abruptly.
        self.canvas.create_rectangle(0, 0, width, outer_top, **solid)
        self.canvas.create_rectangle(0, outer_bottom, width, height, **solid)
        self.canvas.create_rectangle(0, outer_top, outer_left, outer_bottom, **solid)
        self.canvas.create_rectangle(outer_right, outer_top, width, outer_bottom, **solid)
        self.canvas.create_rectangle(outer_left, outer_top, outer_right, inner_top, **soft)
        self.canvas.create_rectangle(outer_left, inner_bottom, outer_right, outer_bottom, **soft)
        self.canvas.create_rectangle(outer_left, inner_top, inner_left, inner_bottom, **soft)
        self.canvas.create_rectangle(inner_right, inner_top, outer_right, inner_bottom, **soft)

    @staticmethod
    def _minimap_layout(width: int, height: int, player_x: float, player_y: float) -> tuple[int, int]:
        size = min(210, max(150, height - 120))
        right_side_left = width - size - MINIMAP_MARGIN
        # Include the sprite, role label and ground marker around the player's feet.
        overlaps = (
            player_x + 48 >= right_side_left - MINIMAP_FRAME_PADDING
            and player_x - 48 <= right_side_left + size + MINIMAP_FRAME_PADDING
            and player_y + 25 >= MINIMAP_TOP - MINIMAP_FRAME_PADDING
            and player_y - 110 <= MINIMAP_TOP + size + MINIMAP_FOOTER
        )
        return (MINIMAP_MARGIN if overlaps else right_side_left), size

    def _draw_minimap(self, left: int, size: int) -> None:
        now = time.perf_counter()
        key = (left, size, id(self.exploration), "fog" in self.stage_events,
               self.door_open, self.boss_gate_locked)
        reuse = (key == self._minimap_key and now < self._minimap_next_update)
        with self.canvas.group("minimap", reuse=reuse) as redraw:
            if redraw:
                self._draw_minimap_contents(left, size)
                self._minimap_key = key
                self._minimap_next_update = now + MINIMAP_INTERVAL

    def _draw_minimap_contents(self, left: int, size: int) -> None:
        top = MINIMAP_TOP
        scale = size / WORLD_SIZE
        mx = lambda x: left + x * scale
        my = lambda y: top + y * scale
        self.canvas.create_rectangle(
            left - MINIMAP_FRAME_PADDING, top - MINIMAP_FRAME_PADDING,
            left + size + MINIMAP_FRAME_PADDING, top + size + MINIMAP_FOOTER,
            fill="#080a0f", outline="#596171", width=2,
        )
        if "fog" in self.stage_events:
            self.canvas.create_text(left+size/2, top+size/2,
                                    text="濃霧により地図を確認できない", fill="#9fb8c8")
            return
        memory = self.exploration
        self.canvas.create_rectangle(left, top, left+size, top+size, fill="#303541", outline="")
        for wx, wy, ww, wh in self.walls:
            self.canvas.create_rectangle(mx(wx), my(wy), mx(wx+ww), my(wy+wh), fill="#555b68", outline="")
        if not self.door_open or self.boss_gate_locked:
            self.canvas.create_rectangle(mx(stage(760)), my(stage(615)), mx(stage(1160)), my(stage(685)), fill="#b34bcf", outline="")
        # Cover unknown terrain before drawing any markers.
        for x1, y1, x2, y2 in memory.unknown_rectangles(WORLD_SIZE):
            self.canvas.create_rectangle(mx(x1), my(y1), mx(x2), my(y2),
                                         fill="#05070b", outline="")
        def marker(x, y, color, radius=3, label=""):
            if memory.cell(x, y) not in memory.discovered:
                return
            self.canvas.create_oval(mx(x)-radius, my(y)-radius, mx(x)+radius, my(y)+radius, fill=color, outline="")
            if label:
                self.canvas.create_text(mx(x)+5, my(y), anchor="w", text=label, fill=color, font=("Yu Gothic UI", 8))
        for relic in self.relics:
            if not relic.collected:
                marker(relic.x, relic.y, relic.color)
        for chest in self.chests:
            if not chest.opened and memory.cell(chest.x, chest.y) in memory.discovered:
                x, y = mx(chest.x), my(chest.y)
                self.canvas.create_rectangle(x - 3, y - 2, x + 3, y + 2, fill="#ffd581", outline="")
        for enemy in self.enemies:
            if memory.cell(enemy.x, enemy.y) in memory.visible and not self._line_blocked(self.px, self.py, enemy.x, enemy.y):
                marker(enemy.x, enemy.y, "#ee5b55", 4 if enemy.boss else 2)
        marker(stage(960), stage(1660), "#65b8f2", label="祠")
        marker(*ARENA_EXIT, "#70e0af", label="階段" if self.dungeon_number < 3 else "出口")
        marker(self.px, self.py, "#ffffff", 4)
        self.canvas.create_text(left, top+size+13, anchor="w", text="MAP  黒:未探索  点:発見した遺物", fill="#aeb5c4", font=("Yu Gothic UI", 8))

    # ------------------------------------------------------------------
    # Small shared helpers
    # ------------------------------------------------------------------

    def _queue_story(self, speaker: str, dialogue: str, seconds: float) -> None:
        if not self.story_queue:
            self.story_time_left = seconds
        self.story_queue.append((speaker, dialogue, seconds))

    def _update_story(self, dt: float) -> None:
        if not self.story_queue:
            return
        self.story_time_left -= dt
        while self.story_queue and self.story_time_left <= 0:
            self.story_queue.popleft()
            if self.story_queue:
                self.story_time_left += self.story_queue[0][2]

    def _say(self, message: str, seconds: float = 3.0) -> None:
        self.message = message
        self.message_until = time.perf_counter() + seconds

    def _has(self, key: str) -> bool:
        return any(r.key == key and r.collected for r in self.relics)

    @staticmethod
    def _rect_in_view(
        x: float, y: float, w: float, h: float,
        view_width: int, view_height: int, margin: float = 0,
    ) -> bool:
        """Include edge-overlapping sprites and outlines when culling draws."""
        return (
            x + w >= -margin and y + h >= -margin
            and x <= view_width + margin and y <= view_height + margin
        )

    @staticmethod
    def _distance(x1: float, y1: float, x2: float, y2: float) -> float:
        return math.hypot(x2 - x1, y2 - y1)

    def run(self) -> None:
        self.root.mainloop()

    def verify_startup(self) -> None:
        """Exercise initialization and runtime sprite loading without showing a window."""
        self.root.update_idletasks()
        if len(self.player_sprites) != 12:
            raise RuntimeError(f"player sprite groups: {len(self.player_sprites)}, expected 12")
        if len(self.enemy_sprites) != 6:
            raise RuntimeError(f"enemy sprite sets: {len(self.enemy_sprites)}, expected 6")
        if set(self.ally_sprites) != set(ALLY_STYLES):
            raise RuntimeError("one or more companion sprites failed to load")
        if self.ally_animations and set(self.ally_animations) != set(ALLY_STYLES):
            raise RuntimeError("one or more companion animations failed to load")
        if set(self.relic_sprites) != set(RELIC_KEYS):
            raise RuntimeError("one or more relic sprites failed to load")
        if set(self.boss_projectile_sprites) != set(BOSS_PROJECTILE_STYLES):
            raise RuntimeError("one or more boss projectile sprite sets failed to load")
        if any(
            len(frames) != BOSS_PROJECTILE_DIRECTIONS
            for frames in self.boss_projectile_sprites.values()
        ):
            raise RuntimeError("a boss projectile sprite set is incomplete")
        if any(len(frames) != 4 for frames in self.player_sprites.values()):
            raise RuntimeError("a player animation does not contain four frames")
        if any(
            len(frames) != 4
            for enemy in self.enemy_sprites.values()
            for frames in enemy.values()
        ):
            raise RuntimeError("an enemy animation does not contain four frames")
        start_x = self.px
        self.keys = {"d"}
        self._update(1 / 60)
        if self.px <= start_x:
            raise RuntimeError("movement input was not applied within one update frame")
        self.keys.clear()
        self.ui_mode = "playing"
        self._draw()
        self._draw_ui(WIDTH, HEIGHT, 24, 24)
        self.root.destroy()


def main() -> None:
    if "--smoke-test" in sys.argv:
        class DummyWidget:
            def __init__(self, *args, **kwargs) -> None:
                self.tk = self

            def call(self, *args, **kwargs):
                return None

            def __getattr__(self, _name):
                return lambda *args, **kwargs: None

            @contextmanager
            def group(self, *args, **kwargs):
                yield True

            def winfo_width(self) -> int:
                return WIDTH

            def winfo_height(self) -> int:
                return HEIGHT

            def width(self) -> int:
                return 96

            def height(self) -> int:
                return 96

            def transparency_get(self, *_args) -> bool:
                return True

            def zoom(self, *_args):
                return self

            def subsample(self, *_args):
                return self

        global FrameCanvas
        original_widgets = tk.Tk, tk.Canvas, tk.PhotoImage, FrameCanvas
        try:
            tk.Tk = tk.Canvas = tk.PhotoImage = FrameCanvas = DummyWidget
            game = DarkRuins2D(hidden=True)
            game.verify_startup()
        finally:
            tk.Tk, tk.Canvas, tk.PhotoImage, FrameCanvas = original_widgets
        print("Headless smoke test passed: startup, sprites, rendering, HUD, and input movement.")
        return
    DarkRuins2D().run()


if __name__ == "__main__":
    main()
