"""main.py: entry point for Trace & Dodge; switches screens and saves/loads the high score."""

import tkinter as tk
from game_screen import GameScreen
from screens import EndScreen, InstructionsScreen, StartScreen
from settings import BG_COLOR, HIGH_SCORE_FILE, WINDOW_HEIGHT, WINDOW_WIDTH


class TraceAndDodgeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Trace & Dodge")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.resizable(False, False)
        self.configure(bg=BG_COLOR)
        self.high_score = self._load_high_score()
        container = tk.Frame(self, bg=BG_COLOR)
        container.pack(fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.start_screen = StartScreen(container, self.start_game, lambda: self.instructions_screen.tkraise(), self.quit_app)
        self.instructions_screen = InstructionsScreen(container, self.go_to_menu)
        self.game_screen = GameScreen(container, self.finish_game, self.quit_app)
        self.end_screen = EndScreen(container, self.start_game, self.go_to_menu, self.quit_app)
        for screen in (self.start_screen, self.instructions_screen, self.game_screen, self.end_screen):
            screen.grid(row=0, column=0, sticky="nsew")
        self.go_to_menu()

    def go_to_menu(self):
        self.game_screen.stop_loops()
        self.start_screen.set_high_score(self.high_score)
        self.start_screen.tkraise()

    def start_game(self):
        self.game_screen.tkraise()
        self.game_screen.start_new_game()

    def finish_game(self, won, final_score, stats=None):
        is_new_record = final_score > self.high_score
        if is_new_record:
            self.high_score = final_score
            try:
                with open(HIGH_SCORE_FILE, "w", encoding="utf-8") as f:
                    f.write(str(max(0, int(final_score))))
            except OSError:
                pass
        self.end_screen.show_result(won, final_score, self.high_score, is_new_record, stats=stats)
        self.end_screen.tkraise()

    def quit_app(self):
        self.game_screen.stop_loops()
        self.destroy()

    def _load_high_score(self):
        try:
            with open(HIGH_SCORE_FILE, "r", encoding="utf-8") as f:
                return max(0, int(f.read().strip()))
        except (ValueError, OSError):
            return 0


if __name__ == "__main__":
    TraceAndDodgeApp().mainloop()
