"""Hent displayets spec og hold en lokal kopi (spec.md) opdateret.

Falder tilbage på den lokale kopi, hvis serveren ikke kan nås.
"""
import difflib
import urllib.request
from pathlib import Path

SPEC_PATH = Path(__file__).with_name("spec.md")
EXPECTED_PROTOCOL = 1


def sync_spec(host: str, timeout: float = 3.0) -> str:
    """Returnerer specteksten. Opdaterer spec.md og printer en advarsel ved ændringer."""
    local = SPEC_PATH.read_text(encoding="utf-8") if SPEC_PATH.exists() else None
    try:
        with urllib.request.urlopen(f"http://{host}/", timeout=timeout) as resp:
            remote = resp.read().decode("utf-8")
    except Exception as exc:  # netværk, timeout, dekodning ...
        if local is None:
            print(f"[spec] kunne ikke hente spec ({exc}) og ingen lokal kopi findes")
            return ""
        print(f"[spec] kunne ikke hente spec ({exc}) - bruger lokal kopi")
        return local

    if local is None:
        print("[spec] gemte ny lokal kopi: spec.md")
    elif local != remote:
        diff = list(difflib.unified_diff(
            local.splitlines(), remote.splitlines(), "spec.md (lokal)", f"{host} (server)", lineterm="", n=0))
        print(f"[spec] ADVARSEL: spec'en er ændret på serveren ({len(diff)} diff-linjer) - opdaterer spec.md")
        for line in diff[:40]:
            print("   ", line)
    SPEC_PATH.write_text(remote, encoding="utf-8")
    return remote


def check_welcome(welcome: dict) -> None:
    proto = welcome.get("protocol")
    if proto != EXPECTED_PROTOCOL:
        print(f"[spec] ADVARSEL: serveren taler protokol {proto}, spillet er skrevet til {EXPECTED_PROTOCOL}")
