# Terminal Toys Collection

A set of fun Python terminal scripts — visual effects, tools, and algorithm visualizers. All use `curses` for rendering and are CPU-safe with `time.sleep()`.

Tested on Ubuntu/Debian with Python 3.10+.

---

## Setup

```bash
# Clone or copy all .py files into a folder
cd ~/Scriptit

# Only dependency beyond stdlib
pip install psutil --break-system-packages

# Or use a virtual environment (cleaner)
python3 -m venv venv
source venv/bin/activate
pip install psutil
```

**All scripts except `sysdash.py` are pure stdlib — no pip installs needed.**

---

## The Scripts

### 1. Matrix Rain — `matrix_rain.py`
Classic falling green characters. Random Unicode symbols streaming down in columns with glow/fade effect.

```bash
python3 matrix_rain.py      # q to quit
```

### 2. Matrix Rain Words — `matrix_rain_words.py`
Same effect but 50/50 mix of vertical tech/CS words and symbols. Words fall letter-by-letter with cyan-highlighted heads.

```bash
python3 matrix_rain_words.py # q to quit
```

### 3. Game of Life — `game_of_life.py`
Conway's cellular automaton. Three rules produce emergent complexity — gliders, oscillators, and spaceships from simple local interactions.

```bash
python3 game_of_life.py
# SPACE=pause  r=randomize  c=clear  g=spawn glider  n=step  +/-=speed  q=quit
```

### 4. DOOM Fire — `doom_fire.py`
The fire algorithm from the 1993 DOOM PSX port. Heat propagates upward with random decay — produces realistic flames from one simple rule.

```bash
python3 doom_fire.py
# SPACE=toggle fire  w=wind direction  +/-=speed  q=quit
```

### 5. Starfield Warp — `starfield.py`
3D-to-2D projected stars flying toward the camera. Perspective division (`x/z`) creates the acceleration illusion. Speed goes from IMPULSE to LUDICROUS.

```bash
python3 starfield.py
# SPACE=pause  +/-=warp speed  d=star density  q=quit
```

### 6. SysDash — `sysdash.py`
Personal system monitor dashboard. CPU per-core, RAM, disk, network, temperatures (CPU + GPU), processes, calendar, and clock — all in one terminal screen.

```bash
python3 sysdash.py
# TAB=sort processes  +/-=refresh speed  r=refresh  q=quit
```

**Requires:** `psutil`

**For temperature sensors:** If the temps panel shows "no sensors found", run:
```bash
sudo apt install lm-sensors
sudo sensors-detect
```
NVIDIA GPU temps require the `nvidia-smi` driver tool (bundled with NVIDIA drivers).

### 7. Maze Generator & Solver — `maze_solver.py`
Generates random perfect mazes, then solves them with animated BFS, DFS, or A*. Watch the algorithms explore in real-time and compare their efficiency.

```bash
python3 maze_solver.py
# SPACE=new maze  1=BFS  2=DFS  3=A*  s=step mode  f=instant  r=reset  +/-=speed  q=quit
```

---

## Dependencies

| Script             | Dependencies         | Install                                  |
|--------------------|----------------------|------------------------------------------|
| matrix_rain.py     | stdlib only          | —                                        |
| matrix_rain_words.py | stdlib only        | —                                        |
| game_of_life.py    | stdlib only          | —                                        |
| doom_fire.py       | stdlib only          | —                                        |
| starfield.py       | stdlib only          | —                                        |
| sysdash.py         | psutil               | `pip install psutil`                     |
| maze_solver.py     | stdlib only          | —                                        |

All scripts use the `curses` module which is included in Python on Linux/macOS. On Windows, install `windows-curses` (`pip install windows-curses`).

---

## Tips

- **Terminal size matters** — fullscreen your terminal for the best experience, especially SysDash and Maze Solver.
- **All scripts exit cleanly** with `q` or `Ctrl+C`. The `curses.wrapper()` pattern restores your terminal even on crashes.
- **CPU usage is minimal** — every script uses `time.sleep()` between frames. Safe to leave running.
