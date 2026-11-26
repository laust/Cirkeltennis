"""Cirkeltennis: stangtennis for to spillere, ryg mod ryg, på LED-cylinderen.

Kør:  venv/bin/python main.py [--host HOST:PORT] [--demo]
"""
import argparse
import json
import os

from websockets.sync.client import connect

from game import Game, Geometry, Settings
from render import render
from spec import check_welcome, sync_spec

TONES = {
    "hit": {"wave": "square", "freq": 459, "ms": 96, "volume": 0.6},   # klassisk Pong-bip
    "miss": {"wave": "saw", "freq": 400, "to_freq": 120, "ms": 250, "volume": 0.5},
    "tick": {"wave": "square", "freq": 440, "ms": 80, "volume": 0.4},
    "go": {"wave": "square", "freq": 880, "ms": 200, "volume": 0.5},
    "gameover": {"wave": "triangle", "freq": 880, "to_freq": 220, "ms": 800, "volume": 0.6},
}


def bot_controls(game: Game) -> tuple[int, int]:
    """Simple bots til --demo: følg boldens y."""
    out = []
    for p in (0, 1):
        target = game.by / game.geo.row_cm
        diff = target - game.bat_y[p]
        out.append(0 if abs(diff) < 2 else (1 if diff > 0 else -1))
    return tuple(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("DISPLAY_HOST", "localhost:8080"))
    ap.add_argument("--demo", action="store_true", help="bots styrer batsene (ingen tastatur)")
    ap.add_argument("--no-spec-sync", action="store_true")
    ap.add_argument("--config", metavar="FILE", help="TOML med spilindstillinger, fx configs/tight.toml")
    ap.add_argument("--input", choices=("auto", "evdev", "kitty", "timeout"), default="auto",
                    help="tastatur-backend (default: auto = evdev på Linux, ellers kitty-protokol, ellers timeout)")
    args = ap.parse_args()

    try:
        settings = Settings.from_file(args.config) if args.config else Settings()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Fejl i --config: {exc}")
    print(f"Indstillinger ({args.config or 'defaults'}): {settings.describe()}")

    if not args.no_spec_sync:
        sync_spec(args.host)

    keys = None
    if not args.demo:
        from keys import open_keys
        keys, backend = open_keys(args.input)
        print(f"Tastatur-backend: {backend}")
        if backend == "timeout":
            print("  (terminalen melder ikke tast-slip: batten bevæger sig i ryk. "
                  "Brug en terminal med kitty-protokol, fx iTerm2, eller evdev på Linux.)")
        if not keys.active():
            print("  ingen tastaturinput tilgængeligt (stdin er ikke en terminal). Brug --demo.")

    try:
        with connect(f"ws://{args.host}/ws") as ws:
            welcome = json.loads(ws.recv())
            check_welcome(welcome)
            geo = Geometry.from_welcome(welcome)
            fps = welcome["display"]["fps"]
            ws.send(json.dumps({"type": "hello", "name": "Cirkeltennis"}))
            try:
                game = Game(geo, settings)
            except ValueError as exc:
                raise SystemExit(f"Fejl i indstillinger: {exc}")
            print(f"Forbundet: {geo.width}x{geo.height} @ {fps} fps. "
                  + ("Demo-tilstand." if args.demo else "P1: w/z, P2: i/m, mellemrum = start, q = afslut."))
            audio_on = welcome.get("audio", {}).get("enabled", False)
            print("Lyd: sendes til display-serveren." if audio_on
                  else "Lyd: display-serveren har lyd slået fra - ingen lyd afspilles.")

            for raw in ws:
                msg = json.loads(raw)
                if msg["type"] == "error":
                    print("server error:", msg["message"])
                    continue
                if msg["type"] == "replaced":
                    print("Et andet spil overtog displayet.")
                    break
                if msg["type"] != "tick":
                    continue
                if keys:
                    keys.poll()
                    if keys.quit:
                        break
                if keys and keys.start_pressed:
                    keys.start_pressed = False
                    game.start_game()
                if args.demo and game.phase in ("waiting", "gameover") and msg["frame"] % 80 == 0:
                    game.start_game()          # demo spiller selv videre
                controls = bot_controls(game) if args.demo else keys.controls()
                for ev in game.update(1.0 / fps, controls):
                    if audio_on and ev in TONES:
                        ws.send(json.dumps({"type": "tone", **TONES[ev]}))
                ws.send(render(game, msg["frame"]))
    except KeyboardInterrupt:
        pass
    finally:
        if keys:
            keys.stop()


if __name__ == "__main__":
    main()
