"""Python access to the Festivalbeats public API."""

from .artists import count_artist_appearances, normalize_artist_name, search_artist
from .client import (
    FestivalbeatsError,
    clear_cache,
    get_festival,
    get_festivals_page,
    get_lineups,
    list_festivals,
)

__all__ = [
    "count_artist_appearances", "normalize_artist_name", "search_artist",
    "FestivalbeatsError", "clear_cache", "get_festival",
    "get_festivals_page", "get_lineups", "list_festivals",
]
