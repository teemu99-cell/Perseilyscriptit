#!/usr/bin/env python3
"""
Starfield Warp — Terminal Edition
Run in a terminal: python3 starfield.py
Exit with Ctrl+C or 'q'

Controls:
    q       — quit
    SPACE   — pause / resume
    +/-     — warp speed up / slow down
    d       — toggle star density (sparse / normal / dense)

How 3D→2D projection works here:

    Each star has a position (x, y, z) in 3D space.
    - x, y are random positions on a plane facing you
    - z is the depth (distance from your "eyes")

    Each frame, z decreases (star moves toward you).
    To project onto the 2D screen:
        screen_x = (x / z) * focal_length + center_x
        screen_y = (y / z) * focal_length + center_y

    As z shrinks, (x/z) and (y/z) grow — the star moves
    outward from center AND appears to accelerate. This is
    perspective projection, the same math used in every 3D
    game engine, just stripped to its simplest form.

    Star brightness also depends on z: close stars are bright ('█'),
    far stars are dim ('·'). This sells the depth illusion.
"""

import curses
import random
import time
import math


class Star:
    """
    A single star in 3D space.

    Coordinates:
        x, y  — position on the plane perpendicular to your view
                 (ranges from -1.0 to 1.0, normalized)
        z     — depth (1.0 = far away, ~0 = right in your face)

    Each frame, z decreases by `speed`. When z hits near-zero,
    the star "passed" you and resets to the back (z = 1.0).
    """

    def __init__(self):
        self.reset(randomize_z=True)

    def reset(self, randomize_z: bool = False):
        """Place star at a random x,y and push it to the back."""
        self.x = random.uniform(-1.0, 1.0)
        self.y = random.uniform(-1.0, 1.0)
        # randomize_z on init so stars don't all start at the same depth
        self.z = random.uniform(0.05, 1.0) if randomize_z else 1.0
        # Trail: remember previous screen position for streak effect
        self.prev_sx = None
        self.prev_sy = None


class Starfield:
    """
    The starfield simulation engine.

    Manages a pool of stars, advances them each frame,
    and projects them to 2D screen coordinates.

    The projection math is the core concept:
        screen_x = (star.x / star.z) * focal + center_x
        screen_y = (star.y / star.z) * focal + center_y

    focal_length controls the field of view (higher = more zoom).
    """

    def __init__(self, num_stars: int, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.stars = [Star() for _ in range(num_stars)]
        self.speed = 0.02       # how fast stars approach
        self.focal = 40.0       # focal length (field of view)

    def update(self):
        """Advance all stars one frame."""
        for star in self.stars:
            # Save previous screen position for trails
            star.prev_sx, star.prev_sy = self._project(star)

            # Move star toward viewer
            star.z -= self.speed

            # Star passed us — send it back
            if star.z <= 0.005:
                star.reset(randomize_z=False)

    def _project(self, star: Star):
        """
        Project a 3D star onto 2D screen coordinates.

        This is perspective division: divide x and y by z.
        Objects closer (small z) appear further from center.
        Multiply by focal length to control spread.
        """
        if star.z <= 0.005:
            return None, None

        # Perspective projection
        sx = (star.x / star.z) * self.focal + self.screen_w / 2
        # Multiply y by 0.5 because terminal chars are ~2x tall as wide
        sy = (star.y / star.z) * self.focal * 0.5 + self.screen_h / 2

        return sx, sy

    def get_visible_stars(self):
        """
        Return list of (screen_x, screen_y, prev_sx, prev_sy, brightness)
        for all stars currently on screen.

        Brightness is derived from depth:
            close (z near 0) → bright
            far   (z near 1) → dim
        """
        visible = []
        for star in self.stars:
            sx, sy = self._project(star)
            if sx is None:
                continue

            # Bounds check
            if not (0 <= sx < self.screen_w and 0 <= sy < self.screen_h):
                continue

            # Brightness: 0.0 (far) to 1.0 (close)
            brightness = 1.0 - star.z

            visible.append((
                int(sx), int(sy),
                int(star.prev_sx) if star.prev_sx is not None else None,
                int(star.prev_sy) if star.prev_sy is not None else None,
                brightness,
            ))

        return visible

    def resize(self, w: int, h: int):
        self.screen_w = w
        self.screen_h = h


# ── Star appearance based on brightness ─────────────────
# Brightness 0.0→1.0 maps to progressively denser characters
# and brighter colors, simulating distance.

STAR_LEVELS = [
    ("·",  3, False),    # 0.0 - 0.2  very far, dim
    ("·",  3, True),     # 0.2 - 0.35 far
    ("+",  2, False),    # 0.35 - 0.5 medium
    ("*",  2, True),     # 0.5 - 0.65 getting close
    ("✦",  1, True),     # 0.65 - 0.8 close, bright
    ("█",  1, True),     # 0.8 - 1.0  right in your face
]

TRAIL_CHAR = "."

def brightness_to_visual(b: float):
    """Map brightness (0.0-1.0) to (char, color_pair, bold)."""
    idx = min(int(b * len(STAR_LEVELS)), len(STAR_LEVELS) - 1)
    return STAR_LEVELS[idx]


def run(stdscr):
    """Main render loop."""

    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_WHITE, -1)      # bright / close stars
        curses.init_pair(2, curses.COLOR_CYAN, -1)       # medium distance
        curses.init_pair(3, curses.COLOR_BLUE, -1)       # far / dim stars
        curses.init_pair(4, curses.COLOR_YELLOW, -1)     # status bar
        curses.init_pair(5, curses.COLOR_WHITE, -1)      # help text

    max_y, max_x = stdscr.getmaxyx()

    # Star count options
    density_levels = {
        "sparse": 80,
        "normal": 200,
        "dense":  400,
    }
    density_cycle = ["sparse", "normal", "dense"]
    density_idx = 1     # start at "normal"

    field_h = max_y - 2
    field_w = max_x - 1
    field = Starfield(density_levels["normal"], field_w, field_h)

    fps = 20        # smooth motion needs higher fps
    min_fps = 5
    max_fps = 50
    paused = False

    speed_labels = {
        0.005: "IMPULSE",
        0.01:  "QUARTER",
        0.02:  "HALF",
        0.035: "FULL",
        0.06:  "WARP 1",
        0.1:   "WARP 5",
        0.16:  "WARP 9",
        0.25:  "LUDICROUS",
    }
    speed_steps = sorted(speed_labels.keys())

    def current_speed_label():
        # Find closest speed label
        closest = min(speed_steps, key=lambda s: abs(s - field.speed))
        return speed_labels[closest]

    while True:
        # ── Input ───────────────────────────────────────
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break
        elif key == ord(' '):
            paused = not paused
        elif key == ord('+') or key == ord('='):
            # Next speed step
            idx = 0
            for i, s in enumerate(speed_steps):
                if s >= field.speed:
                    idx = i
                    break
            field.speed = speed_steps[min(idx + 1, len(speed_steps) - 1)]
        elif key == ord('-') or key == ord('_'):
            idx = len(speed_steps) - 1
            for i, s in enumerate(speed_steps):
                if s >= field.speed:
                    idx = i
                    break
            field.speed = speed_steps[max(idx - 1, 0)]
        elif key == ord('d') or key == ord('D'):
            density_idx = (density_idx + 1) % len(density_cycle)
            label = density_cycle[density_idx]
            num = density_levels[label]
            field = Starfield(num, field_w, field_h)
            field.speed = speed_steps[min(
                len(speed_steps) - 1,
                max(0, next(i for i, s in enumerate(speed_steps) if s >= field.speed))
            )]

        # Handle resize
        new_y, new_x = stdscr.getmaxyx()
        if new_y != max_y or new_x != max_x:
            max_y, max_x = new_y, new_x
            field_h = max_y - 2
            field_w = max_x - 1
            field.resize(field_w, field_h)
            stdscr.clear()

        # ── Simulate ────────────────────────────────────
        if not paused:
            field.update()

        # ── Draw ────────────────────────────────────────
        # Clear the field area (stars move, so we need a clean slate)
        for r in range(field_h):
            try:
                stdscr.addstr(r, 0, " " * field_w)
            except curses.error:
                pass

        for sx, sy, psx, psy, brightness in field.get_visible_stars():
            char, pair, bold = brightness_to_visual(brightness)

            # Draw trail (line from previous position to current)
            if psx is not None and psy is not None and brightness > 0.3:
                # Simple trail: just draw the previous position dimly
                if 0 <= psx < field_w and 0 <= psy < field_h:
                    try:
                        stdscr.addstr(psy, psx, TRAIL_CHAR,
                                      curses.color_pair(3) | curses.A_DIM)
                    except curses.error:
                        pass

            # Draw star
            if 0 <= sx < field_w and 0 <= sy < field_h:
                try:
                    attr = curses.color_pair(pair)
                    if bold:
                        attr |= curses.A_BOLD
                    stdscr.addstr(sy, sx, char, attr)
                except curses.error:
                    pass

        # ── Status bar ──────────────────────────────────
        state = "PAUSED" if paused else "ENGAGED"
        density_label = density_cycle[density_idx].upper()
        num_stars = density_levels[density_cycle[density_idx]]
        status = (
            f" Speed: {current_speed_label():<10}  "
            f"Stars: {num_stars} ({density_label})  "
            f"[{state}]"
        )
        help_text = " q:quit  SPACE:pause  +/-:speed  d:density"

        try:
            stdscr.addstr(max_y - 2, 0, status[:max_x - 1],
                          curses.color_pair(4) | curses.A_BOLD)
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
