#!/usr/bin/env python3
"""
DOOM Fire — Terminal Edition
Run in a terminal: python3 doom_fire.py
Exit with Ctrl+C or 'q'

Controls:
    q       — quit
    SPACE   — toggle fire source on/off (extinguish / reignite)
    +/-     — speed up / slow down
    w       — change wind direction (left / none / right)

Algorithm (from the 1993 DOOM PSX port):
    1. The bottom row is the "fire source" — always max heat.
    2. Every other pixel looks at the pixel BELOW it, copies its
       heat value, and subtracts a small random decay (0-3).
    3. It also shifts slightly left or right (wind effect).
    4. Heat values map to a color gradient: white → yellow → red → black.

That's it. This propagates heat upward with natural-looking turbulence.
The genius is that randomness in decay + lateral drift = realistic flames
from a trivially simple rule. No physics simulation needed.
"""

import curses
import random
import time


# ── Heat-to-visual mapping ──────────────────────────────
# Heat ranges from 0 (cold/black) to MAX_HEAT (white hot).
# We map heat values to (character, color_pair_index, bold).
# Characters go from empty → sparse → dense as heat increases.
MAX_HEAT = 36

HEAT_CHARS = " .·:;+*%#@█"

def heat_to_visual(heat: int):
    """
    Map a heat value (0..MAX_HEAT) to (char, color_pair, bold).

    The gradient zones:
        0-3     → black (empty space)
        4-9     → dim red (dying embers)
        10-18   → bright red (core fire)
        19-27   → yellow (hot flames)
        28-33   → bright yellow/white (very hot)
        34-36   → white (fire source)
    """
    if heat <= 0:
        return " ", 0, False

    # Character density scales with heat
    char_idx = min(int(heat / MAX_HEAT * (len(HEAT_CHARS) - 1)), len(HEAT_CHARS) - 1)
    char = HEAT_CHARS[char_idx]

    if heat <= 3:
        return char, 1, False       # dim red
    elif heat <= 9:
        return char, 1, False       # red
    elif heat <= 18:
        return char, 1, True        # bright red
    elif heat <= 27:
        return char, 2, True        # yellow
    elif heat <= 33:
        return char, 3, True        # bright yellow
    else:
        return char, 4, True        # white hot


class DoomFire:
    """
    The fire simulation engine.

    The fire buffer is a 2D array of heat values.
    Each frame, heat propagates UPWARD: each cell copies the heat
    from the cell below it, minus a random decay. A small lateral
    shift creates the flickering/wind effect.

    The bottom row is the "source" — pinned at max heat.
    Turn it off and the fire dies out naturally (very satisfying).
    """

    def __init__(self, rows: int, cols: int):
        self.rows = rows
        self.cols = cols
        self.fire = [[0] * cols for _ in range(rows)]
        self.source_on = True
        self.wind = 0       # -1 = left, 0 = none, 1 = right
        self._ignite_source()

    def _ignite_source(self):
        """Set the bottom row to max heat."""
        for c in range(self.cols):
            self.fire[self.rows - 1][c] = MAX_HEAT

    def _extinguish_source(self):
        """Set the bottom row to zero — fire will die out upward."""
        for c in range(self.cols):
            self.fire[self.rows - 1][c] = 0

    def toggle_source(self):
        """Toggle fire on/off."""
        self.source_on = not self.source_on
        if self.source_on:
            self._ignite_source()
        else:
            self._extinguish_source()

    def step(self):
        """
        Propagate fire one frame.

        For every cell EXCEPT the bottom row:
            1. Look at the cell below (the heat source for this cell)
            2. Subtract random decay (0 to 3)
            3. Apply wind offset (shift source column left/right)
            4. Write the result

        This is the entire algorithm. The randomness in decay creates
        the turbulent, organic flame shape. Larger decay = flames
        die faster = shorter fire. Wind shifts the source column,
        making flames lean sideways.
        """
        for r in range(self.rows - 1):       # skip bottom row (source)
            for c in range(self.cols):
                # Source pixel is directly below, offset by wind
                src_col = c + self.wind + random.randint(-1, 1)
                src_col = max(0, min(src_col, self.cols - 1))

                # Pull heat from below, with random decay
                decay = random.randint(0, 3)
                heat = self.fire[r + 1][src_col] - decay
                self.fire[r][c] = max(0, heat)

    def resize(self, rows: int, cols: int):
        """Handle terminal resize."""
        self.rows = rows
        self.cols = cols
        self.fire = [[0] * cols for _ in range(rows)]
        if self.source_on:
            self._ignite_source()


def run(stdscr):
    """Main render loop."""

    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_RED, -1)        # red / embers
        curses.init_pair(2, curses.COLOR_YELLOW, -1)     # yellow flames
        curses.init_pair(3, curses.COLOR_YELLOW, -1)     # bright yellow
        curses.init_pair(4, curses.COLOR_WHITE, -1)      # white hot
        curses.init_pair(5, curses.COLOR_CYAN, -1)       # status bar

    max_y, max_x = stdscr.getmaxyx()

    # Reserve 2 rows for status bar
    grid_rows = max_y - 2
    grid_cols = max_x - 1

    fire = DoomFire(grid_rows, grid_cols)

    fps = 15        # fire looks best a bit faster
    min_fps = 5
    max_fps = 40
    wind_labels = {-1: "← LEFT", 0: "NONE", 1: "RIGHT →"}

    while True:
        # ── Input ───────────────────────────────────────
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break
        elif key == ord(' '):
            fire.toggle_source()
        elif key == ord('+') or key == ord('='):
            fps = min(fps + 2, max_fps)
        elif key == ord('-') or key == ord('_'):
            fps = max(fps - 2, min_fps)
        elif key == ord('w') or key == ord('W'):
            # Cycle wind: none → right → left → none
            fire.wind = {0: 1, 1: -1, -1: 0}[fire.wind]

        # Handle resize
        new_y, new_x = stdscr.getmaxyx()
        if new_y != max_y or new_x != max_x:
            max_y, max_x = new_y, new_x
            grid_rows = max_y - 2
            grid_cols = max_x - 1
            fire.resize(grid_rows, grid_cols)
            stdscr.clear()

        # ── Simulate ────────────────────────────────────
        fire.step()

        # ── Draw ────────────────────────────────────────
        for r in range(grid_rows):
            for c in range(grid_cols):
                char, pair, bold = heat_to_visual(fire.fire[r][c])

                if char == " ":
                    try:
                        stdscr.addstr(r, c, " ")
                    except curses.error:
                        pass
                    continue

                try:
                    attr = curses.color_pair(pair)
                    if bold:
                        attr |= curses.A_BOLD
                    stdscr.addstr(r, c, char, attr)
                except curses.error:
                    pass

        # ── Status bar ──────────────────────────────────
        src = "ON" if fire.source_on else "OFF"
        status = (
            f" FPS: {fps:<3}  "
            f"Source: {src:<4}  "
            f"Wind: {wind_labels[fire.wind]:<8}"
        )
        help_text = " q:quit  SPACE:toggle fire  w:wind  +/-:speed"

        try:
            stdscr.addstr(max_y - 2, 0, status[:max_x - 1],
                          curses.color_pair(5) | curses.A_BOLD)
            stdscr.addstr(max_y - 1, 0, help_text[:max_x - 1],
                          curses.color_pair(5) | curses.A_DIM)
        except curses.error:
            pass

        stdscr.refresh()
        time.sleep(1.0 / fps)


def main():
    try:
        curses.wrapper(run)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
