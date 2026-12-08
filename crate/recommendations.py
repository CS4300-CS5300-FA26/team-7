"""
ChatGPT-backed music recommendation client.

Isolated client (same pattern as crate/itunes.py): given the song that is
currently playing, ask the OpenAI Chat Completions API for similar songs and
similar artists, and return plain dicts/lists so the views and tests don't
depend on the API's response shape.

The API key is read from the OPENAI_API_KEY environment variable. It is a
billable secret: keep it in .env (gitignored) locally, in Heroku config vars
in production, and in a GitHub Actions secret for CI -- never commit it.
"""

import json

import os 

import requests

API_URL = "https://api.openai.com/v1/chat/completions"
MODEL = "gpt-6-luna"

_SYSTEM_PROMPT = (
    "You are a music recommendation engine. Given one song and its artist, "
    "suggest similar songs and similar artists that a listener would enjoy "
    "for discovering new music. Only suggest real, existing songs and artists. "
    "Do not include the input song or input artist in your suggestions. "
    "Respond with JSON only, in exactly this shape: "
    '{"songs": [{"title": "...", "artist": "..."}], "artists": ["..."]}'
)

def get_recommendations(title, artist, *, num_songs=6, num_artists=6, timeout=20):
    """Return {"songs": [{"title","artist"}, ...], "artists": ["name", ...]}.

    Raises requests.RequestException on a network/HTTP error and ValueError if
    the API key is missing or the response can't be parsed -- the view catches
    both and shows the user a friendly message instead of a 500."""

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY is not set")

    user_prompt = (
        f'The currently playing song is "{title} by {artist}". '
        f"Suggest {num_songs} similar songs and {num_artists} similar artists."
    )

    payload = {
        "model": MODEL,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    response = requests.post(API_URL, json=payload, headers=headers, timeout=timeout)
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return _parse(content)

def _parse(content):
    """Turn the model's JSON string into clean, de-duplicated lists."""
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Could not parse recommendations") from exc

    if not isinstance(data, dict):
        raise ValueError("Recommendations response was not a JSON object")

    songs = []
    for item in data.get("songs") or []:
        if not isinstance(item, dict):
            continue                    # skip null / non-object entries
        song_title = (item.get("title") or "").strip()
        song_artist = (item.get("artist") or "").strip()
        if song_title:
            songs.append({"title": song_title, "artist": song_artist})

    artists = []
    for name in data.get("artists") or []:
        if not isinstance(name, str):
            continue                    # skip null / non-string entries
        name = (name or "").strip()
        if name and name not in artists:
            artists.append(name)

    return {"songs": songs, "artists": artists}
