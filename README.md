# Cirkeltennis

Two-player stangtennis for the Orange Makers / Pixel Arena LED cylinder display (60 x 144 pixels, wrapping around a circle). The players stand back to back. The ball travels around the cylinder.

## Run it

1. **Install** (needs Python 3.11 or newer):
   ```sh
   python3 -m venv venv
   venv/bin/pip install -r requirements.txt
   ```

2. **Start a display.** Either use the real display server, or download the simulator from [github.com/baldurn/PixelArena/releases](https://github.com/baldurn/PixelArena/releases), unpack it and run `./run-simulator.sh`. (On macOS, if the download is blocked, run `xattr -dr com.apple.quarantine .` once in the unpacked folder.)

3. **Start the game:**
   ```sh
   venv/bin/python main.py
   ```
   For a display on another machine: `venv/bin/python main.py --host 192.168.1.50:8080`.

4. **Press space** to start. Space also starts a new game after one ends.

## Controls

| | Player 1 | Player 2 |
|---|---|---|
| Bat up | `w` | `i` |
| Bat down | `z` | `m` |

`space` starts a game. `q` quits.

**Important:** the terminal window that `main.py` was started in must be in focus, or the game won't receive any key presses. Click on it before you play. (This is not needed with the evdev backend on Linux, which reads the keyboard directly.)

Hold a key to move the bat. This works smoothly in iTerm2, kitty and WezTerm, and on Linux (including a Raspberry Pi). In other terminals the bats move in steps. See [Keyboard input](#keyboard-input).

## Rules

- Hit the ball and it flies back at the same angle.
- Miss it and your opponent gets a point. The ball keeps going around the cylinder to the other bat.
- The top and bottom rows show both players' points. A player wins at 15 points, when their dots reach the middle.

## Options

| Option | |
|---|---|
| `--host HOST:PORT` | Display server (default `localhost:8080`, or `$DISPLAY_HOST`) |
| `--config FILE` | Game settings from a TOML file, see [Configuration](#configuration) |
| `--demo` | Bots play, no keyboard needed |
| `--input auto\|evdev\|kitty\|timeout` | Force a keyboard backend |
| `--no-spec-sync` | Don't fetch the display spec at startup |

## Configuration

Bat size and speed, ball speed and acceleration, and the play field are set in a TOML file:

```sh
venv/bin/python main.py --config configs/tight.toml
```

```toml
[bat]
rows = 48        # bat height in rows (a row is 0.69 cm)
speed = 200      # bat speed in rows/s

[ball]
rows = 8
speed = 220      # start speed in cm/s
speedup = 1.02   # speed factor per hit (1.0 = no acceleration)
max_speed = 360  # speed cap in cm/s

[field]
top = 1          # first and last row of the play field;
bottom = 142     # the top and bottom display rows show the score
```

Missing keys use the defaults. Unknown keys are rejected at startup. Templates are in `configs/`: `default.toml`, `fast.toml` (faster bat only) and `tight.toml` (faster, longer bat, narrower field).

## Keyboard input

The game reads the keyboard locally, not through the display server. It needs no GUI or extra permissions, so it runs headless on a Raspberry Pi. The backend is chosen automatically and printed at startup:

- **evdev** (Linux): reads `/dev/input/event*`. The user must be in the `input` group (`sudo usermod -aG input $USER`, then log in again).
- **kitty** (terminal): for terminals with the kitty keyboard protocol, such as iTerm2, kitty and WezTerm. The terminal window must be in focus.
- **timeout** (fallback): works in any terminal, but terminals never report key release, so bats move in steps and only the last pressed key auto-repeats. The terminal window must be in focus.

## Sound

Sound effects are played by the display server: the game sends it short `tone` messages (for example a Pong bleep when a bat hits the ball). If the server has audio turned off, as the macOS simulator does, nothing is played, and the game says so at startup.

## Display spec

The protocol spec is served by the display server at `http://<host>/`. A local copy is kept in `spec.md` and refreshed at every start. The game warns if it changed, and falls back to the local copy if the server can't be reached.

## Tests

```sh
venv/bin/python -m pytest -q
```
