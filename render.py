"""Tegner et spil-snapshot til en RGB24-frame (width*height*3 bytes)."""
from game import Game

COLORS = ((0, 200, 255), (255, 40, 160))   # spiller 1 cyan, spiller 2 magenta
BALL = (255, 255, 0)
DIGIT = (255, 255, 255)
EDGE = (35, 35, 35)      # kantlinjer når spillerummet er indsnævret

# 3x5 font til nedtællingen
FONT = {
    1: ("010", "110", "010", "010", "111"),
    2: ("111", "001", "111", "100", "111"),
    3: ("111", "001", "111", "001", "111"),
}
DIGIT_CELL_ROWS = 14   # rækker pr. font-celle, så cifrene ser nogenlunde kvadratiske ud


class Canvas:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 3)

    def set(self, x: int, y: int, color):
        if 0 <= y < self.h:
            i = ((y * self.w) + x % self.w) * 3
            self.buf[i:i + 3] = bytes(color)

    def rect(self, x0: int, y0: int, wcols: int, hrows: int, color):
        for y in range(round(y0), round(y0) + hrows):
            for x in range(x0, x0 + wcols):
                self.set(x, y, color)


def draw_digit(c: Canvas, digit: int, center_col: int, top_row: int):
    for r, line in enumerate(FONT[digit]):
        for k, ch in enumerate(line):
            if ch == "1":
                c.rect(center_col - 1 + k, top_row + r * DIGIT_CELL_ROWS, 1, DIGIT_CELL_ROWS, DIGIT)


def render(game: Game, frame_no: int) -> bytes:
    g = game.geo
    c = Canvas(g.width, g.height)

    # kantlinjer for indsnævret spillerum (øverste og nederste række er score og røres ikke)
    for edge in (game.top - 1, game.bottom + 1):
        if 1 <= edge <= g.height - 2:
            for x in range(g.width):
                c.set(x, edge, EDGE)

    if game.phase == "countdown":
        digit = game.countdown_digit()
        top = int(game.field_mid() - 2.5 * DIGIT_CELL_ROWS)
        for col in game.bat_cols:
            draw_digit(c, digit, col, top)

    # score-prikker i øverste og nederste række (vinderens prikker blinker ved game over)
    for x, p in game.score_cells():
        if game.phase == "gameover" and game.winner == p and (frame_no // 6) % 2:
            continue
        c.set(x, 0, COLORS[p])
        c.set(x, g.height - 1, COLORS[p])

    # bats
    for p in (0, 1):
        color = COLORS[p]
        if game.phase == "waiting":            # puls = "tryk mellemrum"
            f = 0.35 + 0.65 * abs((frame_no % 40) - 20) / 20
            color = tuple(int(v * f) for v in color)
        c.rect(game.bat_cols[p], game.bat_y[p] - game.s.bat_rows / 2, 1, game.s.bat_rows, color)

    # bold (skjult mens vi venter på start)
    if game.phase == "waiting":
        return bytes(c.buf)
    bx = int(game.bx / g.col_cm) % g.width
    by_row = game.by / g.row_cm
    c.rect(bx, by_row - game.s.ball_rows / 2, 1, game.s.ball_rows, BALL)
    return bytes(c.buf)
