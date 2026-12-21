"""Real te4.org vault pages used by the golden accuracy tests.

The checked-in HTML under ``fixtures/vault/golden`` is fetched from the URLs
below.  ``test_vault_golden`` scrapes its own expected display values from
those same pages, so a parser regression fails without a live network request.

Refresh with::

    python3 backend/tools/refresh_vault_goldens.py
"""

from __future__ import annotations

from pathlib import Path

GOLDEN_DIR = Path(__file__).resolve().parent / "fixtures" / "vault" / "golden"

# (fixture stem, canonical te4.org URL).  Keep the page in sync with the URL.
GOLDENS: tuple[tuple[str, str], ...] = (
    (
        "debuffy-doomelf-wyrmic",
        "https://te4.org/characters/369201/tome/"
        "557d72bc-495b-40d3-99df-549c70d55a15",
    ),
    (
        "arlre-cornac-temporal-warden",
        "https://te4.org/characters/415721/tome/"
        "f14df1a5-d583-4666-9197-95d30b5dbbf1",
    ),
    (
        "erazi-yeek-oozemancer",
        "https://te4.org/characters/385263/tome/"
        "02d2ae1a-5ddf-4f88-be9d-c53b411c9621",
    ),
    (
        "magneto-krog-mindslayer",
        "https://te4.org/characters/218167/tome/"
        "ff55f3f6-157b-4aa5-88dd-535638b5cff3",
    ),
    (
        "dnup-ogre-cultist-of-entropy",
        "https://te4.org/characters/174610/tome/"
        "d1c0a19c-7fd3-4330-a92b-feff63119ee2",
    ),
    (
        "thz-lich-necromancer",
        "https://te4.org/characters/424971/tome/"
        "db2cedb9-4456-4090-912a-1df56702b504",
    ),
    (
        "ye45h-dwarf-anorithil",
        "https://te4.org/characters/365903/tome/"
        "bb9802a3-4f44-4ec7-90b8-0c0f82aa96a4",
    ),
)


def fixture_path(stem: str) -> Path:
    """Return the checked-in HTML path for one golden fixture."""
    return GOLDEN_DIR / f"{stem}.html"
