import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import game as gm
from game import Game, Geometry, wrap_delta
from render import render

DT = 1 / 40


def make():
    g = Game(Geometry(60, 144), rng=random.Random(1))
    g.phase = "play"
    return g


def place(g, col, row, vx, vy=0.0):
    g.bx = g.geo.plane_x(col) % g.geo.circumference
    g.by = row * g.geo.row_cm
    g.vx, g.vy = vx, vy


def test_wrap_delta_short_way():
    assert wrap_delta(5, 595, 600) == 10
    assert wrap_delta(595, 5, 600) == -10


def cells(g):
    return {(x, p) for x, p in g.score_cells()}


def test_score_cells_grow_right_for_local_and_left_for_opponent():
    g = make()
    g.score = [3, 2]
    c = cells(g)
    # ved bat 1 (kolonne 0): P1 vokser mod højre, P2 mod venstre (wrapper)
    assert {(0, 0), (1, 0), (2, 0)} <= c and {(59, 1), (58, 1)} <= c
    # ved bat 2 (kolonne 30): P2 vokser mod højre, P1 mod venstre
    assert {(30, 1), (31, 1)} <= c and {(29, 0), (28, 0), (27, 0)} <= c
    assert len(g.score_cells()) == 2 * (3 + 2)         # begge point vises begge steder
    assert len({x for x, _ in g.score_cells()}) == len(g.score_cells())   # ingen overlap


def test_win_points_and_rows_meet_in_the_middle():
    g = make()
    assert g.win_points == 15
    g.score = [14, 0]
    g._point_to(0)                                     # 15. point
    assert g.phase == "gameover" and g.winner == 0
    c = cells(g)
    for x in range(0, 30):                             # P1's to rækker dækker 0..14 og 15..29
        assert (x, 0) in c
    assert not any(p == 0 and x >= 30 for x, p in c)


def test_p2_rows_meet_at_the_other_midpoint():
    g = make()
    g.score = [0, 14]
    g._point_to(1)
    assert g.phase == "gameover" and g.winner == 1
    c = cells(g)
    for x in list(range(30, 45)) + list(range(45, 60)):
        assert (x, 1) in c


def test_hit_reflects_with_same_angle():
    g = make()
    g.bat_y[1] = 72
    # nærmer sig bat 2 (kolonne 30) fra venstre
    place(g, 29, 72, vx=300.0, vy=60.0)
    vy_before = g.vy
    for _ in range(10):
        g.update(DT, (0, 0))
    assert g.vx < 0
    assert math.copysign(1, g.vy) == math.copysign(1, vy_before)
    assert g.score == [0, 0]


def test_miss_gives_opponent_point_and_ball_continues_to_other_bat():
    g = make()
    g.bat_y[1] = 20            # bat 2 langt væk
    g.bat_y[0] = 72
    place(g, 29, 100, vx=300.0)
    events = []
    for _ in range(200):
        events += g.update(DT, (0, 0))
        if g.score[0] == 1:
            break
    assert g.score == [1, 0] and "miss" in events
    assert g.vx > 0            # fortsætter videre i samme retning
    # bolden når nu bat 1 (kolonne 0 = 60) fra den anden side og kan blive ramt
    g.bat_y[0] = g.by / g.geo.row_cm
    for _ in range(200):
        g.update(DT, (0, 0))
        if g.vx < 0:
            break
    assert g.vx < 0 and g.score == [1, 0]


def test_each_plane_crossing_scored_once():
    g = make()
    g.bat_y[1] = 20
    place(g, 29, 100, vx=300.0)
    for _ in range(40):
        g.update(DT, (0, 0))
    assert g.score[0] == 1 and g.score[1] == 0


def test_top_and_bottom_bounce():
    g = make()
    place(g, 15, 3, vx=0.0, vy=-200.0)
    g.vx = 1.0
    g.update(DT, (0, 0))
    assert g.vy > 0
    assert g.by / g.geo.row_cm >= 1


def test_game_continues_below_win_points():
    g = make()
    g.score = [13, 14]
    g._point_to(0)
    assert g.phase == "play" and g.score == [14, 14]


def test_bat_clamped_to_field():
    g = make()
    for _ in range(400):
        g.update(DT, (-1, 1))
    lo, hi = g.bat_limits()
    assert g.bat_y[0] == lo and g.bat_y[1] == hi


def test_countdown_then_play_and_frame_size():
    g = Game(Geometry(60, 144), rng=random.Random(2))
    assert g.phase == "waiting"
    for _ in range(100):                       # intet sker uden mellemrum
        g.update(DT, (0, 0))
    assert g.phase == "waiting"
    g.start_game()
    assert g.phase == "countdown"
    frame = render(g, 0)
    assert len(frame) == 60 * 144 * 3 and any(frame)
    for _ in range(int(gm.COUNTDOWN_SECONDS * 40) + 2):
        g.update(DT, (0, 0))
    assert g.phase == "play"
    assert len(render(g, 1)) == 25920


def test_gameover_waits_for_start_then_restarts():
    g = make()
    g.score = [14, 15]
    while g.phase == "play":
        g._point_to(0)
    for _ in range(40 * 60):                   # et helt minut uden input
        g.update(DT, (0, 0))
    assert g.phase == "gameover"
    g.start_game()
    assert g.phase == "countdown" and g.score == [0, 0] and g.winner is None


def test_start_ignored_during_play():
    g = make()
    g.score = [3, 2]
    g.start_game()
    assert g.phase == "play" and g.score == [3, 2]


# --- Settings / config-filer ------------------------------------------------
import pytest
from game import Settings

CONFIGS = Path(__file__).resolve().parent.parent / "configs"


def write_cfg(tmp_path, text):
    p = tmp_path / "c.toml"
    p.write_text(text)
    return p


def test_settings_from_file_partial_uses_defaults(tmp_path):
    s = Settings.from_file(write_cfg(tmp_path, "[bat]\nspeed = 123\n"))
    assert s.bat_speed == 123 and s.bat_rows == Settings().bat_rows


def test_settings_unknown_key_or_section_rejected(tmp_path):
    with pytest.raises(ValueError, match="ukendt nøgle 'sped'"):
        Settings.from_file(write_cfg(tmp_path, "[bat]\nsped = 1\n"))
    with pytest.raises(ValueError, match="ukendt sektion"):
        Settings.from_file(write_cfg(tmp_path, "[bats]\nrows = 1\n"))


def test_settings_invalid_values_rejected(tmp_path):
    with pytest.raises(ValueError, match="mindre end spillerummet"):
        Settings.from_file(write_cfg(tmp_path, "[bat]\nrows = 100\n[field]\ntop = 20\nbottom = 100\n"))
    with pytest.raises(ValueError):
        Settings.from_file(write_cfg(tmp_path, "[field]\ntop = 0\n"))
    with pytest.raises(ValueError):
        Settings.from_file(write_cfg(tmp_path, '[bat]\nspeed = "fast"\n'))
    with pytest.raises(ValueError, match="ugyldig TOML"):
        Settings.from_file(write_cfg(tmp_path, "[bat\n"))


def test_all_shipped_configs_are_valid():
    files = sorted(CONFIGS.glob("*.toml"))
    assert {f.name for f in files} >= {"default.toml", "fast.toml", "tight.toml"}
    for f in files:
        Game(Geometry(60, 144), Settings.from_file(f))      # kaster ved fejl
    assert Settings.from_file(CONFIGS / "default.toml").bat_speed == Settings().bat_speed


def test_game_rejects_field_outside_display():
    with pytest.raises(ValueError, match="udenfor spillerummet"):
        Game(Geometry(60, 144), Settings(play_bottom=143))


def test_bat_clamped_to_narrowed_field():
    g = Game(Geometry(60, 144), Settings(bat_rows=40, play_top=20, play_bottom=124))
    for _ in range(400):
        g.update(DT, (-1, 1))
    assert g.bat_y[0] == 20 + 20 and g.bat_y[1] == 125 - 20


def test_ball_bounces_inside_narrowed_field():
    g = Game(Geometry(60, 144), Settings(play_top=30, play_bottom=110))
    g.phase = "play"
    place(g, 15, 60, vx=1.0, vy=-300.0)
    lo = 30 * g.geo.row_cm
    for _ in range(200):
        g.update(DT, (0, 0))
        assert g.by >= lo - 1e-9 and g.by <= 111 * g.geo.row_cm + 1e-9
    assert g.field_mid() == (30 + 110 + 1) / 2


def test_faster_bat_reaches_limit_sooner():
    def ticks_to_limit(speed):
        g = Game(Geometry(60, 144), Settings(bat_speed=speed))
        n = 0
        while g.bat_y[0] > g.bat_limits()[0]:
            g.update(DT, (-1, 0))
            n += 1
        return n
    assert ticks_to_limit(200) < ticks_to_limit(90) / 2 + 2


def test_ball_speedup_and_cap_from_settings():
    def speed_after_hits(settings, hits=20):
        g = Game(Geometry(60, 144), settings)
        g.phase = "play"
        g.bat_y = [72.0, 72.0]
        for _ in range(hits):
            g.bx = g.geo.plane_x(g.bat_cols[1]) - 1.0        # lige før bat 2
            g.by = 72 * g.geo.row_cm
            g.vx, g.vy = abs(g.vx), 0.0
            g.update(DT, (0, 0))
        return g.speed
    base = Settings().ball_speed
    assert speed_after_hits(Settings(ball_speedup=1.0)) == base               # ingen acceleration
    assert speed_after_hits(Settings(ball_speedup=1.1, ball_max_speed=300)) == 300   # loft
    assert speed_after_hits(Settings(ball_speedup=1.1, ball_max_speed=900)) > 300


def test_ball_speed_settings_validated(tmp_path):
    with pytest.raises(ValueError, match="mindst 1.0"):
        Settings(ball_speedup=0.9)
    with pytest.raises(ValueError, match="max_speed"):
        Settings(ball_speed=300, ball_max_speed=200)
    s = Settings.from_file(write_cfg(tmp_path, "[ball]\nspeedup = 1.05\nmax_speed = 400\n"))
    assert s.ball_speedup == 1.05 and s.ball_max_speed == 400


def test_score_shown_in_top_and_bottom_row_and_field_excludes_them():
    g = make()
    g.score = [3, 2]
    frame = render(g, 0)
    row = lambda y: [tuple(frame[(y * 60 + x) * 3:(y * 60 + x) * 3 + 3]) for x in range(60)]
    assert row(0) == row(143) and any(row(0))
    assert g.bottom == 142 and g.field_mid() == 72
    place(g, 15, 140, vx=1.0, vy=400.0)
    for _ in range(80):
        g.update(DT, (0, 0))
        assert g.by + g.s.ball_rows / 2 * g.geo.row_cm <= 143 * g.geo.row_cm + 1e-9
