#!/usr/bin/env python3
"""
Maze Generator & Solver — Terminal Edition
Run in a terminal: python3 maze_solver.py
Exit with Ctrl+C or 'q'

Controls:
    q           — quit
    SPACE       — generate a new maze
    1           — solve with BFS  (Breadth-First Search)
    2           — solve with DFS  (Depth-First Search)
    3           — solve with A*   (A-Star)
    s           — step-by-step mode (press s repeatedly to advance)
    r           — reset (clear solution, keep maze)
    +/-         — speed up / slow down animation
    f           — instant solve (skip animation)

Concepts:
    MAZE GENERATION — Recursive Backtracking (a DFS on the grid):
        1. Start at (0,0), mark it as visited
        2. Pick a random unvisited neighbor
        3. Remove the wall between current cell and that neighbor
        4. Recurse from the neighbor
        5. Backtrack when stuck (all neighbors visited)
        This creates a "perfect maze" — exactly one path between
        any two cells, no loops. It's biased toward long corridors.

    BFS (Breadth-First Search):
        Explores in concentric "waves" outward from the start.
        Uses a QUEUE (FIFO). Guarantees the SHORTEST path.
        You'll see it flood-fill the maze evenly in all directions.

    DFS (Depth-First Search):
        Dives deep down one path until hitting a dead end, then
        backtracks. Uses a STACK (LIFO). Does NOT guarantee shortest
        path — it finds A path, often a winding one.
        You'll see it snake through one corridor at a time.

    A* (A-Star):
        Like BFS but with a heuristic — it prioritizes cells that
        are closer to the goal (Manhattan distance). Uses a PRIORITY
        QUEUE. Guarantees shortest path AND explores far fewer cells
        than BFS. You'll see it "aim" toward the exit.
        f(n) = g(n) + h(n)
            g(n) = actual cost from start to n
            h(n) = estimated cost from n to goal (Manhattan distance)
"""

import curses
import random
import time
import heapq
from collections import deque
from enum import Enum, auto


# ── Cell states for visualization ───────────────────────

class CellState(Enum):
    EMPTY = auto()       # unvisited passage
    WALL = auto()        # wall
    VISITED = auto()     # explored by solver (shown during animation)
    PATH = auto()        # final solution path
    START = auto()       # start cell
    END = auto()         # end cell
    FRONTIER = auto()    # cells in the queue/stack (about to be explored)
    CURRENT = auto()     # cell being explored RIGHT NOW


# ── Maze Generation ─────────────────────────────────────

class Maze:
    """
    Generates and stores a maze on a grid.

    The grid has two layers:
        - CELLS at odd coordinates (1,1), (1,3), (3,1), etc.
        - WALLS between cells at even coordinates

    This means a maze of N×M cells needs a (2N+1)×(2M+1) grid.
    Example for 3×3 cells:
        ███████
        █ █ █ █    ← cells at (1,1) (1,3) (1,5)
        ███████
        █ █ █ █    ← cells at (3,1) (3,3) (3,5)
        ███████
        █ █ █ █
        ███████

    Generation carves passages by removing walls between cells.
    """

    def __init__(self, cell_rows: int, cell_cols: int):
        self.cell_rows = cell_rows
        self.cell_cols = cell_cols
        # Grid dimensions (cells + walls)
        self.rows = 2 * cell_rows + 1
        self.cols = 2 * cell_cols + 1

        # Initialize: everything is a wall
        self.grid = [[CellState.WALL] * self.cols for _ in range(self.rows)]

        # Generate the maze
        self._generate()

        # Set start and end
        self.start = (1, 1)
        self.end = (self.rows - 2, self.cols - 2)
        self.grid[self.start[0]][self.start[1]] = CellState.START
        self.grid[self.end[0]][self.end[1]] = CellState.END

    def _generate(self):
        """
        Recursive Backtracking maze generation.

        Implemented iteratively with an explicit stack to avoid
        Python's recursion limit on large mazes. Conceptually
        identical to the recursive version:

        1. Push start cell onto stack
        2. While stack not empty:
            a. Peek at top of stack (current cell)
            b. Find unvisited neighbors
            c. If neighbors exist:
                - Pick one randomly
                - Remove wall between current and chosen
                - Push chosen onto stack
            d. If no neighbors: pop (backtrack)

        The randomness in step (c) is what makes each maze unique.
        """
        visited = set()

        # Work in cell coordinates (not grid coordinates)
        stack = [(0, 0)]
        visited.add((0, 0))

        # Mark starting cell as empty
        self.grid[1][1] = CellState.EMPTY

        while stack:
            cr, cc = stack[-1]

            # Find unvisited neighbors
            neighbors = []
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < self.cell_rows and 0 <= nc < self.cell_cols:
                    if (nr, nc) not in visited:
                        neighbors.append((nr, nc))

            if neighbors:
                # Pick a random neighbor
                nr, nc = random.choice(neighbors)
                visited.add((nr, nc))

                # Remove wall between current and neighbor
                # Grid coords: cell (r,c) is at grid (2r+1, 2c+1)
                # Wall between is at the midpoint
                wall_r = 2 * cr + 1 + (nr - cr)
                wall_c = 2 * cc + 1 + (nc - cc)
                self.grid[wall_r][wall_c] = CellState.EMPTY

                # Mark neighbor cell as empty
                self.grid[2 * nr + 1][2 * nc + 1] = CellState.EMPTY

                stack.append((nr, nc))
            else:
                # Dead end — backtrack
                stack.pop()

    def reset_solution(self):
        """Clear any solution/visited markers, keep walls and passages."""
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] in (CellState.VISITED, CellState.PATH,
                                        CellState.FRONTIER, CellState.CURRENT):
                    self.grid[r][c] = CellState.EMPTY
        self.grid[self.start[0]][self.start[1]] = CellState.START
        self.grid[self.end[0]][self.end[1]] = CellState.END

    def passable(self, r, c):
        """Check if a grid cell is walkable (not a wall)."""
        if 0 <= r < self.rows and 0 <= c < self.cols:
            return self.grid[r][c] != CellState.WALL
        return False

    def neighbors(self, r, c):
        """Get walkable neighbors of a grid cell (up/down/left/right)."""
        result = []
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if self.passable(nr, nc):
                result.append((nr, nc))
        return result


# ── Solving Algorithms ──────────────────────────────────
# Each solver is a GENERATOR — it yields after each step so the
# main loop can draw the current state before continuing.
# This is the key trick for animation: instead of running the
# algorithm to completion, we pause it at each step with `yield`.

def solve_bfs(maze):
    """
    Breadth-First Search — guarantees shortest path.

    Uses a QUEUE (FIFO): first cell enqueued is first explored.
    This means it explores in "waves" — all cells at distance 1,
    then all at distance 2, etc. The first time it reaches the
    end, that's guaranteed to be the shortest path.

    Yields after each cell is explored so we can animate it.
    """
    start = maze.start
    end = maze.end

    queue = deque([start])
    came_from = {start: None}
    explored_count = 0

    while queue:
        current = queue.popleft()
        cr, cc = current

        # Mark as currently being explored
        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.CURRENT

        explored_count += 1
        yield explored_count  # pause for animation

        # Mark as visited (already explored)
        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.VISITED

        # Found the exit!
        if current == end:
            # Reconstruct path
            path = []
            node = end
            while node is not None:
                path.append(node)
                node = came_from[node]
            path.reverse()

            for pr, pc in path:
                if maze.grid[pr][pc] not in (CellState.START, CellState.END):
                    maze.grid[pr][pc] = CellState.PATH
                yield explored_count

            return

        # Explore neighbors
        for nr, nc in maze.neighbors(cr, cc):
            if (nr, nc) not in came_from:
                came_from[(nr, nc)] = current
                queue.append((nr, nc))
                # Mark as frontier (in queue, not yet explored)
                if maze.grid[nr][nc] not in (CellState.START, CellState.END):
                    maze.grid[nr][nc] = CellState.FRONTIER


def solve_dfs(maze):
    """
    Depth-First Search — finds A path, not necessarily shortest.

    Uses a STACK (LIFO): last cell pushed is first explored.
    This means it dives deep down one corridor before backtracking.
    The resulting path is often long and winding.

    Watch how differently it explores compared to BFS — it's like
    a snake following one wall, while BFS is a flood.
    """
    start = maze.start
    end = maze.end

    stack = [start]
    came_from = {start: None}
    explored_count = 0

    while stack:
        current = stack.pop()
        cr, cc = current

        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.CURRENT

        explored_count += 1
        yield explored_count

        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.VISITED

        if current == end:
            path = []
            node = end
            while node is not None:
                path.append(node)
                node = came_from[node]
            path.reverse()

            for pr, pc in path:
                if maze.grid[pr][pc] not in (CellState.START, CellState.END):
                    maze.grid[pr][pc] = CellState.PATH
                yield explored_count

            return

        # Shuffle neighbors for variety (otherwise DFS always tries
        # the same direction first, making it predictable)
        nbrs = maze.neighbors(cr, cc)
        random.shuffle(nbrs)

        for nr, nc in nbrs:
            if (nr, nc) not in came_from:
                came_from[(nr, nc)] = current
                stack.append((nr, nc))
                if maze.grid[nr][nc] not in (CellState.START, CellState.END):
                    maze.grid[nr][nc] = CellState.FRONTIER


def solve_astar(maze):
    """
    A* Search — shortest path with intelligent exploration.

    Like BFS, but uses a PRIORITY QUEUE ordered by:
        f(n) = g(n) + h(n)

    Where:
        g(n) = actual steps from start to n
        h(n) = heuristic estimate from n to goal

    We use Manhattan distance for h(n):
        h = |row - goal_row| + |col - goal_col|

    This is "admissible" (never overestimates), which guarantees
    A* finds the shortest path. But it explores WAY fewer cells
    than BFS because it prioritizes cells closer to the goal.

    Watch how it "aims" toward the exit instead of flooding evenly.
    """
    start = maze.start
    end = maze.end

    def heuristic(pos):
        """Manhattan distance — admissible heuristic for grid movement."""
        return abs(pos[0] - end[0]) + abs(pos[1] - end[1])

    # Priority queue: (f_score, tiebreaker, position)
    # Tiebreaker prevents comparing tuples when f_scores are equal
    counter = 0
    open_set = [(heuristic(start), counter, start)]
    came_from = {start: None}
    g_score = {start: 0}
    explored_count = 0

    while open_set:
        f, _, current = heapq.heappop(open_set)
        cr, cc = current

        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.CURRENT

        explored_count += 1
        yield explored_count

        if maze.grid[cr][cc] not in (CellState.START, CellState.END):
            maze.grid[cr][cc] = CellState.VISITED

        if current == end:
            path = []
            node = end
            while node is not None:
                path.append(node)
                node = came_from[node]
            path.reverse()

            for pr, pc in path:
                if maze.grid[pr][pc] not in (CellState.START, CellState.END):
                    maze.grid[pr][pc] = CellState.PATH
                yield explored_count

            return

        current_g = g_score[current]

        for nr, nc in maze.neighbors(cr, cc):
            tentative_g = current_g + 1
            if tentative_g < g_score.get((nr, nc), float('inf')):
                came_from[(nr, nc)] = current
                g_score[(nr, nc)] = tentative_g
                f_score = tentative_g + heuristic((nr, nc))
                counter += 1
                heapq.heappush(open_set, (f_score, counter, (nr, nc)))
                if maze.grid[nr][nc] not in (CellState.START, CellState.END):
                    maze.grid[nr][nc] = CellState.FRONTIER


# ── Rendering ───────────────────────────────────────────

# Characters and colors for each cell state
# Using 2-wide characters so cells look roughly square
CELL_DISPLAY = {
    CellState.WALL:     ("██", 1),     # white/grey wall
    CellState.EMPTY:    ("  ", 0),     # empty
    CellState.VISITED:  ("▒▒", 2),     # explored — dim blue
    CellState.PATH:     ("██", 3),     # solution — bright yellow
    CellState.START:    ("ST", 4),     # start — green
    CellState.END:      ("EN", 5),     # end — red
    CellState.FRONTIER: ("░░", 6),     # in queue — cyan
    CellState.CURRENT:  ("▓▓", 7),     # being explored — magenta
}


def draw_maze(stdscr, maze, offset_y, offset_x, max_y, max_x):
    """Render the maze grid to the screen."""
    for r in range(maze.rows):
        for c in range(maze.cols):
            sy = offset_y + r
            sx = offset_x + c * 2    # 2 chars wide per cell

            if sy >= max_y - 2 or sx + 1 >= max_x:
                continue

            char, pair = CELL_DISPLAY[maze.grid[r][c]]

            try:
                attr = curses.color_pair(pair)
                if maze.grid[r][c] in (CellState.PATH, CellState.START,
                                        CellState.END, CellState.CURRENT):
                    attr |= curses.A_BOLD
                stdscr.addstr(sy, sx, char, attr)
            except curses.error:
                pass


# ── Main Loop ───────────────────────────────────────────

def run(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(0)

    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_WHITE, curses.COLOR_WHITE)     # walls
        curses.init_pair(2, curses.COLOR_BLUE, -1)                      # visited
        curses.init_pair(3, curses.COLOR_YELLOW, -1)                    # path
        curses.init_pair(4, curses.COLOR_GREEN, -1)                     # start
        curses.init_pair(5, curses.COLOR_RED, -1)                       # end
        curses.init_pair(6, curses.COLOR_CYAN, -1)                      # frontier
        curses.init_pair(7, curses.COLOR_MAGENTA, -1)                   # current
        curses.init_pair(8, curses.COLOR_WHITE, -1)                     # status text

    max_y, max_x = stdscr.getmaxyx()

    # Calculate maze size based on terminal
    # Each cell takes 2 grid rows and 2 screen columns (×2 for char width)
    # Reserve 3 rows for status bar
    usable_rows = max_y - 3
    usable_cols = max_x

    cell_rows = max(3, (usable_rows - 1) // 2)
    cell_cols = max(3, (usable_cols // 2 - 1) // 2)

    # Cap size for performance (large mazes get slow)
    cell_rows = min(cell_rows, 30)
    cell_cols = min(cell_cols, 45)

    maze = Maze(cell_rows, cell_cols)

    # Centering offsets
    maze_screen_h = maze.rows
    maze_screen_w = maze.cols * 2
    offset_y = max(0, (usable_rows - maze_screen_h) // 2)
    offset_x = max(0, (usable_cols - maze_screen_w) // 2)

    # Animation state
    solver = None               # current solver generator
    solver_name = ""
    explored = 0
    solving = False
    done = False
    step_mode = False

    # Speed: cells to explore per frame
    speed = 3
    min_speed = 1
    max_speed = 50

    algo_names = {1: "BFS", 2: "DFS", 3: "A*"}

    def new_maze():
        nonlocal maze, solver, solving, done, explored, offset_y, offset_x
        maze = Maze(cell_rows, cell_cols)
        solver = None
        solving = False
        done = False
        explored = 0

        maze_screen_h = maze.rows
        maze_screen_w = maze.cols * 2
        offset_y = max(0, (usable_rows - maze_screen_h) // 2)
        offset_x = max(0, (usable_cols - maze_screen_w) // 2)

    def start_solver(algo_num):
        nonlocal solver, solver_name, solving, done, explored
        maze.reset_solution()
        explored = 0
        done = False

        if algo_num == 1:
            solver = solve_bfs(maze)
            solver_name = "BFS"
        elif algo_num == 2:
            solver = solve_dfs(maze)
            solver_name = "DFS"
        elif algo_num == 3:
            solver = solve_astar(maze)
            solver_name = "A*"

        solving = True

    while True:
        # ── Input ───────────────────────────────────────
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q'):
            break
        elif key == ord(' '):
            new_maze()
            stdscr.clear()
        elif key in (ord('1'), ord('2'), ord('3')):
            start_solver(key - ord('0'))
        elif key == ord('r') or key == ord('R'):
            maze.reset_solution()
            solver = None
            solving = False
            done = False
            explored = 0
        elif key == ord('s') or key == ord('S'):
            if not step_mode:
                step_mode = True
            elif solver and solving:
                # Advance one step
                try:
                    explored = next(solver)
                except StopIteration:
                    solving = False
                    done = True
        elif key == ord('+') or key == ord('='):
            speed = min(speed + 1, max_speed)
        elif key == ord('-') or key == ord('_'):
            speed = max(speed - 1, min_speed)
        elif key == ord('f') or key == ord('F'):
            # Instant solve — exhaust the generator
            if solver and solving:
                try:
                    while True:
                        explored = next(solver)
                except StopIteration:
                    pass
                solving = False
                done = True

        # Disable step mode if a non-s key was pressed
        if key not in (ord('s'), ord('S'), -1):
            step_mode = False

        # ── Advance solver ──────────────────────────────
        if solving and solver and not step_mode:
            for _ in range(speed):
                try:
                    explored = next(solver)
                except StopIteration:
                    solving = False
                    done = True
                    break

        # ── Handle resize ───────────────────────────────
        new_y, new_x = stdscr.getmaxyx()
        if new_y != max_y or new_x != max_x:
            max_y, max_x = new_y, new_x
            stdscr.clear()

        # ── Draw ────────────────────────────────────────
        stdscr.erase()
        draw_maze(stdscr, maze, offset_y, offset_x, max_y, max_x)

        # ── Status bar ──────────────────────────────────
        status_y = max_y - 2

        if solving:
            state = f"SOLVING with {solver_name}"
            if step_mode:
                state += " [STEP MODE]"
        elif done:
            state = f"SOLVED with {solver_name}"
        else:
            state = "READY — press 1/2/3 to solve"

        status = f" {state}  │  Explored: {explored}  │  Speed: {speed}  │  Maze: {cell_rows}×{cell_cols}"

        try:
            stdscr.addstr(status_y, 0, status[:max_x - 1],
                          curses.color_pair(8) | curses.A_BOLD)
        except curses.error:
            pass

        help_text = " SPACE:new maze  1:BFS  2:DFS  3:A*  s:step  r:reset  f:instant  +/-:speed  q:quit"
        try:
            stdscr.addstr(status_y + 1, 0, help_text[:max_x - 1],
                          curses.color_pair(8) | curses.A_DIM)
        except curses.error:
            pass

        # ── Legend ───────────────────────────────────────
        legend_y = status_y - 1
        if legend_y > offset_y + maze.rows:
            legend = "  ██=wall  ST=start  EN=end  ░░=queued  ▓▓=current  ▒▒=visited  ██=path"
            try:
                stdscr.addstr(legend_y, 0, legend[:max_x - 1],
                              curses.color_pair(8) | curses.A_DIM)
            except curses.error:
                pass

        stdscr.refresh()
        time.sleep(0.05)    # 20 FPS base — speed controls cells/frame, not FPS


def main():
    try:
        curses.wrapper(run)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
