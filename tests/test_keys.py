import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from keys import EvdevKeys, KittyKeys, TimeoutKeys, _EV_FMT


# --- timeout-fallback -------------------------------------------------------
def test_timeout_single_tap_holds_briefly():
    k = TimeoutKeys()
    k.feed("w", now=10.0)
    assert k.controls(now=10.05) == (-1, 0)
    assert k.controls(now=10.20) == (0, 0)


def test_timeout_auto_repeat_keeps_holding():
    k = TimeoutKeys()
    k.feed("m", now=10.0)
    for i in range(1, 20):
        k.feed("m", now=10.0 + i * 0.03)
        assert k.controls(now=10.0 + i * 0.03 + 0.05) == (0, 1)
    assert k.controls(now=11.0) == (0, 0)


def test_timeout_opposite_key_and_independent_players():
    k = TimeoutKeys()
    k.feed("w", now=1.0)
    k.feed("z", now=1.02)
    k.feed("i", now=1.03)
    assert k.controls(now=1.05) == (1, -1)


def test_timeout_quit():
    k = TimeoutKeys()
    k.feed("q")
    assert k.quit


# --- kitty keyboard protocol ------------------------------------------------
def test_kitty_hold_until_release_no_timeout():
    k = KittyKeys()
    k.feed("\x1b[119;1:1u")                       # w tryk
    assert k.controls() == (-1, 0)
    k.feed("\x1b[119;1:2u" * 5)                   # repeat
    assert k.controls(now=9999) == (-1, 0)        # holdes uanset tid
    k.feed("\x1b[119;1:3u")                       # slip
    assert k.controls() == (0, 0)


def test_kitty_both_players_held_simultaneously():
    k = KittyKeys()
    k.feed("\x1b[119u\x1b[109;1:1u")              # w (uden modifier-felt) og m
    assert k.controls() == (-1, 1)
    k.feed("\x1b[119;1:3u")
    assert k.controls() == (0, 1)


def test_kitty_split_sequence_and_quit():
    k = KittyKeys()
    k.feed("\x1b[12")
    assert k.controls() == (0, 0)
    k.feed("2u")                                  # z = 122
    assert k.controls() == (1, 0)
    k.feed("\x1b[99;5:1u")                        # Ctrl-C
    assert k.quit


# --- evdev ------------------------------------------------------------------
def ev(code, value):
    return struct.pack(_EV_FMT, 0, 0, 1, code, value)


def test_evdev_press_hold_release_two_players():
    k = EvdevKeys()
    k.feed(ev(17, 1) + ev(50, 1))                 # w og m trykket
    assert k.controls() == (-1, 1)
    k.feed(ev(17, 2))                             # repeat ændrer intet
    assert k.controls() == (-1, 1)
    k.feed(ev(17, 0))                             # w sluppet
    assert k.controls() == (0, 1)


def test_evdev_ignores_other_events_and_handles_partial_reads():
    k = EvdevKeys()
    data = struct.pack(_EV_FMT, 0, 0, 2, 0, 5) + ev(44, 1)    # mus-bevægelse + z
    k.feed(data[:10], fd=5)
    k.feed(data[10:], fd=5)
    assert k.controls() == (1, 0)


def test_space_starts_on_all_backends():
    k = TimeoutKeys(); k.feed(" "); assert k.start_pressed
    k = KittyKeys(); k.feed("\x1b[32;1:2u"); assert not k.start_pressed   # repeat ignoreres
    k.feed("\x1b[32u"); assert k.start_pressed
    k = EvdevKeys(); k.feed(ev(57, 2)); assert not k.start_pressed
    k.feed(ev(57, 1)); assert k.start_pressed
