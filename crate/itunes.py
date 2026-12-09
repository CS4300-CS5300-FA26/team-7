"""Thin client for the iTunes Search API (song search).

No API key and no signup. Good consumer-search relevance, so a query like
"shake it off" returns the well-known recording first. Returns flat dicts
with the same keys the search template already uses (title/artist/album/length),
plus artwork and an itunes link. The view adds `source` and `audio_url`.
"""

import requests

SEARCH_URL = "https://itunes.apple.com/search"
LOOKUP_URL = "https://itunes.apple.com/lookup"


def search_songs(query, *, limit=15, timeout=10):
    """Return a list of song-metadata dicts matching `query`."""
    params = {"term": query, "entity": "song", "media": "music", "limit": limit}
    response = requests.get(SEARCH_URL, params=params, timeout=timeout)
    response.raise_for_status()
    return _parse(response.json())


def _parse(data):
    songs = []
    for r in data.get("results", []):
        songs.append(
            {
                "title": r.get("trackName", ""),
                "artist": r.get("artistName", ""),
                "album": r.get("collectionName", ""),
                "length": _format_length(r.get("trackTimeMillis")),
                "artwork": r.get("artworkUrl100", ""),
                "itunes_url": r.get("trackViewUrl", ""),
            }
        )
    return songs


def _format_length(ms):
    if not ms:
        return ""
    total_seconds = round(ms / 1000)
    return f"{total_seconds // 60}:{total_seconds % 60:02d}"


def lookup_artist(name, *, song_limit=10, timeout=10):
    """Resolve an artist name to their iTunes catalog, for the artist page.

    Returns {"name", "artist_url", "songs": [...], "albums": [...]} or None if
    no matching artist is found. Used when a user clicks a recommended artist.
    """
    # Step 1: resolve the name to an iTunes artistId.
    search_resp = requests.get(
        SEARCH_URL,
        params={"term": name, "entity": "musicArtist", "limit": 1},
        timeout=timeout,
    )
    search_resp.raise_for_status()
    results = search_resp.json().get("results", [])
    if not results or not results[0].get("artistId"):
        return None
    artist = results[0]
    artist_id = artist["artistId"]

    # Step 2: that artist's songs and albums (first row of each lookup is the
    # artist record itself, so filter by wrapperType).
    song_resp = requests.get(
        LOOKUP_URL,
        params={"id": artist_id, "entity": "song", "limit": song_limit},
        timeout=timeout,
    )
    song_resp.raise_for_status()
    album_resp = requests.get(
        LOOKUP_URL,
        params={"id": artist_id, "entity": "album"},
        timeout=timeout,
    )
    album_resp.raise_for_status()

    songs = [
        {
            "title": r.get("trackName", ""),
            "album": r.get("collectionName", ""),
            "length": _format_length(r.get("trackTimeMillis")),
            "artwork": r.get("artworkUrl100", ""),
        }
        for r in song_resp.json().get("results", [])
        if r.get("wrapperType") == "track"
    ]
    albums = [
        {
            "title": r.get("collectionName", ""),
            "year": (r.get("releaseDate", "") or "")[:4],
            "artwork": r.get("artworkUrl100", ""),
            "track_count": r.get("trackCount"),
        }
        for r in album_resp.json().get("results", [])
        if r.get("wrapperType") == "collection"
    ]
    return {
        "name": artist.get("artistName", name),
        "artist_url": artist.get("artistLinkUrl", ""),
        "songs": songs,
        "albums": albums,
    }
