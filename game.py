"""Ren spillogik (ingen I/O). Alt regnes i cm, så bevægelse er ens i alle retninger.

Cylinderen: x wrapper (omkreds = bredde * kolonneafstand). Spiller 1's bat står
i kolonne 0, spiller 2's bat i kolonne bredde/2. Række 0 er reserveret til score.
"""
import math
import random
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

# --- Faste konstanter (indstillinger der kan justeres ligger i Settings) ----
MAX_SERVE_ANGLE = math.radians(30)
COUNTDOWN_SECONDS = 3.0

# TOML-sektion -> {nøgle: Settings-felt}
_CONFIG_KEYS = {
    "bat": {"rows": "bat_rows", "speed": "bat_speed"},
    "ball": {"speed": "ball_speed", "rows": "ball_rows", "speedup": "ball_speedup",
             "max_speed": "ball_max_speed"},
    "field": {"top": "play_top", "bottom": "play_bottom"},
}


@dataclass(frozen=True)
class Settings:
    """Justerbare spilparametre. Læses typisk fra en TOML-fil (se configs/)."""
    bat_rows: int = 48          # bat-højde i rækker
    bat_speed: float = 200.0    # bat-fart i rækker/sek
    ball_rows: int = 8          # boldens højde i rækker (bredde er 1 kolonne)
    ball_speed: float = 220.0   # boldens startfart i cm/sek
    ball_speedup: float = 1.02  # fartfaktor pr. træf (1.0 = ingen acceleration)
    ball_max_speed: float = 360.0   # loft for boldens fart i cm/sek
    play_top: int = 1           # første række i spillerummet (række 0 er score)
    play_bottom: int | None = None   # sidste række; None = næstnederste række (nederste er score)

    def __post_init__(self):
        for name in ("bat_rows", "ball_rows", "play_top"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{name} skal være et heltal, ikke {v!r}")
        if self.play_bottom is not None and (isinstance(self.play_bottom, bool)
                                             or not isinstance(self.play_bottom, int)):
            raise ValueError(f"play_bottom skal være et heltal, ikke {self.play_bottom!r}")
        for name in ("bat_speed", "ball_speed", "ball_speedup", "ball_max_speed"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
                raise ValueError(f"{name} skal være et tal > 0, ikke {v!r}")
        if self.ball_speedup < 1.0:
            raise ValueError("ball.speedup skal være mindst 1.0 (1.0 = ingen acceleration)")
        if self.ball_max_speed < self.ball_speed:
            raise ValueError(f"ball.max_speed ({self.ball_max_speed}) må ikke være mindre end "
                             f"ball.speed ({self.ball_speed})")
        if self.bat_rows < 1 or self.ball_rows < 1:
            raise ValueError("bat_rows og ball_rows skal være mindst 1")
        if self.play_top < 1:
            raise ValueError("field.top skal være mindst 1 (række 0 er reserveret til score)")
        if self.play_bottom is not None:
            if self.play_bottom <= self.play_top:
                raise ValueError("field.bottom skal være større end field.top")
            if self.bat_rows >= self.play_bottom - self.play_top + 1:
                raise ValueError(f"bat.rows ({self.bat_rows}) skal være mindre end spillerummet "
                                 f"({self.play_bottom - self.play_top + 1} rækker)")

    @classmethod
    def from_file(cls, path) -> "Settings":
        """Læs TOML. Manglende nøgler = default; ukendte sektioner/nøgler afvises."""
        path = Path(path)
        try:
            with path.open("rb") as f:
                data = tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"{path}: ugyldig TOML: {exc}") from exc
        kwargs = {}
        for section, table in data.items():
            if section not in _CONFIG_KEYS:
                raise ValueError(f"{path}: ukendt sektion [{section}] (kendte: {', '.join(_CONFIG_KEYS)})")
            if not isinstance(table, dict):
                raise ValueError(f"{path}: '{section}' skal være en sektion [{section}]")
            for key, value in table.items():
                if key not in _CONFIG_KEYS[section]:
                    raise ValueError(f"{path}: ukendt nøgle '{key}' i [{section}] "
                                     f"(kendte: {', '.join(_CONFIG_KEYS[section])})")
                kwargs[_CONFIG_KEYS[section][key]] = value
        try:
            return cls(**kwargs)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    def describe(self) -> str:
        return ", ".join(f"{f.name}={getattr(self, f.name)}" for f in fields(self))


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


@dataclass
class Game:
    geo: Geometry
    settings: Settings = field(default_factory=Settings)
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self):
        g = self.geo
        self.s = self.settings
        self.top = self.s.play_top
        self.bottom = g.height - 2 if self.s.play_bottom is None else self.s.play_bottom
        if self.bottom > g.height - 2:
            raise ValueError(f"field.bottom ({self.bottom}) er udenfor spillerummet "
                             f"(sidste spilrække er {g.height - 2}; række {g.height - 1} er score)")
        if self.bottom <= self.top or self.s.bat_rows >= self.bottom - self.top + 1:
            raise ValueError("spillerummet er for lille til batten")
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
        return (self.top + self.bottom + 1) / 2

    def bat_limits(self) -> tuple[float, float]:
        half = self.s.bat_rows / 2
        return self.top + half, self.bottom + 1 - half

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
        self.speed = self.s.ball_speed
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
    @property
    def win_points(self) -> int:
        """Point der skal til: en spillers to rækker mødes midt mellem batsene (bredde/4 = 15)."""
        return (self.bat_cols[1] - self.bat_cols[0]) // 2

    def score_cells(self) -> list[tuple[int, int]]:
        """(kolonne, spiller) for alle score-prikker (vises i både øverste og nederste række). Begge spilleres point vises ved begge bats:
        ved en bats egen spiller vokser prikkerne mod højre fra batkolonnen, modstanderens mod venstre
        fra kolonnen til venstre for batten. En spillers to rækker mødes midt i 'sin' halvdel."""
        w = self.geo.width
        cells = []
        for site in (0, 1):
            col = self.bat_cols[site]
            for i in range(self.score[site]):
                cells.append(((col + i) % w, site))
            for i in range(self.score[1 - site]):
                cells.append(((col - 1 - i) % w, 1 - site))
        return cells

    # --- opdatering ---
    def update(self, dt: float, controls: tuple[int, int]) -> list[str]:
        """controls[p]: -1 = op, 0 = stå stille, +1 = ned. Returnerer lyd-events."""
        self.events = []
        lo, hi = self.bat_limits()
        for p in (0, 1):
            self.bat_y[p] = min(hi, max(lo, self.bat_y[p] + controls[p] * self.s.bat_speed * dt))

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

        # Lodret: preller af i spillerummets kanter
        half = self.s.ball_rows / 2 * g.row_cm
        ymin, ymax = self.top * g.row_cm + half, (self.bottom + 1) * g.row_cm - half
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
                bat_half = self.s.bat_rows / 2 * g.row_cm + half
                if abs(y_cross - self.bat_center_cm(p)) <= bat_half:
                    # Træf: indgangsvinkel = udgangsvinkel
                    self.vx = -self.vx
                    self.speed = min(self.s.ball_max_speed, self.speed * self.s.ball_speedup)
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
        if self.score[p] >= self.win_points:
            self.phase = "gameover"
            self.winner = p
            self.events.append("gameover")
