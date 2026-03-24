#!/usr/bin/env python3
"""
Matrix Rain v2 — Tech Words Edition
Run in a terminal: python3 matrix_rain_words.py
Exit with Ctrl+C or 'q'

Drops are 50/50: some spell out tech/CS words vertically,
others are random Unicode symbols. Same glow/fade effect.
"""

import curses
import random
import time

# ── Word pool — tech / CS terms ─────────────────────────
# Kept mostly short-to-medium so they fit on screen.
# Words fall VERTICALLY, so a 10-letter word needs 10 rows.
WORDS = [
    # Fundamentals
    "algorithm", "function", "variable", "boolean", "integer",
    "string", "array", "object", "class", "method",
    "loop", "stack", "queue", "tree", "graph",
    "node", "edge", "hash", "heap", "cache",
    # Systems
    "kernel", "thread", "mutex", "socket", "daemon",
    "process", "memory", "buffer", "pipe", "signal",
    "syscall", "inode", "fork", "exec", "shell",
    # Networking
    "packet", "subnet", "proxy", "router", "dns",
    "tcp", "udp", "http", "ssl", "api",
    "port", "ping", "trace", "route", "nat",
    # AI / ML
    "neural", "tensor", "model", "epoch", "batch",
    "token", "weight", "bias", "layer", "loss",
    "gradient", "backprop", "dropout", "softmax", "embed",
    "agent", "policy", "reward", "latent", "encoder",
    "decoder", "prompt", "finetune", "rlhf", "vector",
    # Security
    "cipher", "nonce", "salt", "hmac", "oauth",
    "token", "key", "cert", "hash", "entropy",
    # DevOps / Infra
    "docker", "pod", "cluster", "deploy", "nginx",
    "redis", "kafka", "git", "merge", "branch",
    "ci", "cd", "yaml", "cron", "log",
    # Data
    "schema", "index", "query", "shard", "blob",
    "cursor", "table", "join", "view", "lock",
    # Misc fun
    "sudo", "root", "null", "void", "enum",
    "async", "await", "yield", "lambda", "regex",
    "pixel", "byte", "bit", "flag", "core",
    "rust", "go", "python", "linux", "unix",
]

# ── Symbol pool ─────────────────────────────────────────
SYMBOLS = list(
    "╳╋╬░▒▓█▄▀■□▪▫▲△▼▽◆◇○●◎★☆✦✧∞∑∏∂∇≈≠≡±÷×∫"
    "ΩΣΔΘΛΞΠΨαβγδεζηθλμπφψω"
    "☰☱☲☳☴☵☶☷⚡⚙⟁⟐⟡⟢⬡⬢⏣⏥"
    "┃┊┋╎╏║│┆"
)


class Raindrop:
    """
    A single falling column — either a word or symbol stream.

    On each reset(), a coin flip decides the mode:
      - 'word':   carries a tech term, one letter per row
      - 'symbol': original random-symbol behavior

    Attributes:
        col       – terminal column
        max_row   – bottom of the screen
        mode      – 'word' or 'symbol'
        word      – the chosen word (if mode='word')
        length    – tail length = len(word) or random
        row       – current head position (bottom of the visible trail)
    """

    def __init__(self, col: int, max_row: int):
        self.col = col
        self.max_row = max_row
        self.symbol_cache = {}
        self.reset()

    def reset(self):
        """Pick a new mode, word/symbols, speed, and delay."""
        self.row = 0
        self.speed = random.choice([1, 1, 1, 2])
        self.delay = random.randint(0, 20)
        self.symbol_cache = {}

        # ── 50/50 split: word vs symbol ──
        if random.random() < 0.5:
            self.mode = "word"
            self.word = random.choice(WORDS).upper()
            self.length = len(self.word)
        else:
            self.mode = "symbol"
            self.word = None
            self.length = random.randint(4, 18)

    def advance(self):
        if self.delay > 0:
            self.delay -= 1
            return
        self.row += self.speed
        if self.row - self.length > self.max_row:
            self.reset()

    def get_char(self, row: int) -> str:
        """
        Return the character for a given screen row.

        Word mode:  map head position back to word index.
                    Head (self.row) = last letter, head-1 = second-to-last, etc.
                    So the word "reads" top-to-bottom as you'd expect.

        Symbol mode: random character, cached so it doesn't flicker.
        """
        if self.mode == "word":
            # Distance from head: 0 = head (last letter), length-1 = first letter
            dist_from_head = self.row - row
            # Index into word: first letter at top, last at head
            char_index = len(self.word) - 1 - dist_from_head
            if 0 <= char_index < len(self.word):
                return self.word[char_index]
            return random.choice(SYMBOLS)  # outside word bounds (shouldn't happen)
        else:
            if row not in self.symbol_cache:
                self.symbol_cache[row] = random.choice(SYMBOLS)
            return self.symbol_cache[row]


def matrix_rain(stdscr):
    """Main render loop."""

    # ── Curses setup ────────────────────────────────────
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        # Pair 1: white  (head character — the bright tip)
        # Pair 2: green  (body — the glowing middle)
        # Pair 3: green  (tail — will use A_DIM for fading)
        # Pair 4: cyan   (word head — distinguishes words from symbols)
        curses.init_pair(1, curses.COLOR_WHITE, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_CYAN, -1)

    max_y, max_x = stdscr.getmaxyx()

    # One drop per column, spaced every 2 columns
    drops = [Raindrop(col, max_y - 1) for col in range(0, max_x - 1, 2)]

    fps = 5
    frame_delay = 1.0 / fps

    # ── Render loop ─────────────────────────────────────
    while True:
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break

        # Handle terminal resize
        new_y, new_x = stdscr.getmaxyx()
        if new_y != max_y or new_x != max_x:
            max_y, max_x = new_y, new_x
            stdscr.clear()
            drops = [Raindrop(col, max_y - 1) for col in range(0, max_x - 1, 2)]

        for drop in drops:
            if drop.delay > 0:
                drop.advance()
                continue

            head = drop.row

            # Draw each visible character in the tail
            for i in range(drop.length, -1, -1):
                row = head - i
                if row < 0 or row >= max_y:
                    continue

                char = drop.get_char(row)

                try:
                    if i == 0:
                        # Head — bright tip
                        if drop.mode == "word":
                            # Cyan head for words so they pop
                            stdscr.addstr(row, drop.col, char,
                                          curses.color_pair(4) | curses.A_BOLD)
                        else:
                            stdscr.addstr(row, drop.col, char,
                                          curses.color_pair(1) | curses.A_BOLD)
                    elif i <= drop.length // 3:
                        # Near head — bright green
                        stdscr.addstr(row, drop.col, char,
                                      curses.color_pair(2) | curses.A_BOLD)
                    elif i <= 2 * drop.length // 3:
                        # Middle — normal green
                        stdscr.addstr(row, drop.col, char,
                                      curses.color_pair(2))
                    else:
                        # Tail — dim
                        stdscr.addstr(row, drop.col, char,
                                      curses.color_pair(3) | curses.A_DIM)
                except curses.error:
                    pass

            # Erase above the tail
            erase_row = head - drop.length - 1
            if 0 <= erase_row < max_y:
                try:
                    stdscr.addstr(erase_row, drop.col, " ")
                except curses.error:
                    pass

            drop.advance()

        stdscr.refresh()
        time.sleep(frame_delay)


def main():
    try:
        curses.wrapper(matrix_rain)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()