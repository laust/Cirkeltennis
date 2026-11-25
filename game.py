"""Ren spillogik (ingen I/O). Alt regnes i cm, så bevægelse er ens i alle retninger.

Cylinderen: x wrapper (omkreds = bredde * kolonneafstand). Spiller 1's bat står
i kolonne 0, spiller 2's bat i kolonne bredde/2. Række 0 er reserveret til score.
"""
import math
import random
from dataclasses import dataclass, field

# --- Justerbare konstanter -------------------------------------------------
BAT_ROWS = 36            # bat-højde i rækker
BAT_SPEED_ROWS = 90.0    # bat-hastighed i rækker/sek
BALL_ROWS = 8            # boldens højde i rækker (bredde er 1 kolonne)
BALL_SPEED = 220.0       # start-hastighed i cm/sek
BALL_SPEED_MAX = 480.0
BALL_SPEEDUP = 1.04      # faktor pr. træf
MAX_SERVE_ANGLE = math.radians(30)
COUNTDOWN_SECONDS = 3.0


@dataclass
class Geometry:
    width: int
    height: int
    col_cm: float = 10.0
    row_cm: float = 0.6944

    @classmethod
    def from_welcome(cls, welcome: dict) -> "Geometry":
        d = welcome["display"]
        phys = d.get("physical", {})
        return cls(d["width"], d["height"],
                   phys.get("column_pitch_cm", 10.0), phys.get("row_pitch_cm", 0.6944))

    @property
    def circumference(self) -> float:
        return self.width * self.col_cm

    def plane_x(self, col: int) -> float:
        """Midten af en kolonne i cm."""
        return (col + 0.5) * self.col_cm


def wrap_delta(a: float, b: float, circ: float) -> float:
    """Korteste fortegnsbehæftede afstand a-b rundt om cylinderen, i [-circ/2, circ/2)."""
    return (a - b + circ / 2) % circ - circ / 2


def score_columns(n: int, center: int, width: int) -> list[int]:
    """Kolonner for n score-prikker centreret om `center` (wrapper): 0,+1,-1,+2,-2 ..."""
    cols = []
    for i in range(n):
        step = (i + 1) // 2
        off = step if i % 2 == 1 else -step
        cols.append((center + off) % width)
    return cols


@dataclass
class Game:
    geo: Geometry
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self):
        g = self.geo
        self.bat_cols = (0, g.width // 2)
        self.bat_y = [self.field_mid(), self.field_mid()]   # midte i rækker
        self.score = [0, 0]
        self.phase = "waiting"      # venter på at en spiller trykker mellemrum
        self.timer = COUNTDOWN_SECONDS
        self.winner = None
        self.last_scorer = None
        self.events: list[str] = []
        self._last_digit = None
        self.serve()

    # --- hjælpere ---
    def field_mid(self) -> float:
        return (1 + self.geo.height) / 2

    def bat_limits(self) -> tuple[float, float]:
        half = BAT_ROWS / 2
        return 1 + half, self.geo.height - half

    def bat_center_cm(self, p: int) -> float:
        return self.bat_y[p] * self.geo.row_cm

    def serve(self, toward: int | None = None):
        g = self.geo
        self.bx = g.circumference / 4          # midt mellem bat 1 og 2
        self.by = self.field_mid() * g.row_cm
        angle = self.rng.uniform(-MAX_SERVE_ANGLE, MAX_SERVE_ANGLE)
        if toward is None:
            toward = self.rng.choice((0, 1))
        direction = 1 if toward == 1 else -1   # bat 2 ligger i +x-retning fra serveringspunktet
        self.speed = BALL_SPEED
        self.vx = direction * self.speed * math.cos(angle)
        self.vy = self.speed * math.sin(angle)

    def start_game(self):
        """Mellemrum: start (ny) kamp med nedtælling. Kun fra 'waiting' eller 'gameover'."""
        if self.phase not in ("waiting", "gameover"):
            return
        self.score = [0, 0]
        self.winner = None
        self.phase = "countdown"
        self.timer = COUNTDOWN_SECONDS
        self._last_digit = None
        self.serve(toward=self.rng.choice((0, 1)))

    # --- score ---
    def score_sets(self) -> tuple[list[int], list[int]]:
        w = self.geo.width
        return (score_columns(self.score[0], self.bat_cols[0], w),
                score_columns(self.score[1], self.bat_cols[1], w))

    def counters_touch(self) -> bool:
        a, b = self.score_sets()
        w = self.geo.width
        for x in a:
            for y in b:
                if abs(wrap_delta(x, y, w)) <= 1:
                    return True
        return False

    # --- opdatering ---
    def update(self, dt: float, controls: tuple[int, int]) -> list[str]:
        """controls[p]: -1 = op, 0 = stå stille, +1 = ned. Returnerer lyd-events."""
        self.events = []
        lo, hi = self.bat_limits()
        for p in (0, 1):
            self.bat_y[p] = min(hi, max(lo, self.bat_y[p] + controls[p] * BAT_SPEED_ROWS * dt))

        if self.phase == "countdown":
            self.timer -= dt
            digit = max(1, math.ceil(self.timer))
            if digit != self._last_digit:
                self._last_digit = digit
                self.events.append("tick")
            if self.timer <= 0:
                self.phase = "play"
                self.events.append("go")
        elif self.phase == "play":
            self._move_ball(dt)
        return self.events

    def countdown_digit(self) -> int:
        return max(1, math.ceil(self.timer))

    def _move_ball(self, dt: float):
        g = self.geo
        circ = g.circumference
        x0, y0 = self.bx, self.by
        dx, dy = self.vx * dt, self.vy * dt

        # Lodret: preller af i række 1 .. højde (række 0 er score)
        half = BALL_ROWS / 2 * g.row_cm
        ymin, ymax = 1 * g.row_cm + half, g.height * g.row_cm - half
        y1 = y0 + dy
        if y1 < ymin:
            y1 = 2 * ymin - y1
            self.vy = abs(self.vy)
        elif y1 > ymax:
            y1 = 2 * ymax - y1
            self.vy = -abs(self.vy)

        # Vandret: sweep mod hver bats plan
        new_dx = dx
        for p in (0, 1):
            plane = g.plane_x(self.bat_cols[p])
            d_old = wrap_delta(x0, plane, circ)
            d_new = d_old + dx
            if abs(d_old) < circ / 4 and (d_old < 0 <= d_new or d_old > 0 >= d_new):
                t = d_old / (d_old - d_new)
                y_cross = y0 + (y1 - y0) * t
                bat_half = BAT_ROWS / 2 * g.row_cm + half
                if abs(y_cross - self.bat_center_cm(p)) <= bat_half:
                    # Træf: indgangsvinkel = udgangsvinkel
                    self.vx = -self.vx
                    self.speed = min(BALL_SPEED_MAX, self.speed * BALL_SPEEDUP)
                    k = self.speed / math.hypot(self.vx, self.vy)
                    self.vx *= k
                    self.vy *= k
                    new_dx = -d_new - d_old        # spejl overskydende bevægelse
                    self.events.append("hit")
                else:
                    self.events.append("miss")
                    self._point_to(1 - p)
                break

        self.bx = (x0 + new_dx) % circ
        self.by = y1

    def _point_to(self, p: int):
        self.score[p] += 1
        self.last_scorer = p
        if self.counters_touch():
            self.phase = "gameover"
            self.winner = p
            self.events.append("gameover")
