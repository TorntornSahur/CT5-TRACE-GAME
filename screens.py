"""screens.py: StartScreen, InstructionsScreen, and EndScreen (win / game over summary)."""

import tkinter as tk
from settings import ACCENT_AMBER, ACCENT_BLUE, ACCENT_GREEN, ACCENT_RED, BG_COLOR, MUTED_TEXT, PANEL_COLOR, TEXT_COLOR


def _label(parent, text, size, color=TEXT_COLOR, bold=True, pady=0, **kw):
    lbl = tk.Label(parent, text=text, font=("Helvetica", size, "bold" if bold else "normal"), bg=PANEL_COLOR, fg=color, **kw)
    lbl.pack(pady=pady)
    return lbl


def _button(parent, text, command, bg, fg=TEXT_COLOR, size=12, width=20, pady=6, bold=True):
    tk.Button(parent, text=text, command=command, font=("Helvetica", size, "bold" if bold else "normal"), bg=bg, fg=fg,
              width=width, pady=7, relief="flat", cursor="hand2").pack(pady=pady)


def _card(screen, padx, pady):
    card = tk.Frame(screen, bg=PANEL_COLOR, padx=padx, pady=pady)
    card.place(relx=0.5, rely=0.5, anchor="center")
    return card


class StartScreen(tk.Frame):
    """Landing screen with title and navigation buttons."""

    def __init__(self, parent, on_start, on_instructions, on_exit):
        super().__init__(parent, bg=BG_COLOR)
        box = _card(self, 40, 35)
        _label(box, "TRACE & DODGE", 28, pady=(0, 6))
        _label(box, "Trace the faint shape, master each new hazard, and defeat the boss!", 12, MUTED_TEXT, False, (0, 18))
        self.high_score_label = _label(box, "High Score: 0", 13, ACCENT_AMBER, pady=(0, 24))
        _button(box, "Start Game", on_start, ACCENT_GREEN, "#052E16", 13)
        _button(box, "How to Play", on_instructions, ACCENT_BLUE)
        _button(box, "Exit", on_exit, "#334155", size=11, pady=(12, 0), bold=False)

    def set_high_score(self, score):
        self.high_score_label.config(text=f"High Score: {score}")


class InstructionsScreen(tk.Frame):
    RULES = """1. TRACING:
   • Hold the mouse to draw with the Pencil [Q]; switch to the Eraser with [W]. Ctrl+Z undoes a stroke.
   • Trace 100% of the faint outline, then press SPACE to finish the level. ESC pauses.

2. LEVELS & REWARDS:
   • Red -> Bouncing Blue -> Homing Purple -> Lasers & Bombs -> Boss.
   • Finishing a level grants +1 Life (up to max); 100% accuracy also grants +1 Max Life & +1 Life.
   • Getting hit clears bullets, makes you briefly invulnerable, and locks drawing for a moment.

3. 5-HP BOSS FINALE:
   • Hit the boss with purple homing shots, bombs, or lasers to change its pattern & clear bullets.
   • The boss is NOT hurt when you die."""

    def __init__(self, parent, on_back):
        super().__init__(parent, bg=BG_COLOR)
        card = _card(self, 36, 24)
        _label(card, "HOW TO PLAY", 22, pady=(0, 10))
        _label(card, self.RULES, 10, bold=False, pady=(0, 18), justify="left")
        _button(card, "Back to Menu", on_back, ACCENT_BLUE, width=18, pady=0)


class EndScreen(tk.Frame):
    """Displayed when the player wins all levels or runs out of lives."""

    def __init__(self, parent, on_restart, on_menu, on_exit):
        super().__init__(parent, bg=BG_COLOR)
        card = _card(self, 40, 35)
        self.title_label = _label(card, "GAME OVER", 26, ACCENT_RED, pady=(0, 10))
        self.summary_label = _label(card, "Final Score: 0", 12, bold=False, pady=(0, 8), justify="center")
        self.record_label = _label(card, "", 12, ACCENT_AMBER, pady=(0, 22))
        _button(card, "Play Again (Restart)", on_restart, ACCENT_GREEN, "#052E16", width=22)
        _button(card, "Main Menu", on_menu, ACCENT_BLUE, size=11, width=22)
        _button(card, "Exit", on_exit, "#334155", size=11, width=22, pady=(10, 0), bold=False)

    def show_result(self, won, final_score, high_score, is_new_record, stats=None):
        self.title_label.config(text="YOU WIN!" if won else "GAME OVER", fg=ACCENT_GREEN if won else ACCENT_RED)
        text = f"Final Score:  {final_score}   |   High Score: {high_score}"
        if stats:
            text += (f"\nLevels Clear: {stats['levels_cleared']}/{stats['total_levels']}\nLives Left:   {stats['lives']}/"
                     f"{stats['max_lives']}\nAccuracy:     {stats['accuracy_pct']}%\nTime Elapsed: {stats['elapsed_s']:.1f}s")
        self.summary_label.config(text=text)
        self.record_label.config(text="NEW HIGH SCORE!" if is_new_record else "")
