#!/usr/bin/env python3
"""AutoTyper — Realistic automated keyboard typing tool"""

import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import time
import random
import sys
import os

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

def play_beep(count=1, pitch="Ping"):
    sounds = {
        "Ping":  "/System/Library/Sounds/Ping.aiff",
        "Tink":  "/System/Library/Sounds/Tink.aiff",
        "Pop":   "/System/Library/Sounds/Pop.aiff",
        "Blow":  "/System/Library/Sounds/Blow.aiff",
    }
    sound_file = sounds.get(pitch, sounds["Ping"])
    for _ in range(count):
        if sys.platform == "darwin":
            os.system(f"afplay {sound_file} 2>/dev/null &")
            time.sleep(0.18)
        elif sys.platform == "win32":
            try:
                import winsound
                winsound.Beep(800, 200)
            except Exception:
                print("\a", end="", flush=True)
        else:
            os.system('paplay /usr/share/sounds/freedesktop/stereo/bell.oga 2>/dev/null || printf "\a"')

# ---------------------------------------------------------------------------
# Keyboard adjacency map for typo simulation
# ---------------------------------------------------------------------------

KEYBOARD_NEIGHBORS: dict[str, str] = {
    "a": "sqwz",  "b": "vghn",  "c": "xdfv",  "d": "serfcx", "e": "wsdr",
    "f": "drtgvc","g": "ftyhbv","h": "gyujnb", "i": "uojk",   "j": "huikmn",
    "k": "jiolm", "l": "kop",   "m": "njk",    "n": "bhjm",   "o": "iplk",
    "p": "ol",    "q": "wa",    "r": "edft",   "s": "awedxz", "t": "rfgy",
    "u": "yihj",  "v": "cfgb",  "w": "qase",   "x": "zsdc",   "y": "tugh",
    "z": "asx",
}

# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------

BG         = "#1e1e2e"
SURFACE    = "#2a2a3e"
ACCENT     = "#7c3aed"
ACCENT2    = "#06b6d4"
TEXT       = "#e2e8f0"
TEXT_DIM   = "#94a3b8"
SUCCESS    = "#10b981"
WARNING    = "#f59e0b"
DANGER     = "#ef4444"
BORDER     = "#3f3f5c"

# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------

class AutoTyper:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("AutoTyper")
        self.root.geometry("720x640")
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        # State
        self.typing_thread: threading.Thread | None = None
        self.is_typing   = False
        self.is_paused   = False
        self.should_stop = False
        self.timer_start: float | None = None
        self.chars_typed = 0
        self.total_chars = 0
        self.live_wpm    = 0.0
        self._wpm_samples: list[float] = []   # timestamps of each typed char

        self._build_styles()
        self._build_ui()
        self._tick_timer()

    # -----------------------------------------------------------------------
    # Styles
    # -----------------------------------------------------------------------

    def _build_styles(self):
        s = ttk.Style()
        s.theme_use("clam")

        s.configure(".",
            background=BG, foreground=TEXT,
            fieldbackground=SURFACE, selectbackground=ACCENT,
            font=("Helvetica", 11))

        s.configure("Card.TFrame",   background=SURFACE, relief="flat")
        s.configure("Accent.TLabel", background=BG, foreground=ACCENT,  font=("Helvetica", 11, "bold"))
        s.configure("Dim.TLabel",    background=BG, foreground=TEXT_DIM, font=("Helvetica", 10))
        s.configure("Timer.TLabel",  background=BG, foreground=ACCENT2,  font=("Courier", 22, "bold"))
        s.configure("Status.TLabel", background=BG, foreground=TEXT,     font=("Helvetica", 11))
        s.configure("Title.TLabel",  background=BG, foreground=TEXT,     font=("Helvetica", 20, "bold"))
        s.configure("WPM.TLabel",    background=BG, foreground=SUCCESS,  font=("Courier", 13, "bold"))
        s.configure("Countdown.TLabel", background=BG, foreground=WARNING, font=("Helvetica", 14, "bold"))

        s.configure("TLabelframe",
            background=BG, foreground=TEXT_DIM,
            bordercolor=BORDER, relief="solid", borderwidth=1,
            font=("Helvetica", 10))
        s.configure("TLabelframe.Label", background=BG, foreground=TEXT_DIM)

        s.configure("TSpinbox",
            background=SURFACE, foreground=TEXT,
            fieldbackground=SURFACE, insertcolor=TEXT,
            arrowcolor=TEXT_DIM, bordercolor=BORDER)

        s.configure("TCheckbutton",
            background=BG, foreground=TEXT_DIM,
            indicatorcolor=SURFACE, indicatorrelief="flat")
        s.map("TCheckbutton", indicatorcolor=[("selected", ACCENT)])

        # Buttons
        for name, fg, bg_n, bg_a in [
            ("Start",  "#ffffff", "#16a34a", "#15803d"),
            ("Pause",  "#ffffff", "#b45309", "#92400e"),
            ("Stop",   "#ffffff", "#b91c1c", "#991b1b"),
        ]:
            s.configure(f"{name}.TButton",
                background=bg_n, foreground=fg, borderwidth=0,
                relief="flat", padding=(12, 8), font=("Helvetica", 11, "bold"))
            s.map(f"{name}.TButton",
                background=[("active", bg_a), ("disabled", BORDER)],
                foreground=[("disabled", TEXT_DIM)])

        # Progress bar
        s.configure("Typed.Horizontal.TProgressbar",
            background=ACCENT, troughcolor=SURFACE,
            bordercolor=BORDER, lightcolor=ACCENT, darkcolor=ACCENT)

    # -----------------------------------------------------------------------
    # UI construction
    # -----------------------------------------------------------------------

    def _build_ui(self):
        root = self.root

        # ── Title bar ──────────────────────────────────────────────────────
        top = tk.Frame(root, bg=BG, pady=12)
        top.pack(fill=tk.X, padx=20)

        tk.Label(top, text="⌨  AutoTyper", bg=BG, fg=TEXT,
                 font=("Helvetica", 20, "bold")).pack(side=tk.LEFT)
        tk.Label(top, text="realistic automated typing", bg=BG, fg=TEXT_DIM,
                 font=("Helvetica", 11)).pack(side=tk.LEFT, padx=(10, 0), pady=(6, 0))

        # ── Text area ──────────────────────────────────────────────────────
        txt_frame = ttk.LabelFrame(root, text=" Text to Type ", padding=8)
        txt_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))

        self.text_input = scrolledtext.ScrolledText(
            txt_frame, wrap=tk.WORD, height=9,
            font=("Courier", 12),
            bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            selectbackground=ACCENT, relief="flat",
            bd=0, padx=8, pady=8)
        self.text_input.pack(fill=tk.BOTH, expand=True)
        self.text_input.insert("1.0", "Paste your text here…")
        self.text_input.bind("<FocusIn>", self._clear_placeholder)
        self.text_input.config(fg=TEXT_DIM)  # placeholder colour

        # ── Settings row ───────────────────────────────────────────────────
        cfg_frame = ttk.LabelFrame(root, text=" Settings ", padding=(10, 6))
        cfg_frame.pack(fill=tk.X, padx=20, pady=(0, 10))

        row1 = tk.Frame(cfg_frame, bg=BG)
        row1.pack(fill=tk.X)

        def lbl(parent, text, **kw):
            return tk.Label(parent, text=text, bg=BG, fg=TEXT_DIM,
                            font=("Helvetica", 10), **kw)

        lbl(row1, "Speed (WPM)").pack(side=tk.LEFT)
        self.wpm_var = tk.IntVar(value=65)
        ttk.Spinbox(row1, from_=10, to=200, textvariable=self.wpm_var,
                    width=5).pack(side=tk.LEFT, padx=(4, 20))

        lbl(row1, "Delay before start (s)").pack(side=tk.LEFT)
        self.delay_var = tk.IntVar(value=4)
        ttk.Spinbox(row1, from_=1, to=15, textvariable=self.delay_var,
                    width=4).pack(side=tk.LEFT, padx=(4, 20))

        lbl(row1, "Variation (%)").pack(side=tk.LEFT)
        self.variation_var = tk.IntVar(value=35)
        ttk.Spinbox(row1, from_=0, to=80, textvariable=self.variation_var,
                    width=4).pack(side=tk.LEFT, padx=(4, 0))

        row2 = tk.Frame(cfg_frame, bg=BG)
        row2.pack(fill=tk.X, pady=(6, 0))

        self.typos_var    = tk.BooleanVar(value=True)
        self.fatigue_var  = tk.BooleanVar(value=True)
        self.thinking_var = tk.BooleanVar(value=True)
        self.bursts_var   = tk.BooleanVar(value=True)

        for text, var in [
            ("Typos & corrections", self.typos_var),
            ("Fatigue effect",       self.fatigue_var),
            ("Thinking pauses",      self.thinking_var),
            ("Burst typing",         self.bursts_var),
        ]:
            ttk.Checkbutton(row2, text=text, variable=var).pack(side=tk.LEFT, padx=(0, 16))

        # ── Status bar ─────────────────────────────────────────────────────
        stat_frame = ttk.LabelFrame(root, text=" Status ", padding=(10, 6))
        stat_frame.pack(fill=tk.X, padx=20, pady=(0, 10))

        self.progress_var = tk.DoubleVar(value=0)
        ttk.Progressbar(stat_frame, variable=self.progress_var, maximum=100,
                        style="Typed.Horizontal.TProgressbar",
                        length=400).pack(fill=tk.X, pady=(0, 6))

        stat_row = tk.Frame(stat_frame, bg=BG)
        stat_row.pack(fill=tk.X)

        self.status_label = tk.Label(stat_row, text="Ready", bg=BG, fg=TEXT,
                                     font=("Helvetica", 11))
        self.status_label.pack(side=tk.LEFT)

        self.countdown_label = tk.Label(stat_row, text="", bg=BG, fg=WARNING,
                                        font=("Helvetica", 13, "bold"))
        self.countdown_label.pack(side=tk.LEFT, padx=12)

        self.timer_label = tk.Label(stat_row, text="00:00", bg=BG, fg=ACCENT2,
                                    font=("Courier", 22, "bold"))
        self.timer_label.pack(side=tk.RIGHT)

        self.wpm_label = tk.Label(stat_row, text="— WPM", bg=BG, fg=SUCCESS,
                                  font=("Courier", 13, "bold"))
        self.wpm_label.pack(side=tk.RIGHT, padx=16)

        self.chars_label = tk.Label(stat_row, text="0 / 0", bg=BG, fg=TEXT_DIM,
                                    font=("Helvetica", 10))
        self.chars_label.pack(side=tk.RIGHT, padx=16)

        # ── Buttons ────────────────────────────────────────────────────────
        btn_frame = tk.Frame(root, bg=BG, pady=8)
        btn_frame.pack(fill=tk.X, padx=20)

        self.start_btn = ttk.Button(btn_frame, text="▶  START",
                                    command=self._start, style="Start.TButton", width=14)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.pause_btn = ttk.Button(btn_frame, text="⏸  PAUSE",
                                    command=self._toggle_pause, style="Pause.TButton",
                                    width=14, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.stop_btn = ttk.Button(btn_frame, text="■  STOP",
                                   command=self._stop, style="Stop.TButton",
                                   width=14, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT)

        hint = ("After pressing START, quickly switch to the window where\n"
                "you want text to appear — typing begins after the countdown.")
        tk.Label(root, text=hint, bg=BG, fg=TEXT_DIM,
                 font=("Helvetica", 9), justify=tk.LEFT).pack(
                     anchor=tk.W, padx=20, pady=(0, 10))

    # -----------------------------------------------------------------------
    # Placeholder handling
    # -----------------------------------------------------------------------

    def _clear_placeholder(self, _event=None):
        if self.text_input.get("1.0", tk.END).strip() in ("Paste your text here…", ""):
            self.text_input.delete("1.0", tk.END)
            self.text_input.config(fg=TEXT)

    # -----------------------------------------------------------------------
    # Button actions
    # -----------------------------------------------------------------------

    def _start(self):
        if not PYAUTOGUI_AVAILABLE:
            self.status_label.config(
                text="pyautogui not found — run: pip3 install pyautogui", fg=DANGER)
            return

        text = self.text_input.get("1.0", tk.END).rstrip("\n")
        if not text.strip() or text.strip() == "Paste your text here…":
            self.status_label.config(text="Please paste some text first!", fg=WARNING)
            return

        self.should_stop  = False
        self.is_paused    = False
        self.chars_typed  = 0
        self.total_chars  = len(text)
        self._wpm_samples = []
        self.progress_var.set(0)
        self.chars_label.config(text=f"0 / {self.total_chars}")

        self.start_btn.config(state=tk.DISABLED)
        self.pause_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL)
        self.text_input.config(state=tk.DISABLED)
        self.status_label.config(fg=TEXT)

        self.typing_thread = threading.Thread(
            target=self._worker, args=(text,), daemon=True)
        self.typing_thread.start()

    def _toggle_pause(self):
        if self.is_paused:
            self.is_paused = False
            self.pause_btn.config(text="⏸  PAUSE")
            self.status_label.config(text="Typing…", fg=TEXT)
        else:
            self.is_paused = True
            self.pause_btn.config(text="▶  RESUME")
            self.status_label.config(text="Paused", fg=WARNING)

    def _stop(self):
        self.should_stop = True
        self.is_paused   = False
        self.status_label.config(text="Stopped.", fg=DANGER)
        self.countdown_label.config(text="")

    # -----------------------------------------------------------------------
    # Typing worker (runs in background thread)
    # -----------------------------------------------------------------------

    def _worker(self, text: str):
        delay = self.delay_var.get()

        # Countdown phase
        for i in range(delay, 0, -1):
            if self.should_stop:
                self.root.after(0, self._reset_ui)
                return
            self.root.after(0, lambda i=i: (
                self.countdown_label.config(text=f"Starting in {i}…"),
                self.status_label.config(
                    text="Switch to your target window now!", fg=WARNING)
            ))
            time.sleep(1)

        if self.should_stop:
            self.root.after(0, self._reset_ui)
            return

        self.root.after(0, lambda: (
            self.countdown_label.config(text=""),
            self.status_label.config(text="Typing…", fg=SUCCESS)
        ))

        # Three quick beeps to signal start
        play_beep(3, "Tink")

        self.timer_start = time.time()
        self.is_typing   = True

        wpm         = self.wpm_var.get()
        variation   = self.variation_var.get() / 100.0
        # seconds per character at target WPM (5 chars/word average)
        base_delay  = 60.0 / (wpm * 5.0)

        # Burst-typing state
        burst_remaining  = 0
        burst_multiplier = 1.0

        i = 0
        while i < len(text) and not self.should_stop:
            while self.is_paused and not self.should_stop:
                time.sleep(0.05)
            if self.should_stop:
                break

            char = text[i]

            # ── Burst-typing mode ──────────────────────────────────────────
            if self.bursts_var.get():
                if burst_remaining <= 0 and random.random() < 0.04:
                    burst_remaining  = random.randint(4, 14)
                    burst_multiplier = random.uniform(0.45, 0.70)  # faster burst
                if burst_remaining > 0:
                    burst_remaining -= 1
                else:
                    burst_multiplier = 1.0

            # ── Calculate keystroke delay ─────────────────────────────────
            d = base_delay * burst_multiplier

            # Gaussian variation
            if variation > 0:
                d = max(base_delay * 0.15, d + random.gauss(0, d * variation))

            # Character-specific adjustments
            if char in ".!?":
                d += random.uniform(0.18, 0.55)
            elif char in ",;:":
                d += random.uniform(0.04, 0.18)
            elif char == " ":
                d += random.uniform(0, base_delay * 0.6)

            # Thinking pause after sentence end
            if self.thinking_var.get() and i > 0 and text[i - 1] in ".!?\n":
                if random.random() < 0.28:
                    d += random.uniform(0.25, 1.1)

            # Random micro-hesitation
            if random.random() < 0.04:
                d += random.uniform(0.08, 0.38)

            # Fatigue: gradually up to 25% slower
            if self.fatigue_var.get() and self.total_chars > 0:
                progress_frac = i / self.total_chars
                d *= 1.0 + progress_frac * 0.25

            # ── Typo simulation ───────────────────────────────────────────
            if self.typos_var.get() and char.lower() in KEYBOARD_NEIGHBORS:
                if random.random() < 0.016:          # ~1.6 % per eligible char
                    typo = self._get_typo(char)
                    self._type_char(typo)
                    time.sleep(random.uniform(0.08, 0.28))  # notice delay
                    pyautogui.press("backspace")
                    time.sleep(random.uniform(0.04, 0.14))

            # ── Type the real character ───────────────────────────────────
            self._type_char(char)

            # Track for live WPM
            now = time.time()
            self._wpm_samples.append(now)
            # Keep only the last 15 seconds of samples
            cutoff = now - 15.0
            self._wpm_samples = [t for t in self._wpm_samples if t >= cutoff]

            self.chars_typed = i + 1
            pct = (self.chars_typed / self.total_chars) * 100

            self.root.after(0, self._refresh_status,
                            pct, self.chars_typed, self.total_chars)

            time.sleep(d)
            i += 1

        self.is_typing = False

        if not self.should_stop:
            play_beep(2, "Ping")
            elapsed = time.time() - self.timer_start
            m, s = divmod(int(elapsed), 60)
            final_wpm = (self.chars_typed / 5) / (elapsed / 60) if elapsed > 0 else 0
            self.root.after(0, lambda: (
                self.status_label.config(
                    text=f"Done! {self.chars_typed} chars in {m:02d}:{s:02d}  |  avg {final_wpm:.0f} WPM",
                    fg=SUCCESS),
                self.countdown_label.config(text="")
            ))

        self.root.after(0, self._reset_ui)

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    def _type_char(self, char: str):
        """Type a single character via pyautogui."""
        if char == "\n":
            pyautogui.press("enter")
        elif char == "\t":
            pyautogui.press("tab")
        elif char == "\b":
            pyautogui.press("backspace")
        else:
            try:
                pyautogui.write(char, interval=0)
            except Exception:
                pass  # skip characters pyautogui can't handle

    def _get_typo(self, char: str) -> str:
        neighbors = KEYBOARD_NEIGHBORS.get(char.lower(), "")
        if not neighbors:
            return char
        typo = random.choice(neighbors)
        return typo.upper() if char.isupper() else typo

    def _refresh_status(self, pct: float, chars: int, total: int):
        self.progress_var.set(pct)
        self.chars_label.config(text=f"{chars:,} / {total:,}")

        # Live WPM (characters in last 15 s / 5 chars per word, scaled to per-minute)
        window = 15.0
        n = len(self._wpm_samples)
        if n >= 2:
            span = self._wpm_samples[-1] - self._wpm_samples[0]
            if span > 0:
                self.live_wpm = (n / 5) / (span / 60)
        self.wpm_label.config(text=f"{self.live_wpm:.0f} WPM")

    def _reset_ui(self):
        self.start_btn.config(state=tk.NORMAL)
        self.pause_btn.config(state=tk.DISABLED, text="⏸  PAUSE")
        self.stop_btn.config(state=tk.DISABLED)
        self.text_input.config(state=tk.NORMAL)
        self.is_typing = False
        self.is_paused = False

    # -----------------------------------------------------------------------
    # Timer tick (called every 100 ms from main thread)
    # -----------------------------------------------------------------------

    def _tick_timer(self):
        if self.is_typing and not self.is_paused and self.timer_start:
            elapsed = time.time() - self.timer_start
            m, s = divmod(int(elapsed), 60)
            self.timer_label.config(text=f"{m:02d}:{s:02d}")
        self.root.after(100, self._tick_timer)

    # -----------------------------------------------------------------------
    # Run
    # -----------------------------------------------------------------------

    def run(self):
        self.root.mainloop()


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not PYAUTOGUI_AVAILABLE:
        print("ERROR: pyautogui is not installed.")
        print("Run:  pip3 install pyautogui")
        sys.exit(1)

    app = AutoTyper()
    app.run()
