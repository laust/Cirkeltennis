# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Cylinder-Pong: a two-player pong ("stangtennis") for the Orange Makers / Lysfest 2027 LED cylinder display (60x144 px, x wraps around, 40 fps). The display server is hosted on another machine; the game runs locally and talks to it over WebSocket. Not a git repository.

## Commands

- Run: `venv/bin/python main.py [--host HOST:PORT] [--demo] [--no-spec-sync] [--input auto|evdev|kitty|timeout] [--config FILE]` (host defaults to `$DISPLAY_HOST` or `localhost:8080`; `--demo` uses bots and no keyboard; the game idles until space is pressed, controls w/z and i/m, q quits)
- Tests: `venv/bin/python -m pytest -q` (single: `venv/bin/python -m pytest tests/test_game.py::test_hit_reflects_with_same_angle`)
- Install deps: `venv/bin/pip install -r requirements.txt`
- Local simulator of the display: `../PixelArena-macos/run-simulator.sh`
- Use relative paths in shell commands (absolute paths trigger permission prompts).

## Display spec

The protocol spec is served at `http://<host>/` and cached in `spec.md`. `spec.py` refreshes it on every start (warns with a diff if it changed, falls back to the local copy if the server is unreachable). Re-fetch it before changing protocol-related code; read display size from the `welcome` message, never hardcode it.

## Architecture

- `game.py` — pure logic, no I/O. Everything is simulated in **cm** (columns 10 cm, rows 0.694 cm apart) so speed is isotropic; x wraps modulo circumference. Bat 1 at column 0, bat 2 at column width/2. Ball collision is a swept test against each bat's x-plane (`_move_ball`): hit = flip `vx`, miss = opponent scores and the ball keeps travelling round to the other bat. Rows 0 and height-1 are reserved for score (same dots in both); the default play field is rows 1..height-2. Phases: `waiting` → (space → `start_game()`) `countdown` → `play` → `gameover`; waiting and gameover stay until a player presses space (no auto-restart). Score dots (`score_cells`) show both players' points at both bats: at a bat its own player grows right from the bat column, the opponent grows left from the column before it. A player's two rows meet at the midpoint of their half after `win_points` (= width/4 = 15) points, which ends the game.
- Tuning lives in `Settings` (`game.py`), loaded from a TOML file via `--config` (templates in `configs/`: `default`, `fast`, `tight`; sections `[bat] rows, speed`, `[ball] rows, speed, speedup, max_speed`, `[field] top, bottom`; unknown keys are rejected; needs Python 3.11+ for `tomllib`). Bat speed is in rows/s, ball speed/max_speed in cm/s, ball speedup = factor per hit; the play field is rows `top..bottom` (top and bottom row are score) and `render.py` draws dim edge lines when it is narrowed.
- `render.py` — draws a `Game` to a 25920-byte RGB frame (score dots in the top and bottom row, bats, ball, 3x5 countdown digits drawn at both bats).
- `keys.py` — local keyboard input, NOT the server's `input` messages. Stdlib only; must run headless on a Raspberry Pi, so no GUI/pynput/pygame. P1: w up / z down; P2: i up / m down; space starts a game (`start_pressed`); q quits. Three backends chosen by `open_keys` (`--input auto|evdev|kitty|timeout`): `EvdevKeys` (Linux `/dev/input/event*`, real press/release, needs group `input`), `KittyKeys` (terminal kitty keyboard protocol, real press/release, e.g. iTerm2), `TimeoutKeys` (plain-terminal fallback: no key-release exists, so a key counts as held briefly after each press/repeat; jerky and only the last-pressed key auto-repeats). Backend parsing is unit-tested via `feed()`; detection against a real terminal/device is only verifiable by hand.
- `main.py` — tick-driven loop: on each server `tick`, update the game, send one frame; sends `tone` messages for events.
- `spec.py` — spec fetch/cache/diff.
