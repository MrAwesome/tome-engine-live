#!/usr/bin/env python3
"""Fetch and parse te4.org character vault pages.

The vault page is rendered HTML, not a stable JSON API.  This module extracts
the displayed character sheet and turns the values that are meaningful to the
talent renderer into the ``player`` / ``derived`` shape accepted by
``POST /talents`` and ``POST /talents/{id}``.

Only a tightly constrained te4.org character URL is fetched.  Parsing uses the
standard library HTML parser; page text is never evaluated or interpolated into
anything executable.

The returned :class:`VaultSheet` deliberately keeps the parsed sections so a
later pass can map known talent names/levels to talent IDs without changing the
sheet parser.
"""

from __future__ import annotations

import ipaddress
import json
import math
import re
import socket
import ssl
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from http import HTTPStatus
from pathlib import Path
from typing import Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

MAX_URL_LENGTH = 2048
MAX_HTML_BYTES = 4 * 1024 * 1024
MAX_ABS_NUMBER = 1_000_000_000.0
MAX_WARNINGS = 100
DEFAULT_TIMEOUT = 15.0
TE4_HOST = "te4.org"
USER_AGENT = "tome-engine-live/0.1 (character vault importer)"
TALENT_NAMES_PATH = Path(__file__).with_name("talent_names.json")

_VAULT_PATH_RE = re.compile(
    r"/characters/(?P<user>[1-9][0-9]{0,19})/tome/"
    r"(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/?"
)

_NUMBER_RE = re.compile(
    r"[+-]?\s*(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)

# The primary-stat cells print the current sheet value followed by the raw
# actor stat: ``19 (base 19)``.  Only the parenthesised number is the base.
_BASE_STAT_RE = re.compile(
    r"\(\s*base\s+([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))",
    re.IGNORECASE,
)

# Talent rows use a raw-points cell such as ``0/5`` and a tooltip containing
# ``Effective talent level: 0.0``.  Category rows instead use a bare mastery
# value (``1.30``).
_TALENT_POINTS_RE = re.compile(r"^\s*([+-]?[0-9]+)\s*/\s*[0-9]+\s*$")
_EFFECTIVE_LEVEL_RE = re.compile(
    r"effective\s+talent\s+level\s*[:：]\s*"
    r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))",
    re.IGNORECASE,
)

# Equipped-item physical power is the raw ``combat_dam`` field.  The default
# item description, Better Item Description, and all bundled translations use
# one of these labels.  Match only at the start of a line so prose such as
# "physical power increases with Strength" is not counted.
_PHYSICAL_POWER_LINE_RE = re.compile(
    r"^(?:"
    r"physical\s*power"
    r"|phys\.?\s*(?:pwr|power)"
    r"|物理强度"
    r"|物理強度"
    r"|물리력"
    r"|物理パワー"
    r")\s*[:：]?\s*([+-]?\s*(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))",
    re.IGNORECASE,
)

_SIZE_ALIASES = {
    "tiny": 1,
    "small": 2,
    "medium": 3,
    "big": 4,
    "huge": 5,
    "gargantuan": 6,
    # zh_hans / zh_hant
    "微小": 1,
    "较小": 2,
    "較小": 2,
    "中等": 3,
    "较大": 4,
    "較大": 4,
    "庞大": 5,
    "龐大": 5,
    "巨大": 6,
    # ko_KR
    "작음": 2,
    "보통": 3,
    "큼": 4,
    "매우 큼": 5,
    "거대함": 6,
    # ja_JP
    "小": 2,
    "標準": 3,
    "大": 4,
    "超ド級": 6,
}

_STAT_ALIASES = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "magic": "mag",
    "willpower": "wil",
    "cunning": "cun",
    "luck": "lck",
    # zh_hans / zh_hant
    "力量": "str",
    "敏捷": "dex",
    "体质": "con",
    "體質": "con",
    "魔力": "mag",
    "意志": "wil",
    "灵巧": "cun",
    "靈巧": "cun",
    # ko_KR
    "힘": "str",
    "민첩": "dex",
    "체격": "con",
    "마법": "mag",
    "의지": "wil",
    "교활": "cun",
    # ja_JP
    "腕力": "str",
    "機敏": "dex",
    "耐久": "con",
    "賢さ": "cun",
}

_DAMAGE_ALIASES = {
    "all": "all",
    "physical": "PHYSICAL",
    "arcane": "ARCANE",
    "fire": "FIRE",
    "cold": "COLD",
    "lightning": "LIGHTNING",
    "acid": "ACID",
    "nature": "NATURE",
    "blight": "BLIGHT",
    "light": "LIGHT",
    "darkness": "DARKNESS",
    "mind": "MIND",
    "temporal": "TEMPORAL",
    # zh_hans / zh_hant / ko_KR / ja_JP names seen in vault pages and locales
    "物理": "PHYSICAL",
    "奥术": "ARCANE",
    "奧術": "ARCANE",
    "火焰": "FIRE",
    "寒冷": "COLD",
    "闪电": "LIGHTNING",
    "閃電": "LIGHTNING",
    "闪电术": "LIGHTNING",
    "閃電術": "LIGHTNING",
    "酸性": "ACID",
    "自然": "NATURE",
    "枯萎": "BLIGHT",
    "光系": "LIGHT",
    "光明": "LIGHT",
    "光": "LIGHT",
    "暗影": "DARKNESS",
    "黑暗": "DARKNESS",
    "暗黒": "DARKNESS",
    "暗黒生成": "DARKNESS",
    "精神": "MIND",
    "酸": "ACID",
    "冷気": "COLD",
    "腐敗": "BLIGHT",
    "電撃": "LIGHTNING",
    "火炎": "FIRE",
    "神秘": "ARCANE",
    # ru_RU labels seen on real vault sheets; the section headings stay English
    "тьма": "DARKNESS",
    "мор": "BLIGHT",
    "кислота": "ACID",
    "физический": "PHYSICAL",
    "природа": "NATURE",
    "молнии": "LIGHTNING",
    "разум": "MIND",
    "огонь": "FIRE",
    "свет": "LIGHT",
    "холод": "COLD",
    "время": "TEMPORAL",
    "мистика": "ARCANE",
    "时空": "TEMPORAL",
    "時空": "TEMPORAL",
    "所有": "all",
    "全": "all",
    "물리": "PHYSICAL",
    "자연": "NATURE",
    "전기": "LIGHTNING",
    "번개": "LIGHTNING",
    "황폐": "BLIGHT",
    "시간": "TEMPORAL",
    "산성": "ACID",
    "냉기": "COLD",
    "불": "FIRE",
    "화염": "FIRE",
    "빛": "LIGHT",
    "정신": "MIND",
    "비전": "ARCANE",
    "어둠": "DARKNESS",
    "すべて": "all",
    "全て": "all",
    "모든": "all",
}

_RESOURCE_ALIASES = {
    "life": "life",
    "mana": "mana",
    "stamina": "stamina",
    "equilibrium": "equilibrium",
    "vim": "vim",
    "positive": "positive",
    "positive energy": "positive",
    "negative": "negative",
    "negative energy": "negative",
    "hate": "hate",
    "paradox": "paradox",
    "psi": "psi",
    "feedback": "feedback",
    "insanity": "insanity",
    "steam": "steam",
    "soul": "soul",
    "souls": "soul",
    "air": "air",
    "fortress energy": "fortress_energy",
    "healing factor": "healing_factor",
    "regeneration": "life_regen",
    "life regen": "life_regen",
    # zh_hans / zh_hant
    "生命": "life",
    "生命值": "life",
    "法力值": "mana",
    "体力值": "stamina",
    "體力值": "stamina",
    "失衡值": "equilibrium",
    "活力值": "vim",
    "正能量": "positive",
    "负能量": "negative",
    "負能量": "negative",
    "仇恨值": "hate",
    "紊乱值": "paradox",
    "紊亂值": "paradox",
    "灵能值": "psi",
    "靈能值": "psi",
    "反馈值": "feedback",
    "反饋值": "feedback",
    "疯狂值": "insanity",
    "瘋狂值": "insanity",
    "蒸汽": "steam",
    "灵魂": "soul",
    "靈魂": "soul",
    "空气量": "air",
    "空氣量": "air",
    "堡垒能量": "fortress_energy",
    "堡壘能量": "fortress_energy",
    # ko_KR
    "생명력": "life",
    "마나": "mana",
    "기력": "stamina",
    "평정": "equilibrium",
    "원기": "vim",
    "증오": "hate",
    "괴리": "paradox",
    "염력": "psi",
    "반작용": "feedback",
    "광기": "insanity",
    "증기": "steam",
    "호흡": "air",
    "요새의 에너지": "fortress_energy",
    # ja_JP
    "マナ": "mana",
    "スタミナ": "stamina",
    "調和値": "equilibrium",
    "精気": "vim",
    "憎悪": "hate",
    "逆説値": "paradox",
    "ｐｓｉ": "psi",
    "フィードバック": "feedback",
    "狂気度": "insanity",
    "蒸気": "steam",
    "酸素": "air",
    "城塞エネルギー": "fortress_energy",
}

_SPEED_FIELDS = {
    "mental": "combat_mindspeed",
    "attack": "combat_physspeed",
    "movement": "movement_speed",
    "spell": "combat_spellspeed",
    "global": "global_speed",
}

_VISION_FIELDS = {
    "sight": "sight",
    "lite": "lite",
    "infravision": "infravision",
    "see stealth": "see_stealth",
    "see invisible": "see_invisible",
    "stealth": "stealth",
    "esp range": "esp_range",
}

# Fields that are final accessor values in the talent API.  They belong in
# ``derived``; putting them in the raw player table would change engine
# formulas for other values.
_DERIVED_SCALARS = {
    "Physical Power": "physicalpower",
    "Spellpower": "spellpower",
    "Mindpower": "mindpower",
    "Steampower": "steampower",
    "Accuracy": "attack",
    "Ranged Accuracy": "attack_ranged",
    "Defense": "defense",
    "Ranged Defense": "ranged_defense",
    "Fatigue": "fatigue",
    "Physical Save": "physical_save",
    "Spell Save": "spell_save",
    "Mental Save": "mental_save",
}

_BASE_NUMBER_FIELDS = {
    "defense": "defense",
    "ranged defense": "ranged_defense",
    "fatigue": "fatigue",
    "physical save": "physical_save",
    "spell save": "spell_save",
    "mental save": "mental_save",
}

_DESCRIPTOR_FIELDS = {
    "campaign": "world",
    "race": "subrace",
    "class": "subclass",
    "sex": "sex",
}

# ``game/modules/tome/data/birth/races/undead.lua`` defines the Ghoul,
# Skeleton and Lich subraces below the top-level Undead race.  The vault sheet
# displays the subrace in its Race row, so this is a name-based best effort.
_UNDEAD_SUBRACES = frozenset({"ghoul", "skeleton", "lich"})

# The page title is ``<name> the level <N> <race> <class> by <user>``.  The
# title container's user link is skipped while parsing, leaving a trailing
# ``by`` that this expression removes.
_RAW_LABEL_BY_RE = re.compile(r"\s+by\s*$", re.IGNORECASE)
_RAW_LABEL_NAME_RE = re.compile(
    r"^(?P<name>.+?)\s+the\s+level\s+[0-9]+\b",
    re.IGNORECASE,
)
_TITLE_ELEMENT_RE = re.compile(
    r"<title[^>]*>(?P<title>.*?)</title>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _raw_label_from_title(
    title: str, *, strip_author: bool = False
) -> tuple[str | None, str | None]:
    """Return ``(name, raw_label)`` from a page title or title heading."""
    value = _display_name(_TAG_RE.sub(" ", title))
    # A browser ``<title>`` appends the site name after a pipe.
    value = value.split("|", 1)[0].strip()
    if strip_author:
        # The full ``<title>`` has ``by <user>``; the title-container heading
        # has only a trailing ``by`` because its user link was skipped.
        value = re.sub(r"\s+by\s+.*$", "", value, flags=re.IGNORECASE).strip()
    raw_label = _RAW_LABEL_BY_RE.sub("", value)
    if not raw_label:
        return None, None
    match = _RAW_LABEL_NAME_RE.match(raw_label)
    name = match.group("name").strip() if match else raw_label
    return (name or None), raw_label


_VAULT_ERROR_CODES = {
    HTTPStatus.BAD_REQUEST: "invalid_vault_url",
    HTTPStatus.NOT_FOUND: "vault_not_found",
    HTTPStatus.BAD_GATEWAY: "vault_upstream_error",
    HTTPStatus.GATEWAY_TIMEOUT: "timeout",
}


class VaultError(ValueError):
    """A vault import error with an HTTP status suitable for the API."""

    def __init__(
        self,
        message: str,
        status: HTTPStatus = HTTPStatus.BAD_REQUEST,
        *,
        code: str | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code or _VAULT_ERROR_CODES.get(status, "vault_error")


@dataclass(frozen=True)
class VaultURL:
    user_id: str
    character_id: str
    url: str


@dataclass(frozen=True)
class Cell:
    text: str
    links: tuple[str, ...] = ()
    lines: tuple[str, ...] = ()
    # Plain text of ``li`` elements outside a tooltip body, in document order.
    # Vault talent rows put the display name here, after the tooltip div.
    items: tuple[str, ...] = ()


@dataclass
class VaultSheet:
    url: str
    player: dict = field(default_factory=dict)
    derived: dict = field(default_factory=dict)
    descriptor: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    addons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Retained for the second pass: heading -> rows -> cells.
    sections: list[tuple[str, list[list[Cell]]]] = field(default_factory=list, repr=False)
    talents: list[dict] = field(default_factory=list)
    talent_categories: list[dict] = field(default_factory=list)
    # Parsed display metadata and the canonical CharacterDoc ``base`` seed.
    name: str | None = None
    raw_label: str | None = None
    undead: bool | None = None
    antimagic_adept: bool | None = None
    base: dict = field(default_factory=dict)
    # Local image paths from ``div.chardoll``, back-to-front.
    icon_layers: list[str] = field(default_factory=list)

    def to_talent_request(self) -> dict:
        """Return the part of a talent request this parser can populate."""
        return {"player": self.player, "derived": self.derived}

    def character_fields(self) -> dict:
        """Return the enriched ``/vault`` character fields that are known."""
        fields = {
            "name": self.name,
            "raw_label": self.raw_label,
            "undead": self.undead,
            "antimagic_adept": self.antimagic_adept,
        }
        return {key: value for key, value in fields.items() if value is not None}

    def to_response(self) -> dict:
        """Build the complete ``/vault`` response for this sheet."""
        descriptor = self.descriptor
        metadata = self.metadata
        character = {
            "level": self.player.get("level"),
            "size_category": self.player.get("size_category"),
            "race": descriptor.get("subrace"),
            "class": descriptor.get("subclass"),
            "campaign": descriptor.get("world"),
            "difficulty": descriptor.get("difficulty"),
            "permadeath": descriptor.get("permadeath"),
            "sex": descriptor.get("sex"),
            "game": metadata.get("game"),
            "game_version": metadata.get("game_version"),
            "mode": metadata.get("mode"),
        }
        character = {key: value for key, value in character.items() if value is not None}
        character.update(self.character_fields())
        return {
            "url": self.url,
            "character": character,
            "addons": self.addons,
            "player": self.player,
            "derived": self.derived,
            "base": self.base,
            "talents": self.talents,
            "talent_categories": self.talent_categories,
            "icon_layers": self.icon_layers,
            "warnings": self.warnings,
        }


def parse_vault_url(raw: object) -> VaultURL:
    """Validate and canonicalise a te4.org character vault URL."""
    if not isinstance(raw, str):
        raise VaultError("url must be a string")
    value = raw.strip()
    if not value:
        raise VaultError("url must not be empty")
    if len(value) > MAX_URL_LENGTH:
        raise VaultError(f"url must be at most {MAX_URL_LENGTH} characters")

    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise VaultError("url is not valid") from exc

    if parts.scheme.lower() != "https":
        raise VaultError("url must use https")
    if parts.username is not None or parts.password is not None:
        raise VaultError("url must not contain credentials")
    try:
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise VaultError("url has an invalid host or port") from exc
    if host is None or host.casefold() != TE4_HOST:
        raise VaultError(f"url must point at {TE4_HOST}")
    if port not in (None, 443):
        raise VaultError("url must not use a non-default port")
    if parts.query or parts.fragment:
        raise VaultError("url must not contain a query string or fragment")
    if "%" in parts.path:
        raise VaultError("url path must not contain percent-encoded characters")

    match = _VAULT_PATH_RE.fullmatch(parts.path)
    if not match:
        raise VaultError(
            "url must look like "
            "https://te4.org/characters/<user>/tome/<character-uuid>"
        )

    user_id = match.group("user")
    character_id = match.group("uuid").lower()
    return VaultURL(
        user_id=user_id,
        character_id=character_id,
        url=f"https://{TE4_HOST}/characters/{user_id}/tome/{character_id}",
    )


def _ensure_public_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise VaultError(f"could not resolve {host}: {exc}", HTTPStatus.BAD_GATEWAY) from exc
    if not infos:
        raise VaultError(f"could not resolve {host}", HTTPStatus.BAD_GATEWAY)

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        try:
            address = ipaddress.ip_address(sockaddr[0].split("%", 1)[0])
        except ValueError:
            continue
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise VaultError(
                f"refusing to fetch a non-public address for {host}",
                HTTPStatus.BAD_GATEWAY,
            )


class _SafeRedirectHandler(HTTPRedirectHandler):
    max_redirections = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        target = parse_vault_url(newurl)
        _ensure_public_host(TE4_HOST)
        return super().redirect_request(req, fp, code, msg, headers, target.url)


def fetch_vault_html(
    vault: VaultURL,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_HTML_BYTES,
) -> str:
    """Fetch a validated vault page with size, time and redirect limits."""
    _ensure_public_host(TE4_HOST)
    request = Request(
        vault.url,
        headers={
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Encoding": "identity",
            "User-Agent": USER_AGENT,
        },
    )
    opener = build_opener(
        _SafeRedirectHandler(),
        HTTPSHandler(context=ssl.create_default_context()),
    )

    try:
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", HTTPStatus.OK)
            if status != HTTPStatus.OK:
                raise VaultError(
                    f"te4.org returned HTTP {status}",
                    HTTPStatus.BAD_GATEWAY,
                )
            content_type = response.headers.get_content_type()
            if content_type and content_type not in (
                "text/html",
                "application/xhtml+xml",
            ):
                raise VaultError(
                    f"te4.org returned unexpected content type {content_type}",
                    HTTPStatus.BAD_GATEWAY,
                )

            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise VaultError(
                        f"vault page is larger than {max_bytes} bytes",
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    )
                chunks.append(chunk)

            charset = response.headers.get_content_charset() or "utf-8"
    except HTTPError as exc:
        status = HTTPStatus.NOT_FOUND if exc.code == 404 else HTTPStatus.BAD_GATEWAY
        raise VaultError(f"te4.org returned HTTP {exc.code}", status) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise VaultError("timed out fetching the vault page", HTTPStatus.GATEWAY_TIMEOUT) from exc
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise VaultError(
                "timed out fetching the vault page",
                HTTPStatus.GATEWAY_TIMEOUT,
            ) from exc
        raise VaultError(
            f"could not fetch the vault page: {exc.reason}",
            HTTPStatus.BAD_GATEWAY,
        ) from exc

    if not chunks:
        raise VaultError("te4.org returned an empty page", HTTPStatus.BAD_GATEWAY)
    data = b"".join(chunks)
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _text(parts: Iterable[str]) -> str:
    return " ".join("".join(parts).split())


def _lines(parts: Iterable[str]) -> tuple[str, ...]:
    return tuple(
        line
        for line in (_text([chunk]) for chunk in "".join(parts).splitlines())
        if line
    )


def _label(text: str) -> str:
    return _text([unicodedata.normalize("NFKC", text)]).casefold()


def _display_name(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


@lru_cache(maxsize=1)
def _talent_name_index() -> dict[str, tuple[str, ...]]:
    """Map normalized English talent names to their candidate IDs.

    The generated map is only an index; a missing or invalid file must not make
    vault imports fail.  Unresolved names simply produce ``id: null`` and
    ``ids: []``.
    """
    try:
        with TALENT_NAMES_PATH.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    names = data.get("names")
    english = names.get("en") if isinstance(names, dict) else None
    if not isinstance(english, dict):
        return {}
    index: dict[str, tuple[str, ...]] = {}
    for name, ids in english.items():
        if not isinstance(name, str) or not isinstance(ids, list):
            continue
        candidates = tuple(
            talent_id for talent_id in ids if isinstance(talent_id, str) and talent_id
        )
        if candidates:
            index[_label(name)] = candidates
    return index


def _physical_power_value(line: str) -> int | float | None:
    match = _PHYSICAL_POWER_LINE_RE.match(unicodedata.normalize("NFKC", line).strip())
    return _number(match.group(1)) if match else None


def _equipment_physical_power(
    sections: Iterable[tuple[str, list[list[Cell]]]],
) -> int | float:
    total: int | float = 0
    for heading, rows in sections:
        if not heading.casefold().startswith("equipment"):
            continue
        for row in rows:
            if len(row) < 2:
                continue
            cell = row[1]
            for line in cell.lines or ((cell.text,) if cell.text else ()):
                value = _physical_power_value(line)
                if value is not None:
                    total += value
    return total


def _rescale_combat_stats(value: float) -> int:
    """Python port of ToME's ``Combat:rescaleCombatStats`` for display values."""
    x = max(0.0, float(value))
    result = x
    interval = 20
    step = 1
    shift = 1 + step
    tier = interval
    base = interval
    while True:
        next_result = tier + (x - base) / shift
        if next_result < result:
            result = next_result
            base = base + interval * shift
            tier = tier + interval
            shift = shift + step
        else:
            return math.floor(result)


def _numbers(text: str) -> list[int | float]:
    out: list[int | float] = []
    for match in _NUMBER_RE.finditer(text):
        token = match.group(0).replace(" ", "")
        try:
            value = float(token) if any(c in token for c in ".eE") else int(token)
        except ValueError:
            continue
        if isinstance(value, float) and not math.isfinite(value):
            continue
        if abs(value) > MAX_ABS_NUMBER:
            continue
        out.append(value)
    return out


def _number(text: str) -> int | float | None:
    values = _numbers(text)
    return values[0] if values else None


def _size_category(text: str) -> int | None:
    key = _label(text)
    if key in _SIZE_ALIASES:
        return _SIZE_ALIASES[key]
    number = _number(text)
    if isinstance(number, int) and 1 <= number <= 6:
        return number
    return None


def _damage_key(text: str) -> str | None:
    return _DAMAGE_ALIASES.get(_label(text))


def _local_image_path(raw: str) -> str | None:
    """Return a vetted local ``/images/...`` path for a doll layer."""
    value = raw.strip()
    if not value:
        return None
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        if parts.hostname is None or parts.hostname.casefold() != TE4_HOST:
            return None
        if parts.scheme.casefold() not in ("http", "https"):
            return None
    path = parts.path
    decoded = unquote(path)
    if not decoded.startswith("/images/"):
        return None
    if any(segment in (".", "..") for segment in decoded.split("/")):
        return None
    return path


class _SheetParser(HTMLParser):
    """Extract the ``div.charsheet`` heading/table pairs from a vault page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[tuple[str, list[list[Cell]]]] = []
        self._heading_parts: list[str] | None = None
        self._heading = ""
        self._table_rows: list[list[Cell]] | None = None
        self._row: list[Cell] | None = None
        self._cell_parts: list[str] | None = None
        self._cell_links: list[str] = []
        self._cell_items: list[str] = []
        self._link_parts: list[str] | None = None
        self._link_href = ""
        self._link_classes = ""
        self._item_parts: list[str] | None = None
        self._item_div_stack: list[bool] = []
        self._item_tooltip_depth = 0
        self._table_depth = 0
        self.title = ""
        self._title_parts: list[str] | None = None
        self._title_depth = 0
        self._title_link_depth = 0
        self.icon_layers: list[str] = []
        self._chardoll_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        tag = tag.casefold()
        attr_map = {key.casefold(): (value or "") for key, value in attrs}

        if self._title_parts is not None:
            if tag == "div":
                self._title_depth += 1
            elif tag == "a":
                self._title_link_depth += 1
        elif tag == "div" and attr_map.get("id") == "title-container":
            self._title_parts = []
            self._title_depth = 1
            self._title_link_depth = 0

        if tag == "div":
            classes = attr_map.get("class", "").split()
            if self._chardoll_depth:
                self._chardoll_depth += 1
            elif "chardoll" in classes:
                self._chardoll_depth = 1
            if "charsheet" in classes:
                self._heading = ""
                self._heading_parts = None
                self._table_depth = 0

        if tag == "img" and self._chardoll_depth:
            layer = _local_image_path(attr_map.get("src", ""))
            if layer is not None:
                self.icon_layers.append(layer)

        if tag == "h4":
            self._heading_parts = []
        elif tag == "table":
            self._table_depth += 1
            if self._table_depth == 1 and self._heading and self._table_rows is None:
                self._table_rows = []
        elif self._table_depth == 1 and self._table_rows is not None:
            if tag == "tr":
                self._row = []
            elif tag == "td" and self._row is not None:
                self._cell_parts = []
                self._cell_links = []
                self._cell_items = []
                self._item_parts = None
                self._item_div_stack = []
                self._item_tooltip_depth = 0
            elif tag == "li" and self._cell_parts is not None:
                self._item_parts = []
                self._item_div_stack = []
                self._item_tooltip_depth = 0
            elif (
                tag == "div"
                and self._item_parts is not None
            ):
                classes = attr_map.get("class", "").split()
                inside_tooltip = (
                    self._item_tooltip_depth > 0 or "qtip-tooltip" in classes
                )
                self._item_div_stack.append(inside_tooltip)
                if inside_tooltip:
                    self._item_tooltip_depth += 1
            elif tag == "a" and self._cell_parts is not None:
                self._link_parts = []
                self._link_href = attr_map.get("href", "")
                self._link_classes = attr_map.get("class", "")
            elif tag == "br" and self._cell_parts is not None:
                self._cell_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if self._title_parts is not None:
            if tag == "a":
                self._title_link_depth = max(0, self._title_link_depth - 1)
            elif tag == "div":
                self._title_depth -= 1
                if self._title_depth <= 0:
                    self.title = _text(self._title_parts)
                    self._title_parts = None
                    self._title_depth = 0
                    self._title_link_depth = 0
        if tag == "div" and self._chardoll_depth:
            self._chardoll_depth -= 1
        if tag == "h4" and self._heading_parts is not None:
            self._heading = _text(self._heading_parts)
            self._heading_parts = None
        elif tag == "table":
            if self._table_depth == 1 and self._table_rows is not None:
                if self._heading:
                    self.sections.append((self._heading, self._table_rows))
                self._table_rows = None
                self._heading = ""
            self._table_depth = max(0, self._table_depth - 1)
        elif self._table_depth == 1 and self._table_rows is not None:
            if tag == "li" and self._item_parts is not None:
                item = _text(self._item_parts)
                if item:
                    self._cell_items.append(item)
                self._item_parts = None
                self._item_div_stack = []
                self._item_tooltip_depth = 0
            elif tag == "div" and self._item_div_stack:
                inside_tooltip = self._item_div_stack.pop()
                if inside_tooltip:
                    self._item_tooltip_depth = max(
                        0, self._item_tooltip_depth - 1
                    )
            elif tag == "a" and self._link_parts is not None:
                link = _text(self._link_parts)
                classes = self._link_classes.split()
                href = self._link_href
                # The Addons cell contains full addon descriptions with links
                # inside them.  Keep only the addon-name links themselves.
                is_addon_link = (
                    "bb-url" not in classes
                    and (
                        href.startswith("/games/addons/tome/")
                        or href.startswith("/dlc/")
                        or href == "/donate"
                    )
                )
                if link and is_addon_link:
                    self._cell_links.append(link)
                self._link_parts = None
                self._link_href = ""
                self._link_classes = ""
            elif tag == "td" and self._cell_parts is not None:
                if self._row is not None:
                    self._row.append(
                        Cell(
                            text=_text(self._cell_parts),
                            links=tuple(self._cell_links),
                            lines=_lines(self._cell_parts),
                            items=tuple(self._cell_items),
                        )
                    )
                self._cell_parts = None
                self._cell_links = []
                self._cell_items = []
            elif tag == "tr" and self._row is not None:
                if self._row:
                    self._table_rows.append(self._row)
                self._row = None
                self._item_parts = None
                self._item_div_stack = []
                self._item_tooltip_depth = 0

    def handle_data(self, data: str) -> None:
        if self._title_parts is not None and self._title_link_depth == 0:
            self._title_parts.append(data)
        if self._heading_parts is not None:
            self._heading_parts.append(data)
        if self._cell_parts is not None:
            self._cell_parts.append(data)
        if self._link_parts is not None:
            self._link_parts.append(data)
        if self._item_parts is not None and self._item_tooltip_depth == 0:
            self._item_parts.append(data)


def _rows(
    sections: Iterable[tuple[str, list[list[Cell]]]],
    prefix: str,
) -> Iterable[list[Cell]]:
    prefix = prefix.casefold()
    for heading, rows in sections:
        if heading.casefold().startswith(prefix):
            yield from rows


def _cell_text(row: list[Cell], index: int) -> str:
    return row[index].text if index < len(row) else ""


def _talent_section_source(section: str) -> str | None:
    key = _label(section)
    if "class" in key:
        return "class"
    if "generic" in key:
        return "generic"
    return None


def _is_talent_section(heading: str) -> bool:
    return "talent" in _label(heading)


def _talent_name_from_cell(cell: Cell) -> str | None:
    if cell.items:
        name = _display_name(cell.items[0])
        return name or None
    text = _display_name(cell.text)
    if not text:
        return None
    # Without a parsed list item, tooltip prose cannot be distinguished from
    # the display name.  Treat such rows as malformed instead of guessing.
    label = _label(text)
    if "effective talent level" in label or "description:" in label:
        return None
    return text


def _effective_talent_level(cell: Cell) -> float | None:
    match = _EFFECTIVE_LEVEL_RE.search(unicodedata.normalize("NFKC", cell.text))
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _extract_talents(
    sections: Iterable[tuple[str, list[list[Cell]]]],
    warn: Callable[[str], None],
) -> tuple[list[dict], list[dict]]:
    """Extract talent rows and their category/mastery context."""
    name_index = _talent_name_index()
    talents: list[dict] = []
    categories: list[dict] = []

    for heading, rows in sections:
        if not _is_talent_section(heading):
            continue
        section = heading
        source = _talent_section_source(heading)
        category: str | None = None
        category_entry: dict | None = None
        mastery: int | float | None = None

        for row in rows:
            if not row:
                continue
            cell = row[0]
            points_text = _cell_text(row, 1)
            points = _TALENT_POINTS_RE.match(points_text)
            items = cell.items

            # Category rows have no list item and a bare mastery value.
            if not items and points is None:
                category_name = _display_name(cell.text)
                category_mastery = _number(points_text)
                if category_name and category_mastery is not None:
                    category = category_name
                    mastery = category_mastery
                    category_entry = {
                        "name": category,
                        "known": True,
                        "section": section,
                        "source": source,
                        "mastery": mastery,
                        "talents": [],
                    }
                    categories.append(category_entry)
                elif category_name or points_text:
                    warn(
                        "ignored malformed talent category row in "
                        f"{section!r}: {cell.text!r}"
                    )
                continue

            name = _talent_name_from_cell(cell)
            if name is None:
                warn(f"skipped malformed talent row in {section!r}: {cell.text!r}")
                continue

            raw_level: int | None = None
            if points is not None:
                raw_level = int(points.group(1))
            else:
                warn(f"could not read talent level for {name!r}")

            candidate_ids = sorted(name_index.get(_label(name), ()))
            talent_id = candidate_ids[0] if len(candidate_ids) == 1 else None
            talents.append(
                {
                    "name": name,
                    "id": talent_id,
                    "ids": candidate_ids,
                    "category": category,
                    "section": section,
                    "source": source,
                    "raw_level": raw_level,
                    "effective_level": _effective_talent_level(cell),
                    "mastery": mastery,
                }
            )
            if category_entry is not None:
                category_entry["talents"].append(
                    {
                        "name": name,
                        "id": talent_id,
                        "raw_level": raw_level,
                        "effective_level": _effective_talent_level(cell),
                    }
                )

    return talents, categories


def _has_antimagic_adept(talents: Iterable[dict]) -> bool:
    """Best-effort check for the quest-granted Antimagic Adept passive."""
    for talent in talents:
        if talent.get("id") == "T_ANTIMAGIC_ADEPT":
            return True
        name = talent.get("name")
        if isinstance(name, str) and _label(name) == _label("Antimagic Adept"):
            return True
    return False


def _base_fields(
    talents: Iterable[dict],
    categories: Iterable[dict],
    stats: dict | None = None,
    base_stats: dict | None = None,
    healing_factor: int | float | None = None,
) -> dict:
    """Build the imported CharacterDoc ``base`` seed from parsed vault rows.

    Vault data is lossy: equipment and training are already folded into the
    displayed stats and are not re-imported as separate item state.  Mastery is
    copied verbatim; the builder must not recompute or correct it.  ``base_stats``
    keeps the sheet's parenthesised ``(base N)`` values for display; ``stats``
    stays the imported current-stat anchor used by the snapshot replay.  Healing
    factor is a raw actor field used by regeneration and healing talents, so it
    belongs in ``base`` rather than the derived display anchor.
    """
    talents_base: dict[str, int | float] = {}
    for talent in talents:
        talent_id = talent.get("id")
        raw_level = talent.get("raw_level")
        if not isinstance(talent_id, str) or not talent_id:
            continue
        if not isinstance(raw_level, (int, float)) or raw_level <= 0:
            continue
        talents_base[talent_id] = raw_level

    categories_base: dict[str, dict] = {}
    for category in categories:
        name = category.get("name")
        if not isinstance(name, str) or not name:
            continue
        categories_base[name] = {
            "known": bool(category.get("known", True)),
            "mastery": category.get("mastery"),
        }

    result = {
        "stats": dict(stats or {}),
        "base_stats": dict(base_stats or {}),
        "inc_stats": {},
        "talents": talents_base,
        "talents_types": categories_base,
        "permanent_items": [],
    }
    if isinstance(healing_factor, (int, float)) and not isinstance(
        healing_factor, bool
    ):
        result["healing_factor"] = healing_factor
    return result


def parse_vault_html(html_text: str, *, url: str = "") -> VaultSheet:
    """Parse a te4.org vault page into a :class:`VaultSheet`."""
    if not isinstance(html_text, str):
        raise VaultError("vault page must be text", HTTPStatus.BAD_GATEWAY)
    if len(html_text.encode("utf-8", errors="replace")) > MAX_HTML_BYTES:
        raise VaultError(
            f"vault page is larger than {MAX_HTML_BYTES} bytes",
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    parser = _SheetParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:  # HTMLParser is tolerant, but fail closed if not.
        raise VaultError("could not parse the vault page", HTTPStatus.BAD_GATEWAY) from exc

    sections = parser.sections
    if not sections:
        raise VaultError(
            "vault page did not contain a character sheet",
            HTTPStatus.BAD_GATEWAY,
        )

    title_text = parser.title
    if not title_text:
        match = _TITLE_ELEMENT_RE.search(html_text)
        if match:
            title_text = match.group("title")
    name, raw_label = (
        _raw_label_from_title(title_text, strip_author=True)
        if title_text
        else (None, None)
    )

    player: dict = {}
    derived: dict = {}
    descriptor: dict = {}
    metadata: dict = {"source_url": url} if url else {}
    warnings: list[str] = []
    warning_set: set[str] = set()

    def warn(message: str) -> None:
        if len(warnings) >= MAX_WARNINGS or message in warning_set:
            return
        warning_set.add(message)
        warnings.append(message)

    def set_derived(key: str, value) -> None:
        if value is not None:
            derived[key] = value

    def set_damage(table: str, kind: str, value) -> None:
        if value is None:
            return
        player.setdefault(table, {})[kind] = value

    def set_derived_damage(table: str, kind: str, value) -> None:
        if value is None:
            return
        derived.setdefault(table, {})[kind] = value

    # Character table -----------------------------------------------------
    addons: list[str] = []
    for row in _rows(sections, "character"):
        if not row:
            continue
        label = _label(row[0].text)
        cell = row[1] if len(row) > 1 else Cell("")
        value = cell.text
        if label == "game":
            metadata["game"] = value
            version = re.search(r"\b\d+\.\d+(?:\.\d+)?\b", value)
            if version:
                metadata["game_version"] = version.group(0)
        elif label == "addons":
            for link in cell.links:
                if link not in addons:
                    addons.append(link)
        elif label in _DESCRIPTOR_FIELDS:
            if value:
                descriptor[_DESCRIPTOR_FIELDS[label]] = value
        elif label == "mode":
            metadata["mode"] = value
            bits = value.split(None, 1)
            if bits:
                descriptor["difficulty"] = bits[0]
            if len(bits) > 1:
                descriptor["permadeath"] = bits[1]
        elif label == "level / exp":
            level = _number(value)
            if level is not None:
                player["level"] = int(level)
            else:
                warn("could not read character level")
        elif label == "size":
            size = _size_category(value)
            if size is not None:
                player["size_category"] = size
            else:
                warn(f"unknown size category: {value!r}")
        elif label == "antimagic":
            if "follower" in value.casefold():
                player["forbid_arcane"] = True

    if descriptor:
        player["descriptor"] = descriptor

    # Primary stats -------------------------------------------------------
    stats: dict = {}
    base_stats: dict = {}
    for row in _rows(sections, "primary stats"):
        if not row:
            continue
        key = _STAT_ALIASES.get(_label(row[0].text))
        if key is None:
            warn(f"ignored unknown stat: {row[0].text!r}")
            continue
        text = _cell_text(row, 1)
        values = _numbers(text)
        if not values:
            warn(f"could not read stat {row[0].text!r}")
            continue
        # Vault stats arrive as raw ``getStr()``-style floats.  Curse power
        # (Dark Gifts) and a few multiplicative talents make the underlying
        # values genuinely fractional, but the game prints them with ``%d``,
        # so display and import them truncated to match the in-game sheet.
        stats[key] = int(values[0])
        base_match = _BASE_STAT_RE.search(text)
        if base_match is not None:
            try:
                base_stats[key] = int(float(base_match.group(1)))
            except ValueError:
                pass
    if stats:
        player["stats"] = stats

    # Equipment -----------------------------------------------------------
    # Only physical power is imported.  The sheet already includes equipment
    # stat bonuses in its effective stats, but physical power needs the raw
    # ``combat_dam`` contribution from equipped items.  Training/talent
    # physical-power bonuses are intentionally left for the later talent pass.
    equipment_power = _equipment_physical_power(sections)
    metadata["equipment_physical_power"] = equipment_power
    if equipment_power:
        player["combat_dam"] = equipment_power
    strength = stats.get("str")
    if strength is not None:
        derived["physicalpower"] = _rescale_combat_stats(strength + equipment_power)

    # Resources -----------------------------------------------------------
    for row in _rows(sections, "resources"):
        if not row:
            continue
        key = _RESOURCE_ALIASES.get(_label(row[0].text))
        if key is None:
            warn(f"ignored unknown resource: {row[0].text!r}")
            continue
        values = _numbers(_cell_text(row, 1))
        if not values:
            warn(f"could not read resource {row[0].text!r}")
            continue
        current = values[0]
        player[key] = current
        if key in ("healing_factor", "life_regen"):
            if len(values) > 1:
                warn(f"ignored extra value for {row[0].text!r}")
            continue
        if key != "life":
            derived[key] = current
        if len(values) > 1:
            maximum = values[1]
            player[f"max_{key}"] = maximum
            if key != "life":
                derived[f"max_{key}"] = maximum

    # Speed ---------------------------------------------------------------
    for row in _rows(sections, "speed"):
        if not row:
            continue
        key = _SPEED_FIELDS.get(_label(row[0].text))
        if key is None:
            warn(f"ignored unknown speed: {row[0].text!r}")
            continue
        percent = _number(_cell_text(row, 1))
        if percent is None:
            warn(f"could not read speed {row[0].text!r}")
            continue
        # The vault sheet shows movement/attack/spell/mental as a bonus over
        # normal, but global speed as a percentage of normal (100 = normal).
        value = percent / 100.0 if key == "global_speed" else 1.0 + percent / 100.0
        player[key] = max(0.01, value)

    # Vision --------------------------------------------------------------
    for row in _rows(sections, "vision"):
        if not row:
            continue
        key = _VISION_FIELDS.get(_label(row[0].text))
        if key is None:
            if _label(row[0].text) == "esp kinds":
                continue
            warn(f"ignored unknown vision field: {row[0].text!r}")
            continue
        value = _number(_cell_text(row, 1))
        if value is None:
            warn(f"could not read vision field {row[0].text!r}")
            continue
        player[key] = value

    # Offense -------------------------------------------------------------
    for heading, rows in sections:
        heading_key = heading.casefold()
        if not heading_key.startswith("offense:"):
            continue
        for row in rows:
            if not row:
                continue
            label = _label(row[0].text)
            value = _number(_cell_text(row, 1))
            if value is None:
                continue
            if label == "physical power":
                set_derived("physicalpower", value)
            elif label == "spellpower":
                set_derived("spellpower", value)
            elif label == "mindpower":
                set_derived("mindpower", value)
            elif label == "steampower":
                set_derived("steampower", value)
            elif heading_key.startswith("offense: mainhand"):
                if label == "accuracy":
                    set_derived("attack", value)
                elif label == "crit chance":
                    set_derived("physical_crit", value)
                elif label == "apr":
                    player["combat_apr"] = value
            elif heading_key.startswith("offense: spell"):
                if label == "crit chance":
                    set_derived("spell_crit", value)
            elif heading_key.startswith("offense: mind"):
                if label == "crit chance":
                    set_derived("mind_crit", value)

    # Damage bonus / penetration -----------------------------------------
    for row in _rows(sections, "offense: damage bonus"):
        if not row:
            continue
        kind = _damage_key(row[0].text)
        if kind is None:
            warn(f"ignored unknown damage type: {row[0].text!r}")
            continue
        value = _number(_cell_text(row, 1))
        if value is None:
            warn(f"could not read damage bonus {row[0].text!r}")
            continue
        set_damage("inc_damage", kind, value)
        set_derived_damage("damage_increase", kind, value)

    for row in _rows(sections, "offense: damage penetration"):
        if not row:
            continue
        kind = _damage_key(row[0].text)
        if kind is None:
            warn(f"ignored unknown damage type: {row[0].text!r}")
            continue
        value = _number(_cell_text(row, 1))
        if value is None:
            warn(f"could not read damage penetration {row[0].text!r}")
            continue
        set_damage("resists_pen", kind, value)
        set_derived_damage("resist_pen", kind, value)

    # Defense -------------------------------------------------------------
    for row in _rows(sections, "defense: base"):
        if not row:
            continue
        label = _label(row[0].text)
        values = _numbers(_cell_text(row, 1))
        if not values:
            warn(f"could not read defense field {row[0].text!r}")
            continue
        if label.startswith("armour") and "hardiness" in label:
            set_derived("armor", values[0])
            if len(values) > 1:
                set_derived("armor_hardiness", values[1])
        elif label in _BASE_NUMBER_FIELDS:
            set_derived(_BASE_NUMBER_FIELDS[label], values[0])
        elif label == "armour":
            set_derived("armor", values[0])
        elif label == "armour hardiness":
            set_derived("armor_hardiness", values[0])

    for row in _rows(sections, "defense: resistances"):
        if not row:
            continue
        kind = _damage_key(row[0].text)
        if kind is None:
            warn(f"ignored unknown damage type: {row[0].text!r}")
            continue
        values = _numbers(_cell_text(row, 1))
        if not values:
            warn(f"could not read resistance {row[0].text!r}")
            continue
        set_damage("resists", kind, values[0])
        set_derived_damage("resists", kind, values[0])
        if len(values) > 1:
            set_damage("resists_cap", kind, values[1])

    # Global fallback for fields an addon may display in another section.
    for heading, rows in sections:
        if heading.casefold().startswith(("offense:", "defense:")):
            continue
        for row in rows:
            if not row:
                continue
            label = _label(row[0].text)
            value = _number(_cell_text(row, 1))
            if value is None:
                continue
            for api_label, field_name in _DERIVED_SCALARS.items():
                if label == _label(api_label):
                    derived.setdefault(field_name, value)
                    break

    # Talents are a separate pass over the retained section rows.
    talents, talent_categories = _extract_talents(sections, warn)

    subrace = descriptor.get("subrace")
    undead = (
        str(subrace).casefold() in _UNDEAD_SUBRACES
        if isinstance(subrace, str) and subrace
        else None
    )
    antimagic_adept = _has_antimagic_adept(talents)
    base = _base_fields(
        talents,
        talent_categories,
        player.get("stats"),
        base_stats,
        player.get("healing_factor"),
    )

    # Empty containers are noise in API responses.
    for mapping_name in ("player", "derived"):
        mapping = player if mapping_name == "player" else derived
        for key in [k for k, v in mapping.items() if isinstance(v, dict) and not v]:
            del mapping[key]

    return VaultSheet(
        url=url,
        player=player,
        derived=derived,
        descriptor=descriptor,
        metadata=metadata,
        addons=addons,
        warnings=warnings,
        talents=talents,
        talent_categories=talent_categories,
        sections=sections,
        name=name,
        raw_label=raw_label,
        undead=undead,
        antimagic_adept=antimagic_adept,
        base=base,
        icon_layers=parser.icon_layers,
    )


def load_vault(
    raw_url: object,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_HTML_BYTES,
) -> VaultSheet:
    """Validate, fetch and parse one te4.org character vault entry."""
    vault = parse_vault_url(raw_url)
    html_text = fetch_vault_html(vault, timeout=timeout, max_bytes=max_bytes)
    return parse_vault_html(html_text, url=vault.url)
