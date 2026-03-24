#!/usr/bin/env python3
"""
Conway's Game of Life — Terminal Edition
Run in a terminal: python3 game_of_life.py
 
Controls:
    q       — quit
    SPACE   — pause / resume
    r       — randomize the grid
    c       — clear the grid
    g       — spawn a glider at a random position
    n       — step one generation (while paused)
    +/-     — speed up / slow down

The 3 Rules (applied simultaneously to every cell):
    1. Underpopulation:  live cell + <2 neighbors  → dies
    2. Overpopulation:   live cell + >3 neighbors  → dies
    3. Reproduction:     dead cell + exactly 3 neighbors → born
    (Implicit: live cell + 2 or 3 neighbors → survives)
"""

import curses
import random
import time
import copy


# ── Glider pattern (the "hello world" of Game of Life) ──
# A glider is a 3x3 pattern that moves diagonally across
# the grid forever. It's the simplest "spaceship."
GLIDER = [
    (0, 1),
    (1, 2),
    (2, 0), (2, 1), (2, 2),
]


class GameOfLife:
    """
    The simulation engine — pure logic, no display code.

    The grid is a 2D list of booleans (True = alive).
    Edges wrap around (toroidal topology), so a glider
    that exits the right side re-enters on the left.
    This avoids boundary problems and keeps the world infinite-feeling.

    The key method is next_generation(), which computes the
    entire next state from the current state using the 3 rules.
    It builds a NEW grid rather than modifying in-place — this is
    critical because all cells must update simultaneously based
    on the CURRENT state, not a partially-updated one.
    """

    def __init__(self, rows: int, cols: int, density: float = 0.3):
        self.rows = rows
        self.cols = cols
        self.generation = 0
        self.grid = [[False] * cols for _ in range(rows)]
        self.prev_grid = None       # for detecting newborn cells
        self.randomize(density)

    def randomize(self, density: float = 0.3):
        """Fill grid randomly. density = probability a cell starts alive."""
        self.generation = 0
        self.prev_grid = None
        for r in range(self.rows):
            for c in range(self.cols):
                self.grid[r][c] = random.random() < density

    def clear(self):
        """Kill all cells."""
        self.generation = 0
        self.prev_grid = None
        self.grid = [[False] * self.cols for _ in range(self.rows)]

    def count_neighbors(self, row: int, col: int) -> int:
        """
        Count live neighbors in the 8 surrounding cells.
        Uses modulo for wrapping (toroidal grid).

        This is the hottest function — called once per cell per frame.
        For a 200x80 grid, that's 16,000 calls per generation.
        Keeping it simple and avoiding allocations matters here.
        """
        count = 0
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue    # don't count self
                nr = (row + dr) % self.rows
                nc = (col + dc) % self.cols
                if self.grid[nr][nc]:
                    count += 1
        return count

    def next_generation(self):
        """
        Compute the next state from current state.

        IMPORTANT: We build a brand new grid. If we modified cells
        in-place, a cell updated early would affect its neighbors'
        calculations later in the same pass — breaking the
        simultaneous-update rule.
        """
        self.prev_grid = [row[:] for row in self.grid]  # shallow copy each row
        new_grid = [[False] * self.cols for _ in range(self.rows)]

        for r in range(self.rows):
            for c in range(self.cols):
                neighbors = self.count_neighbors(r, c)
                alive = self.grid[r][c]

                if alive:
                    # Rule 1 & 2: survives only with 2 or 3 neighbors
                    new_grid[r][c] = neighbors in (2, 3)
                else:
                    # Rule 3: dead cell with exactly 3 neighbors → born
                    new_grid[r][c] = neighbors == 3

        self.grid = new_grid
        self.generation += 1

    def population(self) -> int:
        """Count total live cells."""
        return sum(sum(row) for row in self.grid)

    def spawn_glider(self, origin_r: int, origin_c: int):
        """Place a glider pattern at the given position."""
        for dr, dc in GLIDER:
            r = (origin_r + dr) % self.rows
            c = (origin_c + dc) % self.cols
            self.grid[r][c] = True

    def is_newborn(self, r: int, c: int) -> bool:
        """Check if a cell was just born this generation (for color coding)."""
        if self.prev_grid is None:
            return False
        return self.grid[r][c] and not self.prev_grid[r][c]

    def is_dying(self, r: int, c: int) -> bool:
        """Check if a cell just died (was alive, now dead)."""
        if self.prev_grid is None:
            return False
        return not self.grid[r][c] and self.prev_grid[r][c]


def run(stdscr):
    """Main display and input loop."""

    # ── Curses setup ────────────────────────────────────
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_GREEN, -1)     # mature alive cell
        curses.init_pair(2, curses.COLOR_CYAN, -1)      # newborn cell
        curses.init_pair(3, curses.COLOR_RED, -1)        # just died (ghost)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)     # UI / status bar
        curses.init_pair(5, curses.COLOR_WHITE, -1)      # help text

    max_y, max_x = stdscr.getmaxyx()

    # Reserve 2 rows at bottom for status bar
    grid_rows = max_y - 2
    # Each cell takes 2 characters wide ("█ ") for aspect ratio
    grid_cols = (max_x - 1) // 2

    game = GameOfLife(grid_rows, grid_cols, density=0.3)

    # Speed: frames per second (adjustable with +/-)
    fps = 8
    min_fps = 1
    max_fps = 30
    paused = False

    # Cell characters
    ALIVE_CHAR = "██"       # 2 wide — makes cells roughly square
    DEAD_CHAR  = "  "       # 2 spaces

    # ── Render loop ─────────────────────────────────────
    while True:
        # ── Input handling ──────────────────────────────
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break
        elif key == ord(' '):
            paused = not paused
        elif key == ord('r') or key == ord('R'):
            game.randomize()
        elif key == ord('c') or key == ord('C'):
            game.clear()
        elif key == ord('g') or key == ord('G'):
            # Spawn glider at random position
            game.spawn_glider(
                random.randint(0, grid_rows - 1),
                random.randint(0, grid_cols - 1)
            )
        elif key == ord('n') or key == ord('N'):
            # Step one generation (useful while paused)
            game.next_generation()
        elif key == ord('+') or key == ord('='):
            fps = min(fps + 1, max_fps)
        elif key == ord('-') or key == ord('_'):
            fps = max(fps - 1, min_fps)

        # Handle terminal resize
        new_y, new_x = stdscr.getmaxyx()
        if new_y != max_y or new_x != max_x:
            max_y, max_x = new_y, new_x
            grid_rows = max_y - 2
            grid_cols = (max_x - 1) // 2
            game = GameOfLife(grid_rows, grid_cols)
            stdscr.clear()

        # ── Advance simulation ──────────────────────────
        if not paused:
            game.next_generation()

        # ── Draw grid ───────────────────────────────────
        for r in range(min(grid_rows, game.rows)):
            for c in range(min(grid_cols, game.cols)):
                screen_col = c * 2
                if screen_col + 1 >= max_x:
                    continue

                try:
                    if game.grid[r][c]:
                        # Alive — green, or cyan if just born
                        if game.is_newborn(r, c):
                            stdscr.addstr(r, screen_col, ALIVE_CHAR,
                                          curses.color_pair(2) | curses.A_BOLD)
                        else:
                            stdscr.addstr(r, screen_col, ALIVE_CHAR,
                                          curses.color_pair(1))
                    elif game.is_dying(r, c):
                        # Just died — brief red ghost
                        stdscr.addstr(r, screen_col, "░░",
                                      curses.color_pair(3) | curses.A_DIM)
                    else:
                        stdscr.addstr(r, screen_col, DEAD_CHAR)
                except curses.error:
                    pass

        # ── Status bar ──────────────────────────────────
        status_row = max_y - 2
        pop = game.population()
        state = "PAUSED" if paused else "RUNNING"

        status = (
            f" Gen: {game.generation:<6}  "
            f"Pop: {pop:<6}  "
            f"FPS: {fps:<3}  "
            f"[{state}]  "
            f"Grid: {game.rows}x{game.cols}"
        )
        help_text = " q:quit  SPACE:pause  r:random  c:clear  g:glider  n:step  +/-:speed"

        try:
            stdscr.addstr(status_row, 0, status[:max_x - 1],
                          curses.color_pair(4) | curses.A_BOLD)
            stdscr.addstr(status_row + 1, 0, help_text[:max_x - 1],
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
