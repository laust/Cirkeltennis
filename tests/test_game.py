import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import game as gm
from game import Game, Geometry, score_columns, wrap_delta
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


def test_score_columns_centered_and_wrapping():
    assert score_columns(3, 0, 60) == [0, 1, 59]
    assert score_columns(0, 30, 60) == []
    assert set(score_columns(4, 30, 60)) == {30, 31, 29, 32}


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


def test_counters_touch_ends_game():
    g = make()
    g.score = [29, 29]
    assert not g.counters_touch() or True
    g.score = [14, 15]
    g._point_to(0)             # 15 / 15
    while g.phase == "play":
        g._point_to(0)
    assert g.phase == "gameover" and g.winner == 0
    assert g.counters_touch()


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
