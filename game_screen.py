"""game_screen.py: gameplay canvas (tracing, hazards, 5-HP boss). Timers use a game clock that only runs while playing."""

import math
import random
import time
import tkinter as tk
from settings import *
from shapes import get_shape_segments, point_to_segment_distance as seg_dist

CFG, FONT = GAME_CONFIG, "Helvetica"
# Bullet kinds: (fill, rim, radius, speed key, aim spread)
STYLE = {"normal": (NORMAL_BULLET_COLOR, "#FFE4E6", BULLET_RADIUS, "normal_speed", 0.22),
         "pattern": (PATTERN_BULLET_COLOR, "#E0F2FE", BULLET_RADIUS + 2, "pattern_bullet_speed", 0.55),
         "homing": (HOMING_BULLET_COLOR, "#F3E8FF", BULLET_RADIUS + 1, "homing_speed", 0.0)}
# Per level: (red shots, red chance, blue cap, blue chance, homing cap, homing chance)
SPAWN = [(3, 1.0, 0, 0, 0, 0), (2, 0.85, 10, 0.98, 0, 0), (2, 0.85, 5, 0.75, 6, 0.98), (1, 0.75, 4, 0.70, 2, 0.75)]


def _norm(angle):
    """Keep an angle in radians within [-pi, pi)."""
    return (angle + math.pi) % (2 * math.pi) - math.pi


def _inside(x, y):
    return 0.0 <= x <= CANVAS_WIDTH and 0.0 <= y <= CANVAS_HEIGHT


class GameScreen(tk.Frame):
    CELL = 24

    def __init__(self, parent, on_game_over, on_exit):
        super().__init__(parent, bg=BG_COLOR)
        self.on_game_over, self.on_exit = on_game_over, on_exit
        self.is_running = self.is_paused = self.awaiting_level_continue = self.is_drawing = False
        self.loop_job = self.spawn_job = self.boss = self.last_mouse = self._hud_sig = None
        self.last_real, self.clock = time.monotonic(), 0.0
        self.cursor_pos, self.cursor_items = (CANVAS_WIDTH * 0.5, CANVAS_HEIGHT * 0.65), []
        self.pointer_over, self.os_cursor = True, ""
        self.tool_mode, self.paint_color, self.brush_width = "brush", DEFAULT_PAINT_COLOR, DEFAULT_BRUSH_WIDTH
        self.target_color, self.target_width = DEFAULT_PAINT_COLOR, DEFAULT_BRUSH_WIDTH
        self.score = self.level_score = self.level_index = 0
        self.max_lives = self.lives = CFG["lives"]
        self.invincible_until = self.draw_locked_until = self.on_track_weight = self.total_drawn_weight = 0.0
        self.current_stroke, self.stroke_history, self.segments, self.segment_grid = [], [], [], {}
        self.bullets, self.bombs, self.lasers = [], [], []
        self._build_ui()
        for event in ("<Motion>", "<Leave>"):
            self.winfo_toplevel().bind(event, self._on_toplevel_motion, add="+")

    def _build_ui(self):
        def lbl(parent, text, size=11, fg=TEXT_COLOR, bg=PANEL_COLOR, bold=True, **kw):
            return tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"), bg=bg, fg=fg, **kw)

        hud = tk.Frame(self, bg=PANEL_COLOR, padx=12, pady=8)
        hud.pack(fill="x", padx=20, pady=(10, 5))
        self.level_label, self.score_label = lbl(hud, "Level 1"), lbl(hud, "Score: 0", fg=ACCENT_GREEN)
        self.progress_label, self.accuracy_label = lbl(hud, "Traced: 0%", fg="#38BDF8"), lbl(hud, "Acc: --%", fg=ACCENT_AMBER)
        self.lives_label = lbl(hud, "Lives: 3/3", fg=ACCENT_RED)
        for widget in (self.level_label, self.score_label, self.progress_label, self.accuracy_label):
            widget.pack(side="left", padx=8)
        self.lives_label.pack(side="right")

        info = tk.Frame(self, bg=PANEL_COLOR, padx=12, pady=6, highlightbackground="#2D3748", highlightthickness=1)
        info.pack(fill="x", padx=20, pady=(2, 4))
        self.objective_label = lbl(info, "", 10, ACCENT_GREEN, anchor="w", justify="left")
        self.level_desc_label = lbl(info, "", 9, bold=False, anchor="w", justify="left")
        for widget in (self.objective_label, self.level_desc_label):
            widget.pack(fill="x")
        self.feedback_label = lbl(self, "", 9, ACCENT_AMBER, bg=BG_COLOR)
        self.feedback_label.pack(pady=(1, 2))

        self.canvas_holder = tk.Frame(self, bg=BG_COLOR)
        self.canvas_holder.pack(padx=20)
        self.canvas = tk.Canvas(self.canvas_holder, width=CANVAS_WIDTH, height=CANVAS_HEIGHT, bg=CANVAS_BG,
                                highlightthickness=2, highlightbackground="#2D3748", cursor="none")
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        for event in ("<Motion>", "<Enter>", "<Leave>"):
            self.canvas.bind(event, lambda e: self._move_cursor(*self._to_canvas(e)))
        self.bind_all("<FocusOut>", lambda _e: self._set_paused(True) if self._can_act() else None)
        self.bind_all("<space>", self._on_space_press)
        self.bind_all("<Escape>", lambda _e: self._set_paused(not self.is_paused))
        for key in ("<Control-z>", "<Control-Z>"):
            self.bind_all(key, lambda _e: self._undo_stroke())
        for key, mode in (("q", "brush"), ("Q", "brush"), ("w", "eraser"), ("W", "eraser")):
            self.bind_all(f"<{key}>", lambda _e, m=mode: self._set_tool_mode(m))

        controls = tk.Frame(self, bg=BG_COLOR)
        controls.pack(fill="x", padx=20, pady=8)
        lbl(controls, "Q Pencil  •  W Eraser  •  Ctrl+Z Undo  •  SPACE Finish  •  ESC Pause", 9, MUTED_TEXT, BG_COLOR).pack(side="left")
        for text, cmd, bg, fg in (("Exit", lambda: (self.stop_loops(), self.on_exit()), "#334155", TEXT_COLOR),
                                  ("Restart", self.start_new_game, ACCENT_AMBER, "#111827")):
            tk.Button(controls, text=text, command=cmd, font=(FONT, 10, "bold"), bg=bg, fg=fg, relief="flat", padx=14,
                      pady=4, cursor="hand2").pack(side="right", padx=(8, 0))

        self.pause_overlay = lbl(self.canvas_holder, "PAUSED\nPress ESC to resume.", 16, ACCENT_AMBER, "#090C12",
                                 padx=28, pady=20, highlightbackground=ACCENT_AMBER, highlightthickness=2)
        box = self.level_summary_overlay = tk.Frame(self.canvas_holder, bg=PANEL_COLOR, padx=32, pady=24,
                                                    highlightbackground=ACCENT_GREEN, highlightthickness=2)
        self.summary_title_label, self.summary_stats_label = lbl(box, "", 20, ACCENT_GREEN), lbl(box, "", 12, bold=False)
        for widget in (self.summary_title_label, self.summary_stats_label):
            widget.pack(pady=8)
        tk.Button(box, text="Continue to Next Level", command=self._continue_after_level_summary, font=(FONT, 12, "bold"),
                  bg=ACCENT_GREEN, fg="#052E16", padx=18, pady=7, relief="flat", cursor="hand2").pack()

    def _set_feedback(self, message, color):
        self.feedback_label.config(text=message, fg=color)

    def _can_act(self):
        return self.is_running and not self.is_paused and not self.awaiting_level_continue

    def _is_boss_level(self):
        return "boss_only" in LEVELS[self.level_index]["mechanics"]

    def _count(self, kind):
        return sum(1 for b in self.bullets if b["kind"] == kind)

    def _heat(self):
        return min(3.25, 1.05 + self.clock * CFG["ramp_per_second"] + self.level_index * CFG["ramp_per_level"])

    def _accuracy(self):
        if self.total_drawn_weight <= 0.0:
            return None
        return int(round(max(0.0, min(1.0, self.on_track_weight / self.total_drawn_weight)) * 100))

    def _circle(self, x, y, r, **kw):
        return self.canvas.create_oval(x - r, y - r, x + r, y + r, **kw)

    def _place_circle(self, item, x, y, r):
        self.canvas.coords(item, x - r, y - r, x + r, y + r)

    def _normalize_layers(self):
        """Strict z-order, bottom to top."""
        for tag in ("bullet", "ghost_template", "user_ink", "hazard", "cursor"):
            self.canvas.tag_raise(tag)

    def _set_tool_mode(self, mode):
        if self._can_act():
            self.tool_mode, self.is_drawing, self.last_mouse = mode, False, None
            self._set_feedback("Pencil active [Q]." if mode == "brush" else "Eraser active [W] — drag to erase.", ACCENT_BLUE)

    def _on_space_press(self, _event):
        if self.awaiting_level_continue:
            self._continue_after_level_summary()
        elif self._can_act():
            acc = self._accuracy() or 0
            if self._is_boss_level() and self.boss:
                self._set_feedback("Defeat the Boss (5 HP) first! Hit it with purple homing, bombs, or lasers.", ACCENT_RED)
            elif not all(s["done"] for s in self.segments):
                self._set_feedback("Finish tracing 100% of the shape first!", ACCENT_AMBER)
            elif acc < MIN_COMPLETION_ACCURACY:
                self._set_feedback(f"Accuracy is {acc}% (need {MIN_COMPLETION_ACCURACY}%+). Keep refining the outline!", ACCENT_RED)
            else:
                self._show_level_summary()

    def _undo_stroke(self):
        if self.stroke_history:
            for rec in self.stroke_history.pop():
                rec["alive"] = False
                self.canvas.delete(rec["id"])
            self._recompute_accuracy()

    def _recompute_accuracy(self):
        """Rebuild traced segments and accuracy from the live ink records only."""
        for seg in self.segments:
            seg["done"] = False
        self.on_track_weight = self.total_drawn_weight = 0.0
        for rec in (r for stroke in self.stroke_history for r in stroke if r["alive"] and r["kind"] == "line"):
            self._evaluate_line(rec["x1"], rec["y1"], rec["x2"], rec["y2"], award_points=False)

    def _set_paused(self, paused):
        if not self.is_running or self.awaiting_level_continue or paused == self.is_paused:
            return
        self.is_paused = paused
        if paused:
            self.pause_overlay.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.pause_overlay.place_forget()
        self._set_feedback("Paused. Press ESC to resume." if paused else "Resumed!", ACCENT_AMBER if paused else ACCENT_GREEN)
        self._sync_cursor()

    def start_new_game(self):
        self.stop_loops()
        self.pause_overlay.place_forget()
        self.level_summary_overlay.place_forget()
        self.score = self.level_index = 0
        self.max_lives = self.lives = CFG["lives"]
        self.clock = self.invincible_until = self.draw_locked_until = 0.0
        self.is_running, self.awaiting_level_continue, self.last_real = True, False, time.monotonic()
        self._load_level(0)
        self._game_tick()
        self._spawn_bullet_loop()

    def stop_loops(self):
        self.is_running = self.is_paused = False
        self._sync_cursor()
        for job in (self.loop_job, self.spawn_job):
            if job is not None:
                self.after_cancel(job)
        self.loop_job = self.spawn_job = None

    def _load_level(self, index):
        self.canvas.delete("all")
        for coll in (self.segments, self.stroke_history, self.current_stroke, self.bullets, self.bombs, self.lasers):
            coll.clear()
        self.boss, self.is_drawing, self.last_mouse, self._hud_sig = None, False, None, None
        self.level_score = self.on_track_weight = self.total_drawn_weight = 0.0
        level = LEVELS[index]
        self.target_color, self.target_width = PAINT_COLORS[index % 4][1], BRUSH_SIZES[index % len(BRUSH_SIZES)]
        vertices, raw = get_shape_segments(level["shape"], CANVAS_WIDTH // 2, CANVAS_HEIGHT // 2 + 22, level["segments"])
        dim = "#" + "".join(f"{int(int(self.target_color[i:i + 2], 16) * 0.34):02x}" for i in (1, 3, 5))
        for i, (x1, y1) in enumerate(vertices):
            x2, y2 = vertices[(i + 1) % len(vertices)]
            self.canvas.create_line(x1, y1, x2, y2, fill=dim, width=self.target_width, stipple=GHOST_STIPPLE,
                                    capstyle="round", joinstyle="round", tags="ghost_template")
        self.segments.extend({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "done": False} for x1, y1, x2, y2 in raw)
        self.segment_grid.clear()
        for idx, s in enumerate(self.segments):
            pad = TRACE_CORRIDOR + 6
            for cell in self._cells(min(s["x1"], s["x2"]) - pad, min(s["y1"], s["y2"]) - pad,
                                    max(s["x1"], s["x2"]) + pad, max(s["y1"], s["y2"]) + pad):
                self.segment_grid.setdefault(cell, []).append(idx)
        if "boss_only" in level["mechanics"]:
            self._spawn_boss()
        self.cursor_items = [self._circle(-100, -100, 10, outline=CURSOR_COLOR, width=2, tags="cursor"),
                             self._circle(-100, -100, 3, fill=CURSOR_COLOR, outline="", tags="cursor")]
        self._sync_cursor()
        self._normalize_layers()
        self.level_label.config(text=level["name"])
        self.objective_label.config(text=f"Objective: {level['objective']}")
        self.level_desc_label.config(text=level["description"])
        self._set_feedback("", ACCENT_AMBER)

    def _cells(self, x1, y1, x2, y2):
        for gx in range(int(min(x1, x2) // self.CELL), int(max(x1, x2) // self.CELL) + 1):
            for gy in range(int(min(y1, y2) // self.CELL), int(max(y1, y2) // self.CELL) + 1):
                yield (gx, gy)

    def _to_canvas(self, event):
        return event.x_root - self.canvas.winfo_rootx(), event.y_root - self.canvas.winfo_rooty()

    def _on_toplevel_motion(self, event):
        if event.widget is not self.canvas:
            self._move_cursor(*self._to_canvas(event))

    def _move_cursor(self, x, y):
        if self._can_act():
            self.cursor_pos = (max(4.0, min(CANVAS_WIDTH - 4.0, float(x))), max(4.0, min(CANVAS_HEIGHT - 4.0, float(y))))
        self.pointer_over = _inside(x, y)
        self._sync_cursor()

    def _sync_cursor(self):
        """Redraw the custom cursor; the OS cursor is hidden while the pointer is over the canvas."""
        active, cur = self._can_act(), "none" if self._can_act() and self.pointer_over else ""
        if cur != self.os_cursor:
            self.os_cursor = cur
            self.winfo_toplevel().configure(cursor=cur)
            self.canvas.configure(cursor=cur)
        if len(self.cursor_items) != 2:
            return
        if not active:
            self.is_drawing, self.last_mouse = False, None
        ring, core = self.cursor_items
        (x, y), w, eraser = self.cursor_pos, self.brush_width, self.tool_mode == "eraser"
        radius = max(9, round(w * 1.45)) if eraser else max(5, round(w * 0.85 + 3))
        col = ACCENT_RED if (self.clock < self.invincible_until) else ACCENT_AMBER if (self.clock < self.draw_locked_until) else "#E2E8F0" if eraser else self.paint_color
        state = "normal" if active else "hidden"
        self._place_circle(ring, x, y, radius)
        self.canvas.itemconfig(ring, outline=col, width=2 if eraser else max(2, min(4, round(w * 0.45 + 1))),
                               dash=(4, 3) if eraser else (), state=state)
        self._place_circle(core, x, y, max(2, min(6, round(w * 0.45 + 1))))
        self.canvas.itemconfig(core, fill=col, state=state)
        self.canvas.tag_raise("cursor")

    def _clear_bullets(self):
        for b in self.bullets:
            self.canvas.delete(b["id"])
        self.bullets.clear()

    def _clear_hazards(self):
        for item in self.bombs + self.lasers:
            for key in ("outer_id", "inner_id", "line_id"):
                self.canvas.delete(item.get(key))
        self.bombs.clear()
        self.lasers.clear()

    def _add_bullet(self, x, y, angle, speed, kind="normal", radius=None, rim=None):
        fill, rim_col, base_r, _speed_key, _spread = STYLE[kind]
        r = radius or base_r
        item = self._circle(x, y, r, fill=fill, outline=rim or rim_col, width=2 if kind == "pattern" else 1, tags="bullet")
        self.bullets.append({"kind": kind, "x": x, "y": y, "vx": math.cos(angle) * speed, "vy": math.sin(angle) * speed,
                             "angle": angle, "speed": speed, "radius": r, "id": item})

    def _edge_point(self):
        if random.random() < 0.5:
            return random.randint(30, CANVAS_WIDTH - 30), random.choice((2, CANVAS_HEIGHT - 2))
        return random.choice((2, CANVAS_WIDTH - 2)), random.randint(75, CANVAS_HEIGHT - 30)

    def _aim(self, ox, oy):
        cx, cy = self.cursor_pos if _inside(*self.cursor_pos) else (CANVAS_WIDTH * 0.5, CANVAS_HEIGHT * 0.56)
        return math.atan2(cy - oy, cx - ox)

    def _spawn_shot(self, heat, kind="normal"):
        """Aimed bullet entering from a random edge."""
        ox, oy = self._edge_point()
        _fill, _rim, _r, speed_key, spread = STYLE[kind]
        self._add_bullet(ox, oy, self._aim(ox, oy) + random.uniform(-spread, spread), CFG[speed_key] * (0.85 + 0.12 * heat), kind)

    def _spawn_bomb(self, heat, on_player=False):
        cx, cy = self.cursor_pos
        if on_player:
            bx, by = cx, cy
        elif 60 <= cx <= CANVAS_WIDTH - 60 and 85 <= cy <= CANVAS_HEIGHT - 60 and random.random() < 0.65:
            bx, by = cx + random.uniform(-45, 45), cy + random.uniform(-45, 45)
        else:
            bx, by = random.uniform(100, CANVAS_WIDTH - 100), random.uniform(115, CANVAS_HEIGHT - 85)
        bx, by, r = max(70, min(CANVAS_WIDTH - 70, bx)), max(105, min(CANVAS_HEIGHT - 70, by)), CFG["bomb_radius"]
        self.bombs.append({
            "x": bx, "y": by, "radius": r, "spawned_at": self.clock, "detonated_at": None, "blast_s": 0.40,
            "fuse_s": max(1.05, CFG["bomb_fuse_s"] / (0.85 + 0.15 * heat)),
            "outer_id": self._circle(bx, by, r, outline=BOMB_WARN_COLOR, width=2, dash=(5, 4), tags="hazard"),
            "inner_id": self._circle(bx, by, 6, outline=BOMB_WARN_COLOR, fill="#451A03", width=2, tags="hazard")})
        self._normalize_layers()

    def _spawn_laser(self, heat):
        ox, oy = self._edge_point()
        oy = max(65, oy)
        angle, beam = self._aim(ox, oy) + random.uniform(-0.14, 0.14), math.hypot(CANVAS_WIDTH, CANVAS_HEIGHT) * 1.2
        ex, ey = ox + math.cos(angle) * beam, oy + math.sin(angle) * beam
        self.lasers.append({
            "x1": ox, "y1": oy, "x2": ex, "y2": ey, "spawned_at": self.clock, "fired": False,
            "telegraph_s": max(0.85, CFG["laser_telegraph_s"] / (0.85 + 0.15 * heat)), "active_s": CFG["laser_active_s"],
            "half_width": CFG["laser_half_width"],
            "line_id": self.canvas.create_line(ox, oy, ex, ey, fill=LASER_WARN_COLOR, width=2, dash=(6, 5), tags="hazard")})
        self._normalize_layers()

    def _spawn_bullet_loop(self):
        if not self.is_running:
            return
        interval, mech = 120, LEVELS[self.level_index]["mechanics"]
        if self._can_act():
            heat, lvl = self._heat(), self.level_index
            if "boss_only" not in mech:
                shots, red_chance, *caps = SPAWN[min(lvl, 3)]
                for _ in range(shots + (lvl == 0 and heat > 1.25)):
                    if random.random() < red_chance:
                        self._spawn_shot(heat)
                for kind, cap, chance in (("pattern", caps[0], caps[1]), ("homing", caps[2], caps[3])):
                    have = self._count(kind)
                    if have < cap and random.random() < chance:
                        for _ in range(min(2 if cap >= 6 and have < cap - 2 else 1, cap - have)):
                            self._spawn_shot(heat, kind)
                if "laser" in mech and not self.lasers and random.random() < 0.22:
                    self._spawn_laser(heat)
                if "bomb" in mech and not self.bombs and random.random() < 0.22:
                    self._spawn_bomb(heat)
            interval = max(120, CFG["min_spawn_ms"], int(CFG["base_spawn_ms"] / heat))
        self.spawn_job = self.after(interval, self._spawn_bullet_loop)

    def _spawn_boss(self):
        x, y, r, hp = CANVAS_WIDTH * 0.5, CANVAS_HEIGHT * 0.42, BULLET_RADIUS + 12, CFG["boss_bullet_hp"]
        self.boss = {"x": x, "y": y, "vx": 0.0, "vy": 0.0, "radius": r, "hp": hp, "max_hp": hp, "inv_until": 0.0,
                     "last_pattern": self.clock - CFG["boss_pattern_interval_s"], "spin": 0.0, "phase": "attacking",
                     "phase_start": self.clock, "resume_at": 0.0, "weak_at": self.clock, "next_homing": self.clock,
                     "tired": 0, "style": 0,
                     "id": self._circle(x, y, r, fill=BOSS_BULLET_COLOR, outline="#FACC15", width=3, tags="bullet")}

    def _boss_tire(self, boss, heat):
        """After the stationary attack, the boss moves & bounces with a weaker attack, bombs, or a homing shot."""
        boss.update(phase="tired", phase_start=self.clock, weak_at=self.clock - CFG["boss_weak_pattern_interval_s"])
        boss["tired"] += 1
        angle, speed = random.uniform(0, math.pi * 2), CFG["boss_weak_move_speed"] * (0.85 + 0.06 * heat)
        boss["vx"], boss["vy"] = math.cos(angle) * speed, math.sin(angle) * speed
        if boss["tired"] % 2 == 0:
            self._spawn_bomb(heat, on_player=True)
            self._set_feedback(f"Boss MOVING: Bombs spawn on you! Lead one into it ({boss['hp']}/{boss['max_hp']} HP).", "#C084FC")
        else:
            self._boss_homing(boss, heat)
            self._set_feedback(f"Boss MOVING: Lead the purple homing shot into it ({boss['hp']}/{boss['max_hp']} HP).", "#C084FC")

    def _boss_homing(self, boss, heat):
        if self._count("homing") == 0:
            self._spawn_shot(heat, "homing")
        boss["next_homing"] = self.clock + CFG["boss_tired_homing_interval_s"]

    def _boss_pattern(self, boss, heat):
        """Special attack: spiral/ring waves, or a slow 4-ball volley; blue balls join at 3 HP or lower."""
        now, bx, by, spin = self.clock, boss["x"], boss["y"], boss["spin"]
        elapsed = max(0.0, now - boss["phase_start"])
        wave, blue_spd = int(elapsed / 0.42), CFG["pattern_bullet_speed"] * (0.85 + 0.10 * heat)
        blue = boss["hp"] <= 3 and self._count("pattern") < 6
        if boss["style"] % 2 == 0:
            rays, spd = max(18, CFG["boss_pattern_rays"] + 6), CFG["boss_pattern_speed"] * (1.02 + 0.14 * heat)
            for i in range(rays):
                base = 2 * math.pi * i / rays
                if wave % 3 == 0:      # tight spiral + slower counter-rotating ring
                    self._add_bullet(bx, by, spin + math.sin(elapsed * 1.4) * 0.22 + base, spd)
                    if i % 2 == 0:
                        self._add_bullet(bx, by, -spin + base, spd * 0.68)
                elif wave % 3 == 1:    # fast outer ring + gapped middle ring
                    self._add_bullet(bx, by, spin + base, spd * 1.15)
                    if i % 3 != 0:
                        self._add_bullet(bx, by, spin + base + math.pi / rays, spd * 0.82)
                else:                  # pinwheel arms with aimed drift
                    self._add_bullet(bx, by, spin + math.cos(elapsed * 1.1) * 0.16 + base, spd * (1.05 if i % 2 == 0 else 0.76))
            if blue and wave % 2 == 0:
                self._add_bullet(bx, by, spin + wave * 0.75, blue_spd, "pattern")
            boss["spin"] = _norm(spin + 0.46)
        else:
            if now < boss["last_pattern"] + max(1.15, CFG["boss_pattern_interval_s"] * 3.0):
                return
            aim, slow = self._aim(bx, by) + math.sin(elapsed * 0.9) * 0.14, CFG["normal_speed"] * (0.56 + 0.05 * heat)
            for idx, off in enumerate((-0.64, -0.21, 0.21, 0.64)):
                self._add_bullet(bx, by, aim + off, slow * (1.06 if idx in (1, 2) else 0.94), radius=14, rim="#FCA5A5")
            for off in (-0.42, 0.42) if blue else ():
                self._add_bullet(bx, by, aim + off, blue_spd, "pattern")
        boss["last_pattern"] = now

    def _damage_boss(self):
        """Boss loses 1 HP; bullets clear and its special attack resumes after a short delay."""
        boss, now = self.boss, self.clock
        if not boss or now < boss["inv_until"]:
            return
        boss["hp"] -= 1
        self.score += 80
        self.level_score += 80
        self._clear_bullets()
        if boss["hp"] <= 0:
            self.canvas.delete(boss["id"])
            self.boss = None
            self._set_feedback("BOSS DEFEATED! Press SPACE to finish the finale!", ACCENT_GREEN)
            return
        delay = CFG["boss_post_hit_delay_s"]
        boss.update(inv_until=now + INVULNERABLE_SECONDS, phase="attacking", phase_start=now + delay, resume_at=now + delay,
                    vx=0.0, vy=0.0, spin=_norm(boss["spin"] + 0.65), last_pattern=now + delay - CFG["boss_pattern_interval_s"])
        boss["style"] += 1
        self.canvas.itemconfig(boss["id"], fill="#F59E0B", outline="#FEF08A")
        self._set_feedback(f"BOSS HIT! {boss['hp']}/{boss['max_hp']} HP left • Bullets cleared, attack resumes in {delay:.1f}s!",
                           ACCENT_AMBER)

    def _update_boss(self, boss, scale, heat):
        now = self.clock
        if boss["phase"] == "attacking" and now - boss["phase_start"] >= CFG["boss_attack_duration_s"]:
            self._boss_tire(boss, heat)
        attacking, cooling, invuln = boss["phase"] == "attacking", now < boss["resume_at"], now < boss["inv_until"]
        if attacking:
            boss["vx"] = boss["vy"] = 0.0
        r = boss["radius"]
        boss["x"], boss["y"], vx, vy, bounced = self._bounce(boss["x"] + boss["vx"] * scale, boss["y"] + boss["vy"] * scale,
                                                             boss["vx"], boss["vy"], r)
        if bounced:
            boss["vx"], boss["vy"] = vx, vy
        self._place_circle(boss["id"], boss["x"], boss["y"], r)
        if attacking:
            self.canvas.itemconfig(boss["id"], fill="#FDE047" if invuln and int(now * 16) % 2 == 0 else BOSS_BULLET_COLOR)
            if not cooling and now >= boss["last_pattern"] + max(0.35, CFG["boss_pattern_interval_s"]):
                self._boss_pattern(boss, heat)
            return
        self.canvas.itemconfig(boss["id"], fill="#FDE047" if invuln else "#A855F7", outline="#E9D5FF")
        if not cooling and now - boss["weak_at"] >= max(0.55, CFG["boss_weak_pattern_interval_s"]):
            rays, speed = max(5, CFG["boss_pattern_rays"] // 2), CFG["boss_pattern_speed"] * (0.55 + 0.06 * heat)
            for i in range(rays):
                self._add_bullet(boss["x"], boss["y"], boss["spin"] + 2 * math.pi * i / rays, speed)
            boss["spin"], boss["weak_at"] = _norm(boss["spin"] + 0.35), now
        if now >= boss["next_homing"]:
            if boss["tired"] % 2 == 0 and len(self.bombs) < 2:
                self._spawn_bomb(heat, on_player=True)
                boss["next_homing"] = now + CFG["boss_tired_homing_interval_s"]
            else:
                self._boss_homing(boss, heat)
            if self._count("pattern") < 3:
                self._spawn_shot(heat, "pattern")

    def _destroy_bullets(self, doomed, points_each=15):
        """Remove the given bullets (a set of ids) and award points for each."""
        for b in (b for b in self.bullets if id(b) in doomed):
            self.canvas.delete(b["id"])
        self.bullets = [b for b in self.bullets if id(b) not in doomed]
        self.score += points_each * len(doomed)
        self.level_score += points_each * len(doomed)

    def _hazard_hits_enemies(self, dist_fn, reach):
        """Destroy blue/purple bullets and damage the boss for anything within `reach` of a bomb or laser."""
        self._destroy_bullets({id(b) for b in self.bullets
                               if b["kind"] != "normal" and dist_fn(b["x"], b["y"]) <= reach + b["radius"]})
        if self.boss and dist_fn(self.boss["x"], self.boss["y"]) <= reach + self.boss["radius"]:
            self._damage_boss()

    def _resolve_homing_collisions(self):
        removed, boss_hit = set(), False
        for hb in [b for b in self.bullets if b["kind"] == "homing"]:
            target = next((p for p in self.bullets if p["kind"] == "pattern" and id(p) not in removed and
                           math.hypot(hb["x"] - p["x"], hb["y"] - p["y"]) <= hb["radius"] + p["radius"] + 2), None)
            if target:
                removed.update((id(hb), id(target)))
            elif self.boss and math.hypot(hb["x"] - self.boss["x"], hb["y"] - self.boss["y"]) <= hb["radius"] + self.boss["radius"] + 3:
                boss_hit = True
                removed.add(id(hb))
        self._destroy_bullets(removed, points_each=20)
        if boss_hit:
            self._damage_boss()

    def _bounce(self, nx, ny, vx, vy, r):
        bounced = False
        if nx < r or nx > CANVAS_WIDTH - r:
            nx = 2 * r - nx if nx < r else 2 * (CANVAS_WIDTH - r) - nx
            vx, bounced = (abs(vx) if nx < CANVAS_WIDTH / 2 else -abs(vx)), True
        if ny < r or ny > CANVAS_HEIGHT - r:
            ny = 2 * r - ny if ny < r else 2 * (CANVAS_HEIGHT - r) - ny
            vy, bounced = (abs(vy) if ny < CANVAS_HEIGHT / 2 else -abs(vy)), True
        return nx, ny, vx, vy, bounced

    def _move_bullets(self, scale):
        kept, (cx, cy) = [], self.cursor_pos
        for b in self.bullets:
            if b["kind"] == "homing" and _inside(cx, cy):
                turn = CFG["homing_turn_rate"] * scale
                b["angle"] = _norm(b["angle"] + max(-turn, min(turn, _norm(math.atan2(cy - b["y"], cx - b["x"]) - b["angle"]))))
                b["vx"], b["vy"] = math.cos(b["angle"]) * b["speed"], math.sin(b["angle"]) * b["speed"]
            nx, ny = b["x"] + b["vx"] * scale, b["y"] + b["vy"] * scale
            if b["kind"] == "pattern":
                nx, ny, b["vx"], b["vy"], _ = self._bounce(nx, ny, b["vx"], b["vy"], b["radius"])
            b["x"], b["y"] = nx, ny
            self._place_circle(b["id"], nx, ny, b["radius"])
            if b["kind"] == "pattern" or (-35 <= nx <= CANVAS_WIDTH + 35 and -35 <= ny <= CANVAS_HEIGHT + 35):
                kept.append(b)
            else:
                self.canvas.delete(b["id"])
        self.bullets = kept

    def _update_hazards(self, cx, cy, can_hit):
        now, hit, live_bombs, live_lasers = self.clock, False, [], []
        for bomb in self.bombs:
            bx, by, r = bomb["x"], bomb["y"], bomb["radius"]
            if bomb["detonated_at"] is None:
                elapsed = now - bomb["spawned_at"]
                self._place_circle(bomb["inner_id"], bx, by, max(6.0, min(1.0, elapsed / bomb["fuse_s"]) * r))
                if elapsed < bomb["fuse_s"]:
                    live_bombs.append(bomb)
                    continue
                bomb["detonated_at"] = now
                for i in range(12 if self._is_boss_level() else 10):
                    self._add_bullet(bx, by, 2 * math.pi * i / (12 if self._is_boss_level() else 10), CFG["normal_speed"] * 0.95)
                self.canvas.itemconfig(bomb["outer_id"], outline=BOMB_BLAST_COLOR, fill="#7F1D1D", width=3, dash=())
                self.canvas.itemconfig(bomb["inner_id"], outline="#FCA5A5", fill=BOMB_BLAST_COLOR, width=2)
                self._place_circle(bomb["inner_id"], bx, by, r)
            hit = hit or (can_hit and math.hypot(cx - bx, cy - by) <= r + HIT_DISTANCE * 0.5)
            self._hazard_hits_enemies(lambda x, y: math.hypot(x - bx, y - by), r)
            if now - bomb["detonated_at"] < bomb["blast_s"]:
                live_bombs.append(bomb)
            else:
                self.canvas.delete(bomb["outer_id"])
                self.canvas.delete(bomb["inner_id"])
        for laser in self.lasers:
            elapsed = now - laser["spawned_at"]
            if elapsed >= laser["telegraph_s"] + laser["active_s"]:
                self.canvas.delete(laser["line_id"])
                continue
            live_lasers.append(laser)
            if elapsed >= laser["telegraph_s"]:
                if not laser["fired"]:
                    laser["fired"] = True
                    self.canvas.itemconfig(laser["line_id"], fill=LASER_BEAM_COLOR, width=laser["half_width"] * 2, dash=())
                seg = (laser["x1"], laser["y1"], laser["x2"], laser["y2"])
                self._hazard_hits_enemies(lambda x, y: seg_dist(x, y, *seg), laser["half_width"])
                hit = hit or (can_hit and seg_dist(cx, cy, *seg) <= laser["half_width"] + HIT_DISTANCE * 0.45)
        self.bombs, self.lasers = live_bombs, live_lasers
        return hit

    def _game_tick(self):
        if not self.is_running:
            return
        real = time.monotonic()
        dt, self.last_real = min(real - self.last_real, 0.05), real
        if not self._can_act():
            self.loop_job = self.after(30, self._game_tick)
            return
        self.clock += dt
        heat, (cx, cy) = self._heat(), self.cursor_pos
        self._sync_cursor()
        self._move_bullets(dt * 50.0)
        if self.boss:
            self._update_boss(self.boss, dt * 50.0, heat)
        self._resolve_homing_collisions()
        can_hit = _inside(cx, cy) and not (self.clock < self.invincible_until)
        hit = self._update_hazards(cx, cy, can_hit) or (can_hit and any(
            math.hypot(b["x"] - cx, b["y"] - cy) <= HIT_DISTANCE for b in self.bullets)) or bool(
            can_hit and self.boss and math.hypot(self.boss["x"] - cx, self.boss["y"] - cy) <= self.boss["radius"] + HIT_DISTANCE * 0.5)
        if hit and not (self.clock < self.invincible_until):
            self._handle_player_hit()
            if not self.is_running:
                return
        self._normalize_layers()
        self._update_hud()
        self.loop_job = self.after(20, self._game_tick)

    def _add_ink(self, kind, x1, y1, x2, y2):
        color, w = self.paint_color, self.brush_width
        if kind == "dot":
            item = self._circle(x1, y1, w * 0.5, fill=color, outline="", tags="user_ink")
        else:
            item = self.canvas.create_line(x1, y1, x2, y2, fill=color, width=w, capstyle="round", joinstyle="round", tags="user_ink")
        self.current_stroke.append({"id": item, "kind": kind, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "width": w, "alive": True})

    def _on_mouse_down(self, event):
        if not self._can_act():
            return
        self._move_cursor(*self._to_canvas(event))
        if (self.clock < self.draw_locked_until):
            self._set_feedback(f"Drawing locked for {self.draw_locked_until - self.clock:.1f}s after damage! Cursor still moves.",
                               ACCENT_AMBER)
            return
        cx, cy = self.cursor_pos
        self.is_drawing, self.last_mouse, self.current_stroke = True, (cx, cy), []
        if self.tool_mode == "brush":
            self._add_ink("dot", cx, cy, cx, cy)
        else:
            self._erase_around(cx, cy)

    def _on_mouse_drag(self, event):
        if not self._can_act():
            return
        self._move_cursor(*self._to_canvas(event))
        if (self.clock < self.draw_locked_until):
            self.is_drawing, self.last_mouse = False, None
        if not self.is_drawing or self.last_mouse is None:
            return
        (x1, y1), (cx, cy) = self.last_mouse, self.cursor_pos
        if self.tool_mode == "brush":
            self._add_ink("line", x1, y1, cx, cy)
            self._evaluate_line(x1, y1, cx, cy)
        else:
            self._erase_around(cx, cy)
        self.last_mouse = (cx, cy)

    def _on_mouse_up(self, _event):
        self.is_drawing, self.last_mouse = False, None
        self._commit_stroke()

    def _commit_stroke(self):
        if self.current_stroke:
            self.stroke_history.append(self.current_stroke)
        self.current_stroke = []

    def _erase_around(self, ex, ey):
        r, erased = max(11.0, self.brush_width * 1.55), False
        for rec in (rec for stroke in self.stroke_history for rec in stroke if rec["alive"]):
            if seg_dist(ex, ey, rec["x1"], rec["y1"], rec["x2"], rec["y2"]) <= r + rec["width"] * 0.5:
                rec["alive"], erased = False, True
                self.canvas.delete(rec["id"])
        if erased:
            self._recompute_accuracy()

    def _evaluate_line(self, x1, y1, x2, y2, award_points=True):
        step = max(1.0, math.hypot(x2 - x1, y2 - y1))
        if step > TRACE_CORRIDOR * 3.5:
            return
        pad = TRACE_CORRIDOR + 8
        cands = sorted({i for cell in self._cells(min(x1, x2) - pad, min(y1, y2) - pad, max(x1, x2) + pad, max(y1, y2) + pad)
                        for i in self.segment_grid.get(cell, ())})
        samples, on_shape = max(2, int(step / 5.0) + 1), 0
        for i in range(samples if cands else 0):
            sx, sy = x1 + (x2 - x1) * i / (samples - 1), y1 + (y2 - y1) * i / (samples - 1)
            if min(seg_dist(sx, sy, *(self.segments[k][c] for c in ("x1", "y1", "x2", "y2"))) for k in cands) <= TRACE_CORRIDOR:
                on_shape += 1
        self.total_drawn_weight += step
        self.on_track_weight += step * on_shape / samples
        newly_done = False
        for s in (self.segments[k] for k in cands if not self.segments[k]["done"]):
            mid = seg_dist((s["x1"] + s["x2"]) * 0.5, (s["y1"] + s["y2"]) * 0.5, x1, y1, x2, y2)
            if min(mid, seg_dist(s["x2"], s["y2"], x1, y1, x2, y2)) <= TRACE_CORRIDOR:
                s["done"], newly_done = True, True
                if award_points:
                    self.score += CFG["points_per_segment"]
                    self.level_score += CFG["points_per_segment"]
        if award_points and newly_done and all(s["done"] for s in self.segments):
            acc = self._accuracy() or 0
            if self._is_boss_level() and self.boss:
                self._set_feedback("Shape 100% traced! Now defeat the Boss (5 HP) to unlock level finish!", ACCENT_AMBER)
            elif acc >= MIN_COMPLETION_ACCURACY:
                self._set_feedback(f"100% traced ({acc}% acc)! Press SPACE to finish—or keep going for accuracy & points!", ACCENT_GREEN)
            else:
                self._set_feedback(f"100% traced, but Accuracy is {acc}% (need {MIN_COMPLETION_ACCURACY}%+). Keep refining!", ACCENT_RED)

    def _handle_player_hit(self):
        """Player takes damage; the boss is never harmed or killed when the player dies."""
        self.lives -= 1
        self.is_drawing, self.last_mouse = False, None
        self._commit_stroke()
        self._clear_bullets()
        if self.lives <= 0:
            self._finish(won=False)
            return
        lockout = INVULNERABLE_SECONDS * DRAW_LOCKOUT_MULTIPLIER
        self.invincible_until, self.draw_locked_until = self.clock + INVULNERABLE_SECONDS, self.clock + lockout
        self._set_feedback(f"Hit! {INVULNERABLE_SECONDS:.1f}s invulnerable • Drawing locked {lockout:.1f}s (cursor still moves)!",
                           ACCENT_RED)

    def _finish(self, won):
        self.awaiting_level_continue = False
        self.level_summary_overlay.place_forget()
        stats = {"levels_cleared": len(LEVELS) if won else self.level_index, "total_levels": len(LEVELS),
                 "lives": max(0, self.lives), "max_lives": self.max_lives, "accuracy_pct": self._accuracy() or 0,
                 "elapsed_s": self.clock}
        self.stop_loops()
        self.on_game_over(won=won, final_score=self.score, stats=stats)

    def _show_level_summary(self):
        self.awaiting_level_continue = True
        self._sync_cursor()
        acc = self._accuracy() or 0
        greed = max(0, acc - MIN_COMPLETION_ACCURACY) * CFG["greed_bonus_per_point"]
        self.score += 100 * (self.level_index + 1) + greed
        self.level_score += 100 * (self.level_index + 1) + greed
        if self.level_index + 1 >= len(LEVELS):
            self._finish(won=True)
            return
        self._clear_bullets()
        self._clear_hazards()
        self.max_lives += acc == 100
        gained = self.lives < self.max_lives
        self.lives += gained
        parts = (["+1 Life"] if gained else []) + (["+1 Life Capacity"] if acc == 100 else [])
        reward = "Level Reward: " + (", ".join(parts) or "Lives already at max capacity")
        self.summary_title_label.config(text=f"{LEVELS[self.level_index]['name']} Complete!")
        self.summary_stats_label.config(text=f"{reward}\n\nLevel Score:  +{self.level_score} pts\nGreed Bonus:  +{greed} pts\n"
                                             f"Accuracy:     {acc}%\nTotal Score:  {self.score}\n\nPress SPACE or click Continue.")
        self.level_summary_overlay.place(relx=0.5, rely=0.5, anchor="center")
        self._set_feedback(f"Level finished! {reward}. Press SPACE or click Continue.", ACCENT_GREEN)
        self._update_hud()

    def _continue_after_level_summary(self):
        self.level_summary_overlay.place_forget()
        self.awaiting_level_continue = False
        self.level_index += 1
        self._load_level(self.level_index)

    def _update_hud(self):
        done, acc = sum(1 for s in self.segments if s["done"]), self._accuracy()
        sig = (self.score, self.lives, self.max_lives, done, acc)
        if sig != self._hud_sig:
            self._hud_sig = sig
            self.score_label.config(text=f"Score: {self.score}")
            self.progress_label.config(text=f"Traced: {int(done / len(self.segments) * 100) if self.segments else 0}%")
            self.accuracy_label.config(text=f"Acc: {acc}%" if acc is not None else "Acc: --%")
            self.lives_label.config(text=f"Lives: {'♥ ' * max(self.lives, 0)}({self.lives}/{self.max_lives})")
