import sys
import random
import pygame
import importlib; importlib.reload(main)

# Simple Tetris implemented with pygame
# Controls:
#   Left/Right arrows: move piece
#   Up arrow / X: rotate clockwise
#   Z: rotate counter-clockwise
#   Down arrow: soft drop
#   Space: hard drop
#   C / Shift: hold piece (once per drop)
#   P or Esc: pause
#
# Requirements: pip install pygame

# Game configuration
CELL = 30
COLS, ROWS = 10, 20
SIDE_PANEL = 7  # columns for preview/hold UI
FPS = 60

WIDTH = (COLS + SIDE_PANEL) * CELL
HEIGHT = ROWS * CELL

# Colors
BLACK = (16, 16, 16)
GRAY = (40, 40, 40)
LIGHT_GRAY = (80, 80, 80)
WHITE = (230, 230, 230)

COLORS = {
    'I': (0, 240, 240),
    'J': (0, 0, 240),
    'L': (240, 160, 0),
    'O': (240, 240, 0),
    'S': (0, 240, 0),
    'T': (160, 0, 240),
    'Z': (240, 0, 0),
}

# Tetromino shapes defined as rotation states (list of 4x4 matrices)
SHAPES = {
    'I': [
        [[0,0,0,0],
         [1,1,1,1],
         [0,0,0,0],
         [0,0,0,0]],
        [[0,0,1,0],
         [0,0,1,0],
         [0,0,1,0],
         [0,0,1,0]],
    ],
    'J': [
        [[1,0,0],
         [1,1,1],
         [0,0,0]],
        [[0,1,1],
         [0,1,0],
         [0,1,0]],
        [[0,0,0],
         [1,1,1],
         [0,0,1]],
        [[0,1,0],
         [0,1,0],
         [1,1,0]],
    ],
    'L': [
        [[0,0,1],
         [1,1,1],
         [0,0,0]],
        [[0,1,0],
         [0,1,0],
         [0,1,1]],
        [[0,0,0],
         [1,1,1],
         [1,0,0]],
        [[1,1,0],
         [0,1,0],
         [0,1,0]],
    ],
    'O': [
        [[1,1],
         [1,1]],
    ],
    'S': [
        [[0,1,1],
         [1,1,0],
         [0,0,0]],
        [[0,1,0],
         [0,1,1],
         [0,0,1]],
    ],
    'T': [
        [[0,1,0],
         [1,1,1],
         [0,0,0]],
        [[0,1,0],
         [0,1,1],
         [0,1,0]],
        [[0,0,0],
         [1,1,1],
         [0,1,0]],
        [[0,1,0],
         [1,1,0],
         [0,1,0]],
    ],
    'Z': [
        [[1,1,0],
         [0,1,1],
         [0,0,0]],
        [[0,0,1],
         [0,1,1],
         [0,1,0]],
    ],
}

# Helper data structures
class Piece:
    def __init__(self, kind: str):
        self.kind = kind
        self.rot = 0
        self.shape_states = SHAPES[kind]
        # spawn at top center
        self.x = COLS // 2 - 2
        self.y = -2  # start slightly above visible grid
        self.lock_delay_frames = 0
        self.hold_locked = False

    @property
    def color(self):
        return COLORS[self.kind]

    def cells(self, rot=None, x=None, y=None):
        r = self.shape_states[(rot if rot is not None else self.rot) % len(self.shape_states)]
        ox = self.x if x is None else x
        oy = self.y if y is None else y
        for j, row in enumerate(r):
            for i, v in enumerate(row):
                if v:
                    yield ox + i, oy + j

    def width_height(self, rot=None):
        r = self.shape_states[(rot if rot is not None else self.rot) % len(self.shape_states)]
        return len(r[0]), len(r)


class Bag7:
    def __init__(self):
        self.pool = []

    def next(self):
        if not self.pool:
            self.pool = list(SHAPES.keys())
            random.shuffle(self.pool)
        return self.pool.pop()


class Board:
    def __init__(self):
        self.grid = [[None for _ in range(COLS)] for _ in range(ROWS)]
        self.score = 0
        self.level = 1
        self.lines_cleared = 0
        self.combo = -1

    def inside(self, x, y):
        return 0 <= x < COLS and y < ROWS

    def empty(self, x, y):
        return y < 0 or (self.inside(x, y) and self.grid[y][x] is None)

    def valid(self, piece: Piece, rot=None, x=None, y=None):
        for cx, cy in piece.cells(rot=rot, x=x, y=y):
            if not self.empty(cx, cy):
                return False
        # also ensure within left/right bounds
        w, h = piece.width_height(rot)
        minx = min(cx for cx, cy in piece.cells(rot=rot, x=x or piece.x, y=y or piece.y))
        maxx = max(cx for cx, cy in piece.cells(rot=rot, x=x or piece.x, y=y or piece.y))
        if minx < 0 or maxx >= COLS:
            return False
        return True

    def lock(self, piece: Piece):
        for x, y in piece.cells():
            if y < 0:
                # topped out
                raise GameOver
            if self.inside(x, y):
                self.grid[y][x] = piece.color
        self.clear_lines()

    def clear_lines(self):
        full_rows = [i for i, row in enumerate(self.grid) if all(row)]
        n = len(full_rows)
        if n:
            self.combo = self.combo + 1 if self.combo >= 0 else 0
            for i in full_rows:
                del self.grid[i]
                self.grid.insert(0, [None for _ in range(COLS)])
            # simple scoring
            pts = {1: 100, 2: 300, 3: 500, 4: 800}.get(n, 0)
            self.score += pts * self.level + self.combo * 50
            self.lines_cleared += n
            self.level = 1 + self.lines_cleared // 10
        else:
            self.combo = -1

    def draw(self, surf, offset=(0,0)):
        ox, oy = offset
        # grid background
        for y in range(ROWS):
            for x in range(COLS):
                rect = pygame.Rect(ox + x*CELL, oy + y*CELL, CELL, CELL)
                pygame.draw.rect(surf, GRAY, rect, 1)
                if self.grid[y][x]:
                    pygame.draw.rect(surf, self.grid[y][x], rect.inflate(-2, -2))


class GameOver(Exception):
    pass


def ghost_drop_y(board: Board, piece: Piece):
    y = piece.y
    while board.valid(piece, x=piece.x, y=y+1):
        y += 1
    return y


def rotate_with_kicks(board: Board, piece: Piece, dr: int):
    new_rot = (piece.rot + dr) % len(piece.shape_states)
    # simple wall-kick: try small offsets
    for dx, dy in [(0,0), (-1,0), (1,0), (-2,0), (2,0), (0,-1)]:
        if board.valid(piece, rot=new_rot, x=piece.x+dx, y=piece.y+dy):
            piece.rot = new_rot
            piece.x += dx
            piece.y += dy
            return True
    return False


def draw_text(surf, text, pos, size=20, color=WHITE, align_left=True):
    font = pygame.font.SysFont('consolas', size)
    txt = font.render(text, True, color)
    rect = txt.get_rect()
    if align_left:
        rect.topleft = pos
    else:
        rect.topright = pos
    surf.blit(txt, rect)


def draw_piece(surf, piece: Piece, ox, oy, ghost=False):
    for x, y in piece.cells():
        if y < 0:
            continue
        rect = pygame.Rect(ox + x*CELL, oy + y*CELL, CELL, CELL)
        color = piece.color
        if ghost:
            color = tuple(min(255, c + 100) for c in color)
        pygame.draw.rect(surf, color, rect.inflate(-2, -2), 2 if ghost else 0)


def draw_mini_piece(surf, kind: str, px, py):
    states = SHAPES[kind]
    r = states[0]
    w, h = len(r[0]), len(r)
    offset_x = px + (CELL*4 - w*CELL)//2
    offset_y = py + (CELL*3 - h*CELL)//2
    for j, row in enumerate(r):
        for i, v in enumerate(row):
            if v:
                rect = pygame.Rect(offset_x + i*CELL, offset_y + j*CELL, CELL, CELL)
                pygame.draw.rect(surf, COLORS[kind], rect.inflate(-6, -6))


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption('Tetris')
    clock = pygame.time.Clock()

    board = Board()
    bag = Bag7()

    current = Piece(bag.next())
    next_queue = [Piece(bag.next()) for _ in range(5)]
    held = None
    can_hold = True

    fall_timer = 0.0
    gravity_map = [0.9, 0.8, 0.7, 0.6, 0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.22, 0.2, 0.18, 0.16, 0.14, 0.12, 0.1]

    soft_drop = False
    paused = False

    move_left = move_right = False
    das = 0
    last_move = 0

    def spawn_next():
        nonlocal current, next_queue, can_hold
        current = next_queue.pop(0)
        next_queue.append(Piece(bag.next()))
        can_hold = True
        if not board.valid(current):
            raise GameOver

    def hold():
        nonlocal held, current, can_hold
        if not can_hold:
            return
        can_hold = False
        if held is None:
            held = Piece(current.kind)
            current = next_queue.pop(0)
            next_queue.append(Piece(bag.next()))
        else:
            held.kind, current.kind = current.kind, held.kind
            held.rot = held.x = held.y = 0
            current.rot = 0
            current.x = COLS // 2 - 2
            current.y = -2
        if not board.valid(current):
            # if swap results in invalid position, try standard kick to spawn
            for dx in (-1, 1, -2, 2, 0):
                if board.valid(current, x=current.x+dx, y=current.y):
                    current.x += dx
                    break

    def hard_drop():
        nonlocal current
        current.y = ghost_drop_y(board, current)
        board.lock(current)
        spawn_next()

    def try_move(dx, dy):
        nonlocal current
        nx, ny = current.x + dx, current.y + dy
        if board.valid(current, x=nx, y=ny):
            current.x, current.y = nx, ny
            return True
        return False

    def soft_or_gravity(dt):
        nonlocal fall_timer
        speed = gravity_map[min(board.level-1, len(gravity_map)-1)]
        if soft_drop:
            speed = 0.03
        fall_timer += dt
        moved = False
        while fall_timer >= speed:
            fall_timer -= speed
            if not try_move(0, 1):
                # lock if cannot move down
                board.lock(current)
                spawn_next()
                moved = True
                break
            moved = True
        return moved

    running = True
    try:
        while running:
            dt = clock.tick(FPS) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_p):
                        paused = not paused
                    if paused:
                        continue
                    if event.key == pygame.K_LEFT:
                        move_left = True
                        das = 0
                        try_move(-1, 0)
                    elif event.key == pygame.K_RIGHT:
                        move_right = True
                        das = 0
                        try_move(1, 0)
                    elif event.key in (pygame.K_UP, pygame.K_x):
                        rotate_with_kicks(board, current, +1)
                    elif event.key == pygame.K_z:
                        rotate_with_kicks(board, current, -1)
                    elif event.key == pygame.K_DOWN:
                        soft_drop = True
                    elif event.key == pygame.K_SPACE:
                        hard_drop()
                    elif event.key in (pygame.K_c, pygame.K_LSHIFT, pygame.K_RSHIFT):
                        hold()
                elif event.type == pygame.KEYUP:
                    if event.key == pygame.K_LEFT:
                        move_left = False
                    elif event.key == pygame.K_RIGHT:
                        move_right = False
                    elif event.key == pygame.K_DOWN:
                        soft_drop = False

            if paused:
                screen.fill(BLACK)
                draw_text(screen, 'Paused', (WIDTH//2, HEIGHT//2-20), size=36, align_left=False)
                pygame.display.flip()
                continue

            # DAS/ARR like movement
            if move_left or move_right:
                das += dt
                if das > 0.15:  # delay
                    last_move += dt
                    if last_move > 0.05:  # repeat rate
                        last_move = 0
                        try_move(-1 if move_left else 1, 0)
            else:
                last_move = 0

            soft_or_gravity(dt)

            # draw
            screen.fill(BLACK)
            # board
            board.draw(screen, offset=(0,0))

            # ghost
            gy = ghost_drop_y(board, current)
            ghost = Piece(current.kind)
            ghost.rot = current.rot
            ghost.x = current.x
            ghost.y = gy
            draw_piece(screen, ghost, 0, 0, ghost=True)

            # current piece
            draw_piece(screen, current, 0, 0)

            # side panel
            panel_x = COLS * CELL + 10
            draw_text(screen, f'Score: {board.score}', (panel_x, 10))
            draw_text(screen, f'Level: {board.level}', (panel_x, 40))
            draw_text(screen, f'Lines: {board.lines_cleared}', (panel_x, 70))

            draw_text(screen, 'Next', (panel_x, 110))
            for i, p in enumerate(next_queue[:3]):
                draw_mini_piece(screen, p.kind, panel_x, 140 + i * (CELL*3 + 10))

            draw_text(screen, 'Hold', (panel_x + CELL*3, 110), align_left=False)
            if held:
                draw_mini_piece(screen, held.kind, panel_x + CELL*3, 140)

            pygame.display.flip()

    except GameOver:
        # game over screen
        over = True
        timer = 0
        while over:
            dt = clock.tick(FPS) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    over = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        over = False
                    else:
                        # restart
                        main()
                        return
            screen.fill(BLACK)
            draw_text(screen, 'Game Over', (WIDTH//2, HEIGHT//2-40), size=42, align_left=False)
            draw_text(screen, f'Score: {board.score}', (WIDTH//2, HEIGHT//2+10), size=28, align_left=False)
            draw_text(screen, 'Press any key to restart, or Esc to quit', (WIDTH//2, HEIGHT//2+50), size=18, align_left=False)
            pygame.display.flip()

    finally:
        pygame.quit()


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        pass
