#!/usr/bin/env python3
"""
SysDash — Personal Terminal Dashboard
Run in a terminal: python3 sysdash.py
Exit with Ctrl+C or 'q'

Controls:
    q           — quit
    TAB         — cycle process sort (CPU% / MEM% / PID)
    r           — refresh immediately
    +/-         — speed up / slow down refresh rate
    1/2/3       — switch layout (overview / processes / disks)

Dependencies:
    pip install psutil
    (everything else is stdlib)

Architecture:
    The dashboard is built around "panels" — each one is a function
    that draws into a rectangular region of the terminal. The main
    loop calls each panel every refresh cycle. This is the same
    pattern used by tools like htop, btop, and tmux status bars.

    We use psutil for cross-platform system metrics. Under the hood,
    on Linux, psutil reads from /proc (virtual filesystem the kernel
    uses to expose process/system info). You could do this manually
    with open('/proc/meminfo') etc., but psutil handles parsing and
    cross-platform differences.
"""

import curses
import time
import calendar
import platform
import os
import subprocess
from datetime import datetime

try:
    import psutil
except ImportError:
    print("This dashboard requires psutil: pip install psutil")
    raise SystemExit(1)


# ── Drawing Helpers ─────────────────────────────────────
# These abstract away the repetitive curses.addstr + error handling.

def safe_addstr(win, y, x, text, attr=0):
    """Write text to a curses window, silently ignoring edge overflow."""
    try:
        win.addstr(y, x, text, attr)
    except curses.error:
        pass


def draw_box(win, y, x, h, w, title="", color_pair=0):
    """
    Draw a Unicode box with optional title.
    Uses box-drawing characters for a clean look.
    """
    if h < 2 or w < 4:
        return

    attr = curses.color_pair(color_pair)

    # Corners and edges
    safe_addstr(win, y, x, "┌" + "─" * (w - 2) + "┐", attr)
    for row in range(y + 1, y + h - 1):
        safe_addstr(win, row, x, "│", attr)
        safe_addstr(win, row, x + w - 1, "│", attr)
    safe_addstr(win, y + h - 1, x, "└" + "─" * (w - 2) + "┘", attr)

    # Title
    if title:
        label = f" {title} "
        safe_addstr(win, y, x + 2, label, attr | curses.A_BOLD)


def draw_bar(win, y, x, width, fraction, label="", color_pair=1):
    """
    Draw a horizontal progress bar.

    Uses block characters for sub-character precision:
    █ = full block, ▓▒░ for partial fills.

    The bar shows: [████████░░░░░░] 67%
    """
    if width < 10:
        return

    bar_width = width - 8  # room for percentage label
    filled = int(fraction * bar_width)
    remainder = fraction * bar_width - filled

    # Sub-block precision
    partial = " ░▒▓█"
    partial_char = partial[min(int(remainder * len(partial)), len(partial) - 1)]

    bar = "█" * filled
    if filled < bar_width:
        bar += partial_char
        bar += "░" * (bar_width - filled - 1)

    pct = f"{fraction * 100:5.1f}%"

    attr = curses.color_pair(color_pair)

    # Color the bar based on usage level
    if fraction > 0.9:
        attr = curses.color_pair(3) | curses.A_BOLD   # red = danger
    elif fraction > 0.7:
        attr = curses.color_pair(4) | curses.A_BOLD   # yellow = warning

    if label:
        safe_addstr(win, y, x, f"{label}", curses.color_pair(5))

    safe_addstr(win, y, x + len(label), bar, attr)
    safe_addstr(win, y, x + len(label) + len(bar) + 1, pct,
                curses.color_pair(5))


def format_bytes(n: int) -> str:
    """Human-readable byte sizes: 1234567 → '1.2 GB'."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def format_uptime(seconds: float) -> str:
    """Seconds → '3d 14h 22m'."""
    days = int(seconds // 86400)
    hours = int((seconds % 86400) // 3600)
    mins = int((seconds % 3600) // 60)
    if days > 0:
        return f"{days}d {hours}h {mins}m"
    elif hours > 0:
        return f"{hours}h {mins}m"
    else:
        return f"{mins}m"


# ── Panel Drawing Functions ─────────────────────────────
# Each panel is self-contained: it takes the screen, a position,
# and dimensions, and draws its content. This modular approach
# makes it easy to rearrange the layout.

def panel_system_info(win, y, x, h, w):
    """System identity panel — hostname, OS, kernel, uptime."""
    draw_box(win, y, x, h, w, "SYSTEM", 6)

    row = y + 1
    info = [
        ("Host",   platform.node()),
        ("OS",     f"{platform.system()} {platform.release()}"),
        ("Arch",   platform.machine()),
        ("Python", platform.python_version()),
        ("Uptime", format_uptime(time.time() - psutil.boot_time())),
    ]

    for label, value in info:
        if row >= y + h - 1:
            break
        safe_addstr(win, row, x + 2, f"{label + ':':<8}", curses.color_pair(5) | curses.A_BOLD)
        safe_addstr(win, row, x + 10, value[:w - 12], curses.color_pair(7))
        row += 1


def panel_clock(win, y, x, h, w):
    """Big clock + date panel."""
    draw_box(win, y, x, h, w, "CLOCK", 6)

    now = datetime.now()
    time_str = now.strftime("%H:%M:%S")
    date_str = now.strftime("%A, %B %d, %Y")
    week_str = f"Week {now.isocalendar()[1]}"

    # Center the time
    tx = x + max(1, (w - len(time_str)) // 2)
    safe_addstr(win, y + 1, tx, time_str, curses.color_pair(2) | curses.A_BOLD)

    dx = x + max(1, (w - len(date_str)) // 2)
    safe_addstr(win, y + 2, dx, date_str, curses.color_pair(7))

    wx = x + max(1, (w - len(week_str)) // 2)
    safe_addstr(win, y + 3, wx, week_str, curses.color_pair(5))


def panel_cpu(win, y, x, h, w):
    """CPU usage — per-core bars + overall."""
    draw_box(win, y, x, h, w, "CPU", 6)

    row = y + 1
    bar_w = w - 6

    # Overall CPU
    overall = psutil.cpu_percent(interval=0) / 100.0
    draw_bar(win, row, x + 2, bar_w, overall, "ALL ", 1)
    row += 1

    # Per-core (compact — skip if not enough room)
    per_cpu = psutil.cpu_percent(percpu=True)
    for i, pct in enumerate(per_cpu):
        if row >= y + h - 1:
            break
        label = f"C{i:<2} "
        draw_bar(win, row, x + 2, bar_w, pct / 100.0, label, 1)
        row += 1


def panel_memory(win, y, x, h, w):
    """Memory + swap usage bars."""
    draw_box(win, y, x, h, w, "MEMORY", 6)

    row = y + 1
    bar_w = w - 6

    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()

    # RAM bar
    draw_bar(win, row, x + 2, bar_w, mem.percent / 100.0, "RAM  ", 1)
    row += 1
    ram_detail = f"     {format_bytes(mem.used)} / {format_bytes(mem.total)}"
    safe_addstr(win, row, x + 2, ram_detail[:w - 4], curses.color_pair(7))
    row += 1

    # Swap bar
    if swap.total > 0:
        draw_bar(win, row, x + 2, bar_w, swap.percent / 100.0, "SWAP ", 1)
        row += 1
        swap_detail = f"     {format_bytes(swap.used)} / {format_bytes(swap.total)}"
        safe_addstr(win, row, x + 2, swap_detail[:w - 4], curses.color_pair(7))


def panel_disk(win, y, x, h, w):
    """Disk partition usage bars."""
    draw_box(win, y, x, h, w, "DISK", 6)

    row = y + 1
    bar_w = w - 6

    partitions = psutil.disk_partitions(all=False)
    for part in partitions:
        if row >= y + h - 2:
            break
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            continue

        # Shorten mount point for display
        mount = part.mountpoint
        if len(mount) > 8:
            mount = "…" + mount[-7:]
        label = f"{mount:<9}"

        draw_bar(win, row, x + 2, bar_w, usage.percent / 100.0, label, 1)
        row += 1

        detail = f"         {format_bytes(usage.used)} / {format_bytes(usage.total)}"
        safe_addstr(win, row, x + 2, detail[:w - 4], curses.color_pair(7))
        row += 1


def panel_network(win, y, x, h, w):
    """Network IO counters."""
    draw_box(win, y, x, h, w, "NETWORK", 6)

    row = y + 1
    net = psutil.net_io_counters()

    info = [
        ("Sent",     format_bytes(net.bytes_sent)),
        ("Received", format_bytes(net.bytes_recv)),
        ("Packets↑", f"{net.packets_sent:,}"),
        ("Packets↓", f"{net.packets_recv:,}"),
    ]

    for label, value in info:
        if row >= y + h - 1:
            break
        safe_addstr(win, row, x + 2, f"{label + ':':<11}",
                    curses.color_pair(5) | curses.A_BOLD)
        safe_addstr(win, row, x + 13, value[:w - 15], curses.color_pair(7))
        row += 1


def get_gpu_temps():
    """
    Try to get GPU temperature.

    NVIDIA: shells out to nvidia-smi, which is the standard CLI tool
    bundled with the NVIDIA driver. It can report temp, utilization,
    memory, fan speed, etc.

    AMD: often reported via psutil.sensors_temperatures() under 'amdgpu'.

    Returns a list of (label, temp_celsius) tuples.
    """
    temps = []

    # ── NVIDIA GPU via nvidia-smi ───────────────────────
    try:
        result = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split('\n'):
                parts = [p.strip() for p in line.split(',')]
                if len(parts) >= 2:
                    name = parts[0]
                    try:
                        temp = float(parts[1])
                    except (ValueError, TypeError):
                        temp = None
                    # GPU utilization %
                    util = parts[2] if len(parts) > 2 else None
                    # VRAM
                    vram_used = parts[3] if len(parts) > 3 else None
                    vram_total = parts[4] if len(parts) > 4 else None

                    temps.append({
                        "name": name,
                        "temp": temp,
                        "util": util,
                        "vram_used": vram_used,
                        "vram_total": vram_total,
                        "source": "nvidia",
                    })
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass    # nvidia-smi not available — that's fine

    # ── AMD GPU via psutil/hwmon ────────────────────────
    if not temps and hasattr(psutil, 'sensors_temperatures'):
        try:
            sensor_temps = psutil.sensors_temperatures()
            for chip_name in ('amdgpu', 'radeon'):
                if chip_name in sensor_temps:
                    for entry in sensor_temps[chip_name]:
                        temps.append({
                            "name": entry.label or chip_name.upper(),
                            "temp": entry.current,
                            "util": None,
                            "vram_used": None,
                            "vram_total": None,
                            "source": "amd",
                        })
        except Exception:
            pass

    return temps


def get_cpu_temps():
    """
    Get CPU temperature readings from psutil.

    psutil.sensors_temperatures() reads from Linux's hwmon subsystem
    (/sys/class/hwmon/). Different CPUs report under different chip
    names:
        - Intel: 'coretemp' (per-core temps)
        - AMD:   'k10temp' or 'zenpower'
        - ARM:   'cpu_thermal'
        - ACPI:  'acpitz' (fallback thermal zone)

    Returns list of (label, temp_celsius) tuples.
    """
    temps = []

    if not hasattr(psutil, 'sensors_temperatures'):
        return temps

    try:
        sensor_temps = psutil.sensors_temperatures()
    except Exception:
        return temps

    if not sensor_temps:
        return temps

    # Priority order — try specific chips first, fall back to generic
    chip_priority = ['coretemp', 'k10temp', 'zenpower', 'cpu_thermal',
                     'acpitz', 'thinkpad', 'asus']

    # Find the best chip
    chosen_chip = None
    for chip in chip_priority:
        if chip in sensor_temps:
            chosen_chip = chip
            break

    # If none of our known chips, just use the first one available
    if chosen_chip is None and sensor_temps:
        chosen_chip = next(iter(sensor_temps))

    if chosen_chip:
        for entry in sensor_temps[chosen_chip]:
            label = entry.label or chosen_chip
            temps.append((label, entry.current, entry.high, entry.critical))

    return temps


def temp_color(temp, high=None, critical=None):
    """
    Pick a color based on temperature thresholds.
    Uses the sensor-reported high/critical values if available,
    otherwise falls back to reasonable defaults.
    """
    crit = critical or 100
    warn = high or 80

    if temp >= crit:
        return curses.color_pair(3) | curses.A_BOLD | curses.A_BLINK  # red blink
    elif temp >= warn:
        return curses.color_pair(3) | curses.A_BOLD   # red
    elif temp >= warn * 0.85:
        return curses.color_pair(4) | curses.A_BOLD   # yellow
    else:
        return curses.color_pair(1)                    # green (cool)


def panel_temps(win, y, x, h, w):
    """
    Temperature panel — CPU cores + GPU.

    Displays current temps with color-coded warnings:
        Green  = cool (normal)
        Yellow = warm (approaching threshold)
        Red    = hot  (at/above high threshold)
        Blink  = critical (thermal throttling territory)
    """
    draw_box(win, y, x, h, w, "TEMPS", 6)

    row = y + 1
    inner_w = w - 4

    # ── CPU temps ───────────────────────────────────────
    cpu_temps = get_cpu_temps()

    if cpu_temps:
        safe_addstr(win, row, x + 2, "CPU", curses.color_pair(5) | curses.A_BOLD)
        row += 1

        for label, current, high, critical in cpu_temps:
            if row >= y + h - 1:
                break

            # Shorten label
            short_label = label[:12]
            temp_str = f"{current:.0f}°C"

            # Threshold info
            thresh = ""
            if high:
                thresh = f" (max {high:.0f}°)"

            attr = temp_color(current, high, critical)

            safe_addstr(win, row, x + 3, f"{short_label:<13}", curses.color_pair(7))
            safe_addstr(win, row, x + 16, temp_str, attr)
            safe_addstr(win, row, x + 23, thresh[:inner_w - 22], curses.color_pair(7) | curses.A_DIM)
            row += 1
    else:
        safe_addstr(win, row, x + 2, "CPU: no sensors found",
                    curses.color_pair(7) | curses.A_DIM)
        row += 1

    # ── GPU temps ───────────────────────────────────────
    gpu_temps = get_gpu_temps()

    if gpu_temps:
        row += 1  # spacer
        safe_addstr(win, row, x + 2, "GPU", curses.color_pair(5) | curses.A_BOLD)
        row += 1

        for gpu in gpu_temps:
            if row >= y + h - 1:
                break

            # GPU name (shortened)
            name = gpu["name"]
            if len(name) > 20:
                # Shorten common prefixes
                name = name.replace("NVIDIA ", "").replace("GeForce ", "")
            safe_addstr(win, row, x + 3, name[:inner_w - 2], curses.color_pair(7))
            row += 1

            if row >= y + h - 1:
                break

            # Temperature
            if gpu["temp"] is not None:
                temp_str = f"Temp: {gpu['temp']:.0f}°C"
                attr = temp_color(gpu["temp"])
                safe_addstr(win, row, x + 3, temp_str, attr)

                # Utilization (if available)
                if gpu["util"] is not None:
                    util_str = f"  Load: {gpu['util']}%"
                    safe_addstr(win, row, x + 3 + len(temp_str), util_str,
                                curses.color_pair(7))
                row += 1

            # VRAM (if available)
            if gpu.get("vram_used") and gpu.get("vram_total"):
                if row < y + h - 1:
                    vram_str = f"VRAM: {gpu['vram_used']} / {gpu['vram_total']} MB"
                    safe_addstr(win, row, x + 3, vram_str, curses.color_pair(7))
                    row += 1
    elif not cpu_temps:
        safe_addstr(win, row, x + 2, "GPU: no sensors found",
                    curses.color_pair(7) | curses.A_DIM)
        row += 1
        row += 1
        safe_addstr(win, row, x + 2, "Tip: install lm-sensors",
                    curses.color_pair(7) | curses.A_DIM)
        row += 1
        safe_addstr(win, row, x + 2, "  sudo apt install lm-sensors",
                    curses.color_pair(2) | curses.A_DIM)
        row += 1
        safe_addstr(win, row, x + 2, "  sudo sensors-detect",
                    curses.color_pair(2) | curses.A_DIM)


def panel_processes(win, y, x, h, w, sort_key="cpu"):
    """Top processes table — sortable by CPU%, MEM%, or PID."""
    draw_box(win, y, x, h, w, f"PROCESSES (by {sort_key.upper()})", 6)

    row = y + 1
    max_rows = h - 3

    # Header
    header = f" {'PID':<8}{'NAME':<20}{'CPU%':>7}{'MEM%':>7}{'STATUS':>9} "
    safe_addstr(win, row, x + 1, header[:w - 2],
                curses.color_pair(6) | curses.A_BOLD | curses.A_REVERSE)
    row += 1

    # Get process list
    procs = []
    for p in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'status']):
        try:
            info = p.info
            procs.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    # Sort
    sort_map = {
        "cpu": lambda p: p.get('cpu_percent', 0) or 0,
        "mem": lambda p: p.get('memory_percent', 0) or 0,
        "pid": lambda p: p.get('pid', 0) or 0,
    }
    procs.sort(key=sort_map.get(sort_key, sort_map["cpu"]), reverse=True)

    # Draw rows
    for proc in procs[:max_rows]:
        if row >= y + h - 1:
            break

        pid = str(proc.get('pid', '?'))[:7]
        name = (proc.get('name', '?') or '?')[:19]
        cpu = proc.get('cpu_percent', 0) or 0
        mem = proc.get('memory_percent', 0) or 0
        status = (proc.get('status', '?') or '?')[:8]

        line = f" {pid:<8}{name:<20}{cpu:>6.1f}%{mem:>6.1f}%{status:>9} "

        # Highlight high-usage processes
        attr = curses.color_pair(7)
        if cpu > 50:
            attr = curses.color_pair(3) | curses.A_BOLD
        elif cpu > 20:
            attr = curses.color_pair(4)

        safe_addstr(win, row, x + 1, line[:w - 2], attr)
        row += 1


def panel_calendar(win, y, x, h, w):
    """Current month calendar with today highlighted."""
    draw_box(win, y, x, h, w, "CALENDAR", 6)

    now = datetime.now()
    cal_lines = calendar.month(now.year, now.month).split('\n')

    row = y + 1
    for line in cal_lines:
        if row >= y + h - 1:
            break
        if not line.strip():
            continue

        # Highlight today's date
        today_str = f"{now.day:>2}"
        if today_str in line:
            # Find position of today and highlight it
            idx = line.find(today_str)
            # Verify it's actually the day (not part of year etc.)
            before = line[:idx]
            after_end = idx + len(today_str)
            after = line[after_end:after_end + 1] if after_end < len(line) else " "

            if (idx == 0 or line[idx - 1] == ' ') and (after == ' ' or after == '' or after == '\n'):
                safe_addstr(win, row, x + 2, before, curses.color_pair(7))
                safe_addstr(win, row, x + 2 + len(before), today_str,
                            curses.color_pair(2) | curses.A_BOLD | curses.A_REVERSE)
                safe_addstr(win, row, x + 2 + after_end, line[after_end:],
                            curses.color_pair(7))
            else:
                safe_addstr(win, row, x + 2, line[:w - 4], curses.color_pair(7))
        else:
            safe_addstr(win, row, x + 2, line[:w - 4], curses.color_pair(7))
        row += 1


# ── Main Loop ───────────────────────────────────────────

def run(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_GREEN, -1)      # bars (normal)
        curses.init_pair(2, curses.COLOR_CYAN, -1)       # accent / clock
        curses.init_pair(3, curses.COLOR_RED, -1)        # danger / high usage
        curses.init_pair(4, curses.COLOR_YELLOW, -1)     # warning / medium
        curses.init_pair(5, curses.COLOR_BLUE, -1)       # labels
        curses.init_pair(6, curses.COLOR_CYAN, -1)       # box borders
        curses.init_pair(7, curses.COLOR_WHITE, -1)      # normal text

    refresh_interval = 1.0    # seconds between full refreshes
    min_interval = 0.3
    max_interval = 5.0
    sort_key = "cpu"
    sort_keys = ["cpu", "mem", "pid"]
    sort_idx = 0

    # Kick-start CPU percent tracking (first call always returns 0)
    psutil.cpu_percent(percpu=True)

    while True:
        # ── Input ───────────────────────────────────────
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break
        elif key == ord('\t'):
            sort_idx = (sort_idx + 1) % len(sort_keys)
            sort_key = sort_keys[sort_idx]
        elif key == ord('r') or key == ord('R'):
            pass    # just let it refresh below
        elif key == ord('+') or key == ord('='):
            refresh_interval = max(refresh_interval - 0.2, min_interval)
        elif key == ord('-') or key == ord('_'):
            refresh_interval = min(refresh_interval + 0.2, max_interval)

        max_y, max_x = stdscr.getmaxyx()
        stdscr.erase()

        # ── Layout calculation ──────────────────────────
        # Adaptive layout based on terminal size.
        # Minimum: 80x24 (standard terminal).
        # The layout uses a left column (system info, CPU, memory,
        # network) and a right column (processes, calendar, disk).

        left_w = min(40, max_x // 2)
        right_w = max_x - left_w
        right_x = left_w

        # ── Left column ────────────────────────────────
        row = 0

        # System info
        si_h = 7
        if row + si_h <= max_y:
            panel_system_info(stdscr, row, 0, si_h, left_w)
            row += si_h

        # Clock
        clk_h = 6
        if row + clk_h <= max_y:
            panel_clock(stdscr, row, 0, clk_h, left_w)
            row += clk_h

        # CPU
        num_cpus = psutil.cpu_count() or 1
        cpu_h = min(num_cpus + 3, 12)
        if row + cpu_h <= max_y:
            panel_cpu(stdscr, row, 0, cpu_h, left_w)
            row += cpu_h

        # Temperatures (dynamic height based on available sensors)
        # Height: 2 (box) + cpu entries + spacer + gpu entries
        # We estimate conservatively; the panel handles overflow
        temp_h = 10
        if row + temp_h <= max_y:
            panel_temps(stdscr, row, 0, temp_h, left_w)
            row += temp_h

        # Memory
        mem_h = 6
        if row + mem_h <= max_y:
            panel_memory(stdscr, row, 0, mem_h, left_w)
            row += mem_h

        # Network (fill remaining left space)
        net_h = max(6, max_y - row)
        if row + 6 <= max_y:
            panel_network(stdscr, row, 0, net_h, left_w)

        # ── Right column ───────────────────────────────
        row = 0

        # Calendar
        cal_h = 10
        if row + cal_h <= max_y:
            panel_calendar(stdscr, row, right_x, cal_h, right_w)
            row += cal_h

        # Disk
        num_parts = len(psutil.disk_partitions(all=False))
        disk_h = min(3 + num_parts * 2, 10)
        if row + disk_h <= max_y:
            panel_disk(stdscr, row, right_x, disk_h, right_w)
            row += disk_h

        # Processes (fill remaining right space)
        proc_h = max(8, max_y - row)
        if row + 8 <= max_y:
            panel_processes(stdscr, row, right_x, proc_h, right_w, sort_key)

        # ── Status bar ──────────────────────────────────
        status = (
            f" Refresh: {refresh_interval:.1f}s  "
            f"Sort: {sort_key.upper()}  "
            f"│  q:quit  TAB:sort  r:refresh  +/-:speed"
        )
        safe_addstr(stdscr, max_y - 1, 0, status[:max_x - 1],
                    curses.color_pair(6) | curses.A_DIM)

        stdscr.refresh()
        time.sleep(refresh_interval)


def main():
    try:
        curses.wrapper(run)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()