"""settings.py: constants, colors, difficulty ramp, hazard/boss tuning, and level recipes."""

WINDOW_WIDTH, WINDOW_HEIGHT = 920, 720
CANVAS_WIDTH, CANVAS_HEIGHT = 860, 540

# Colors (dark arcade theme)
BG_COLOR, PANEL_COLOR, CANVAS_BG = "#131722", "#1E2433", "#0D1017"
TEXT_COLOR, MUTED_TEXT = "#F4F6FB", "#9AA5B8"
ACCENT_BLUE, ACCENT_GREEN, ACCENT_AMBER, ACCENT_RED = "#3B82F6", "#10B981", "#F59E0B", "#EF4444"
GHOST_STIPPLE, CURSOR_COLOR = "gray25", "#FACC15"

# Paint colors double as per-level target colors
PAINT_COLORS = [("Cyan", "#38BDF8"), ("Gold", "#FACC15"), ("Pink", "#F472B6"), ("Mint", "#34D399")]
BRUSH_SIZES = [2, 4, 7, 11]
DEFAULT_PAINT_COLOR, DEFAULT_BRUSH_WIDTH = "#38BDF8", 4

# Bullet & hazard colors
NORMAL_BULLET_COLOR, HOMING_BULLET_COLOR = "#F43F5E", "#C084FC"   # red shots / purple homing
PATTERN_BULLET_COLOR, BOSS_BULLET_COLOR = "#38BDF8", "#FB7185"    # blue bouncers / boss
BOMB_WARN_COLOR, BOMB_BLAST_COLOR = "#F59E0B", "#EF4444"
LASER_WARN_COLOR, LASER_BEAM_COLOR = "#FB923C", "#F43F5E"

GAME_CONFIG = {
    "lives": 3, "base_spawn_ms": 1120, "min_spawn_ms": 430, "ramp_per_second": 0.0055, "ramp_per_level": 0.085,
    "points_per_segment": 8, "greed_bonus_per_point": 5,
    "normal_speed": 3.05, "homing_speed": 2.85, "homing_turn_rate": 0.048, "pattern_bullet_speed": 3.25,
    "boss_bullet_hp": 5, "boss_attack_duration_s": 10.0, "boss_pattern_interval_s": 0.42, "boss_pattern_rays": 14,
    "boss_pattern_speed": 4.25, "boss_tired_homing_interval_s": 1.75, "boss_weak_move_speed": 3.35,
    "boss_weak_pattern_interval_s": 0.82, "boss_post_hit_delay_s": 1.35,
    "bomb_fuse_s": 1.40, "bomb_radius": 74, "laser_telegraph_s": 1.05, "laser_active_s": 0.95, "laser_half_width": 18,
}

# Progression: red -> bouncing blue -> homing purple -> laser & bomb -> boss (final level)
LEVELS = [
    {"name": "Level 1: Red Shots", "shape": "circle", "segments": 64, "mechanics": ["normal"],
     "objective": "Trace 100% of the circle outline cleanly with your Pencil, then press SPACE to finish.",
     "description": "New Element — Red Shots: Aimed red bullets fly in from the edges and get denser as the tempo rises."},
    {"name": "Level 2: Bouncing Blue", "shape": "diamond", "segments": 72, "mechanics": ["normal", "pattern"],
     "objective": "Trace 100% of the diamond outline with Pencil/Eraser, then press SPACE to finish.",
     "description": "New Element — Bouncing Blue Bullets: Blue bullets enter from the borders and ricochet around the arena."},
    {"name": "Level 3: Homing Purple", "shape": "triangle", "segments": 72, "mechanics": ["normal", "pattern", "homing"],
     "objective": "Trace 100% of the triangle outline while managing purple homing shots, then press SPACE.",
     "description": "New Element — Homing Purple Bullets: Purple shots curve toward your cursor and can collide with blue bullets to clear them."},
    {"name": "Level 4: Lasers & Bombs", "shape": "hourglass", "segments": 84,
     "mechanics": ["normal", "pattern", "homing", "laser", "bomb"],
     "objective": "Trace 100% of the hourglass outline while avoiding telegraphed hazards, then press SPACE.",
     "description": "New Elements — Lasers & Bombs: Dashed lines telegraph a laser beam; expanding rings telegraph a bomb blast that scatters red shrapnel."},
    {"name": "Level 5: Boss Finale", "shape": "star5", "segments": 108, "mechanics": ["boss_only"],
     "objective": "Defeat the 5-HP Boss and trace 100% of the star outline, then press SPACE to win.",
     "description": "New Element — Boss Finale: 10s special attacks (blue balls join at 3 HP or lower), then the boss moves—lead bombs or purple homing shots into it."},
]

TRACE_CORRIDOR, MIN_COMPLETION_ACCURACY, BULLET_RADIUS, HIT_DISTANCE = 15, 55, 6, 13
INVULNERABLE_SECONDS, DRAW_LOCKOUT_MULTIPLIER, HIGH_SCORE_FILE = 2.0, 2.0, "highscore.txt"
