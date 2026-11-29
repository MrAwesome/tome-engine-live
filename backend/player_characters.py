#!/usr/bin/env python3
"""List a te4.org player's recent character vault entries.

te4.org has no public JSON API for a player's characters.  The service follows
the same pages as the website:

1. ``https://te4.org/users/<username>`` for the numeric user id.
2. ``https://te4.org/user/<user-id>/characters`` for the character table.

Only the fixed te4.org host is fetched.  Parsing uses the standard library HTML
parser; page text is never evaluated or interpolated into anything executable.

The listing exposes just enough data to choose a character vault entry:
``character_name``, ``game``, ``last_updated``, ``character_vault_link``,
``is_dead``, and ``is_winner``, plus the parsed ``name``, ``level``, ``race``,
and ``class`` label fields.  The vault parser in :mod:`vault` handles the
entry itself.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from html.parser import HTMLParser
from http import HTTPStatus
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

TE4_HOST = "te4.org"
TE4_BASE = f"https://{TE4_HOST}"
USER_AGENT = "tome-engine-live/0.1 (player character list)"
DEFAULT_TIMEOUT = 15.0
DEFAULT_LIMIT = 10
MAX_LIMIT = 100
MAX_HTML_BYTES = 4 * 1024 * 1024
MAX_PAGES = 10

_USERS_PATH = "/users/"
_USER_PATH = "/user/"
_CHARACTERS_SUFFIX = "/characters"

_PROFILE_LINK_RE = re.compile(
    r"""href\s*=\s*["'](?:https?://te4\.org)?/user/(?P<uid>[1-9][0-9]*)/characters(?:[?#][^"']*)?["']""",
    re.IGNORECASE,
)

_CHARACTER_PATH_RE = re.compile(
    r"/characters/(?P<uid>[1-9][0-9]*)/(?P<game>[^/]+)/"
    r"(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/?"
)

_INVALID_USERNAME_RE = re.compile(r"[\x00-\x1f\x7f/\\?#]")

# te4.org renders each listing label as "<name> the level <N> <race> <class>".
_CHARACTER_LABEL_RE = re.compile(
    r"^(?P<name>.+) the level (?P<level>\d+) (?P<rest>.+)$",
    re.IGNORECASE,
)

# Race names that contain a space, plus the single-word races, so that labels
# like "Kruk Yeti Sun Paladin" split at the race/class boundary instead of
# guessing from the class name.  Ordered longest-first for prefix matching.
_KNOWN_RACES = tuple(
    sorted(
        (
            "Cornac",
            "Higher",
            "Shalore",
            "Thalore",
            "Halfling",
            "Dwarf",
            "Yeek",
            "Ghoul",
            "Skeleton",
            "Ogre",
            "Doomelf",
            "Drem",
            "Kruk Yeti",
            "Runic Golem",
            "Tutorial Human",
            "Whitehoof",
            "Orc",
        ),
        key=lambda race: (-len(race.split()), -len(race)),
    )
)



class CharactersError(ValueError):
    """A character-list error with an HTTP status suitable for the API."""

    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class CharacterEntry:
    character_name: str
    game: str
    last_updated: str
    character_vault_link: str
    is_dead: bool
    is_winner: bool
    name: str | None = None
    level: int | None = None
    race: str | None = None
    character_class: str | None = None

    def to_dict(self) -> dict:
        return {
            "character_name": self.character_name,
            "name": self.name,
            "level": self.level,
            "race": self.race,
            "class": self.character_class,
            "game": self.game,
            "last_updated": self.last_updated,
            "character_vault_link": self.character_vault_link,
            "is_dead": self.is_dead,
            "is_winner": self.is_winner,
        }


@dataclass(frozen=True)
class CharacterList:
    username: str
    user_id: str
    characters: list[CharacterEntry]

    def to_dict(self) -> dict:
        return {
            "username": self.username,
            "user_id": self.user_id,
            "count": len(self.characters),
            "characters": [entry.to_dict() for entry in self.characters],
        }


@dataclass
class _Link:
    href: str = ""
    style: str = ""
    classes: str = ""
    text: str = ""


@dataclass
class _Cell:
    text: str = ""
    style: str = ""
    links: list[_Link] | None = None

    def __post_init__(self) -> None:
        if self.links is None:
            self.links = []


class _ListingParser(HTMLParser):
    """Collect table rows and links from a te4.org character listing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[_Cell]] = []
        self.anchors: list[_Link] = []
        self._row: list[_Cell] | None = None
        self._cell: _Cell | None = None
        self._link: _Link | None = None
        self._link_parts: list[str] = []
        self._cell_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: value or "" for key, value in attrs}
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = _Cell(style=attributes.get("style", ""))
            self._cell_parts = []
        elif tag == "a":
            self._link = _Link(
                href=attributes.get("href", ""),
                style=attributes.get("style", ""),
                classes=attributes.get("class", ""),
            )
            self._link_parts = []
        elif tag == "br" and self._cell is not None:
            self._cell_parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._link is not None:
            self._link_parts.append(data)
        if self._cell is not None:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._link is not None:
            self._link.text = _clean("".join(self._link_parts))
            self.anchors.append(self._link)
            if self._cell is not None:
                assert self._cell.links is not None
                self._cell.links.append(self._link)
            self._link = None
            self._link_parts = []
        elif tag in ("td", "th") and self._cell is not None:
            self._cell.text = _clean("".join(self._cell_parts))
            if self._row is not None:
                self._row.append(self._cell)
            self._cell = None
            self._cell_parts = []
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None


def _clean(text: str) -> str:
    return " ".join(text.split())


def _split_race_class(rest: str) -> tuple[str, str | None]:
    """Split the race/class tail of a listing label at the race boundary."""
    folded = rest.casefold()
    for race in _KNOWN_RACES:
        if folded == race.casefold():
            return rest, None
        prefix = race.casefold() + " "
        if folded.startswith(prefix):
            return rest[: len(race)], rest[len(race) + 1 :]

    # Unknown race: the first word is the race and the remainder the class.
    parts = rest.split(" ", 1)
    if len(parts) == 1:
        return parts[0], None
    return parts[0], parts[1]


def _parse_character_label(
    label: str,
) -> tuple[str | None, int | None, str | None, str | None]:
    """Parse ``<name> the level <N> <race> <class>``; ``None`` where absent."""
    match = _CHARACTER_LABEL_RE.match(label)
    if match is None:
        return None, None, None, None

    name = match.group("name").strip()
    rest = match.group("rest").strip()
    if not name or not rest:
        return (name or None), int(match.group("level")), None, None

    race, character_class = _split_race_class(rest)
    return name, int(match.group("level")), race, character_class


def normalize_username(raw: object) -> str:
    """Validate a te4.org username before it is placed in a URL path."""
    if not isinstance(raw, str):
        raise CharactersError("username must be a string")
    value = raw.strip()
    if not value:
        raise CharactersError("username must not be empty")
    if len(value) > 60:
        raise CharactersError("username must be at most 60 characters")
    if _INVALID_USERNAME_RE.search(value):
        raise CharactersError("username contains invalid characters")
    if value in (".", ".."):
        raise CharactersError("username contains invalid characters")
    return value


def normalize_limit(raw: object) -> int:
    if isinstance(raw, bool):
        raise CharactersError("limit must be an integer")
    if isinstance(raw, float) and not raw.is_integer():
        raise CharactersError("limit must be an integer")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise CharactersError("limit must be an integer") from exc
    if value < 1 or value > MAX_LIMIT:
        raise CharactersError(f"limit must be between 1 and {MAX_LIMIT}")
    return value


def _profile_url(username: str) -> str:
    return f"{TE4_BASE}{_USERS_PATH}{quote(username, safe='')}"


def _characters_url(user_id: str, page: int = 0) -> str:
    url = f"{TE4_BASE}{_USER_PATH}{user_id}{_CHARACTERS_SUFFIX}"
    return f"{url}?page={page}" if page else url


def _validate_te4_url(raw: str) -> str:
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise CharactersError("upstream URL is not valid", HTTPStatus.BAD_GATEWAY) from exc

    if parts.scheme.lower() != "https":
        raise CharactersError("upstream URL must use https", HTTPStatus.BAD_GATEWAY)
    if parts.username is not None or parts.password is not None:
        raise CharactersError(
            "upstream URL must not contain credentials",
            HTTPStatus.BAD_GATEWAY,
        )
    try:
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise CharactersError(
            "upstream URL has an invalid host or port",
            HTTPStatus.BAD_GATEWAY,
        ) from exc
    if host is None or host.casefold() != TE4_HOST:
        raise CharactersError(
            f"upstream URL must point at {TE4_HOST}",
            HTTPStatus.BAD_GATEWAY,
        )
    if port not in (None, 443):
        raise CharactersError(
            "upstream URL must not use a non-default port",
            HTTPStatus.BAD_GATEWAY,
        )
    return raw


def _ensure_public_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise CharactersError(
            f"could not resolve {host}: {exc}",
            HTTPStatus.BAD_GATEWAY,
        ) from exc
    if not infos:
        raise CharactersError(f"could not resolve {host}", HTTPStatus.BAD_GATEWAY)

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
            raise CharactersError(
                f"refusing to fetch a non-public address for {host}",
                HTTPStatus.BAD_GATEWAY,
            )


class _SafeRedirectHandler(HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        target = _validate_te4_url(newurl)
        _ensure_public_host(TE4_HOST)
        return super().redirect_request(req, fp, code, msg, headers, target)


def _fetch_te4_html(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_HTML_BYTES,
) -> str:
    """Fetch one validated te4.org page with size, time and redirect limits."""
    _validate_te4_url(url)
    _ensure_public_host(TE4_HOST)
    request = Request(
        url,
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
                raise CharactersError(
                    f"te4.org returned HTTP {status}",
                    HTTPStatus.BAD_GATEWAY,
                )
            content_type = response.headers.get_content_type()
            if content_type and content_type not in (
                "text/html",
                "application/xhtml+xml",
            ):
                raise CharactersError(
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
                    raise CharactersError(
                        f"te4.org page is larger than {max_bytes} bytes",
                        HTTPStatus.BAD_GATEWAY,
                    )
                chunks.append(chunk)

            charset = response.headers.get_content_charset() or "utf-8"
    except HTTPError as exc:
        status = HTTPStatus.NOT_FOUND if exc.code == 404 else HTTPStatus.BAD_GATEWAY
        raise CharactersError(f"te4.org returned HTTP {exc.code}", status) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise CharactersError("timed out fetching te4.org", HTTPStatus.GATEWAY_TIMEOUT) from exc
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise CharactersError(
                "timed out fetching te4.org",
                HTTPStatus.GATEWAY_TIMEOUT,
            ) from exc
        raise CharactersError(
            f"could not fetch te4.org: {exc.reason}",
            HTTPStatus.BAD_GATEWAY,
        ) from exc

    if not chunks:
        raise CharactersError("te4.org returned an empty page", HTTPStatus.BAD_GATEWAY)
    data = b"".join(chunks)
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def parse_profile_html(html_text: str) -> str:
    """Return the numeric te4.org user id from a profile page."""
    match = _PROFILE_LINK_RE.search(html_text)
    if not match:
        raise CharactersError(
            "could not find the character list on the te4.org profile",
            HTTPStatus.BAD_GATEWAY,
        )
    return match.group("uid")


def _character_link(href: str, base_url: str) -> tuple[str, str, str] | None:
    try:
        parts = urlsplit(urljoin(base_url, href))
    except ValueError:
        return None
    if parts.scheme.lower() != "https" or (parts.hostname or "").casefold() != TE4_HOST:
        return None
    if parts.port not in (None, 443):
        return None
    match = _CHARACTER_PATH_RE.fullmatch(parts.path)
    if not match:
        return None
    link = f"{TE4_BASE}{parts.path}"
    return link, match.group("game"), match.group("uid")


def _colour(style: str) -> tuple[int, int, int] | None:
    """Return the inline ``color`` value as an RGB triple, if parseable."""
    match = re.search(r"(?:^|;)\s*color\s*:\s*([^;]+)", style, re.IGNORECASE)
    if not match:
        return None
    value = match.group(1).strip().casefold().replace(" ", "")
    if value in ("red", "#f00", "#ff0000", "rgb(255,0,0)"):
        return (255, 0, 0)
    if value in ("green", "lime", "#0f0", "#00ff00", "rgb(0,255,0)"):
        return (0, 255, 0)

    hex_match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", value)
    if hex_match:
        digits = hex_match.group(1)
        if len(digits) == 3:
            red, green, blue = (int(char * 2, 16) for char in digits)
        else:
            red, green, blue = (int(digits[index : index + 2], 16) for index in (0, 2, 4))
        return red, green, blue

    rgb_match = re.fullmatch(r"rgb\((\d{1,3}),(\d{1,3}),(\d{1,3})\)", value)
    if not rgb_match:
        return None
    red, green, blue = (int(part) for part in rgb_match.groups())
    return red, green, blue


def _is_red(style: str) -> bool:
    """Best-effort detection of the red inline colour used for dead characters."""
    colour = _colour(style)
    if colour is None:
        return False
    red, green, blue = colour
    return red >= 180 and green <= 90 and blue <= 90


def _is_green(style: str) -> bool:
    """Best-effort detection of the green inline colour used for winners."""
    colour = _colour(style)
    if colour is None:
        return False
    red, green, blue = colour
    return green >= 180 and red <= 90 and blue <= 90


def _next_page_href(anchors: list[_Link]) -> str | None:
    for anchor in anchors:
        classes = anchor.classes.casefold().split()
        if "pager-next" in classes:
            return anchor.href or None
        if anchor.text.casefold() == "next" and "page=" in anchor.href:
            return anchor.href
    return None


def parse_listing_html(
    html_text: str,
    *,
    base_url: str = TE4_BASE,
) -> tuple[list[CharacterEntry], str | None]:
    """Parse a te4.org character listing page.

    Returns the character entries on the page and the next-page href, if any.
    Rows without a valid character vault link are ignored.
    """
    parser = _ListingParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:  # pragma: no cover - HTMLParser is very forgiving
        raise CharactersError("could not parse the te4.org character list") from exc

    entries: list[CharacterEntry] = []
    for row in parser.rows:
        link_index = None
        link = None
        parsed = None
        for index, cell in enumerate(row):
            for candidate in cell.links or []:
                result = _character_link(candidate.href, base_url)
                if result is not None:
                    link_index = index
                    link = candidate
                    parsed = result
                    break
            if parsed is not None:
                break

        if link_index is None or link is None or parsed is None:
            continue
        if len(row) < link_index + 3:
            continue

        vault_link, game, _user_id = parsed
        name_cell = row[link_index]
        game_cell = row[link_index + 1]
        updated_cell = row[link_index + 2]
        name = name_cell.text
        if not name:
            continue

        bare_name, level, race, character_class = _parse_character_label(name)
        entries.append(
            CharacterEntry(
                character_name=name,
                name=bare_name,
                level=level,
                race=race,
                character_class=character_class,
                game=game_cell.text,
                last_updated=updated_cell.text,
                character_vault_link=vault_link,
                is_dead=_is_red(link.style) or _is_red(name_cell.style),
                is_winner=_is_green(link.style) or _is_green(name_cell.style),
            )
        )

    return entries, _next_page_href(parser.anchors)


def list_characters(
    username: object,
    limit: object = DEFAULT_LIMIT,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> CharacterList:
    """Return up to ``limit`` recent character vault entries for a player."""
    name = normalize_username(username)
    count = normalize_limit(limit)

    try:
        profile_html = _fetch_te4_html(_profile_url(name), timeout=timeout)
    except CharactersError as exc:
        if exc.status == HTTPStatus.NOT_FOUND:
            raise CharactersError(
                f"te4.org user not found: {name}",
                HTTPStatus.NOT_FOUND,
            ) from exc
        raise
    user_id = parse_profile_html(profile_html)

    characters: list[CharacterEntry] = []
    seen_urls: set[str] = set()
    url: str | None = _characters_url(user_id)
    pages = 0

    while url and len(characters) < count and pages < MAX_PAGES:
        if url in seen_urls:
            break
        seen_urls.add(url)
        pages += 1

        try:
            listing_html = _fetch_te4_html(url, timeout=timeout)
        except CharactersError as exc:
            if exc.status == HTTPStatus.NOT_FOUND:
                raise CharactersError(
                    f"te4.org character list not found for user {user_id}",
                    HTTPStatus.BAD_GATEWAY,
                ) from exc
            raise

        page_entries, next_href = parse_listing_html(listing_html, base_url=url)
        if not page_entries:
            break
        characters.extend(page_entries)
        if not next_href:
            break
        url = urljoin(url, next_href)

    return CharacterList(
        username=name,
        user_id=user_id,
        characters=characters[:count],
    )
