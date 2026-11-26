import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import TONES

WAVES = {"sine", "square", "triangle", "saw", "noise"}


def test_hit_sound_exists():
    assert "hit" in TONES


def test_all_tones_are_valid_per_display_spec():
    for name, t in TONES.items():
        assert t["wave"] in WAVES, name
        assert 20 <= t["freq"] <= 10000, name
        assert 1 <= t["ms"] <= 5000, name
        assert 0 <= t["volume"] <= 1, name
        if "to_freq" in t:
            assert 20 <= t["to_freq"] <= 10000, name
