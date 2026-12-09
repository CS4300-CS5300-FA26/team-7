# behave hooks. We stub external services so scenarios never hit the network:
#   @cloudinary       -> cloudinary.uploader.upload
#   @web_search       -> crate.views.itunes.search_songs
#   @recommendations  -> crate.views.rec_client.get_recommendations + itunes.lookup_artist
from unittest.mock import patch

# What the stubbed AI client returns for @recommendations scenarios
# (>= 3 songs and >= 3 artists, so the "at least 3" steps hold).
REC_RETURN = {
    "songs": [
        {"title": "Style", "artist": "Taylor Swift"},
        {"title": "Cruel Summer", "artist": "Taylor Swift"},
        {"title": "greedy", "artist": "Tate McRae"},
    ],
    "artists": ["Olivia Rodrigo", "Katy Perry", "Carly Rae Jepsen"],
}

# What the stubbed iTunes lookup returns for a recommended artist's page.
ARTIST_RETURN = {
    "name": "Olivia Rodrigo",
    "artist_url": "https://music.apple.com/or",
    "songs": [
        {"title": "vampire", "album": "GUTS", "length": "3:39", "artwork": ""},
        {"title": "drivers license", "album": "SOUR", "length": "4:02", "artwork": ""},
    ],
    "albums": [
        {"title": "GUTS", "year": "2023", "artwork": "", "track_count": 12},
    ],
}


def before_scenario(context, scenario):
    context._cloud_patch = None
    if "cloudinary" in scenario.effective_tags:
        context._cloud_patch = patch(
            "cloudinary.uploader.upload",
            return_value={"public_id": "audio/test"},
        )
        context._cloud_patch.start()

    context._mb_patch = None
    if "web_search" in scenario.effective_tags:
        context._mb_patch = patch(
            "crate.views.itunes.search_songs",
            return_value=[
                {
                    "title": "Creep",
                    "artist": "Radiohead",
                    "album": "Pablo Honey",
                    "length": "3:58",
                    "mbid": "m1",
                },
                {
                    "title": "Karma Police",
                    "artist": "Radiohead",
                    "album": "OK Computer",
                    "length": "4:21",
                    "mbid": "m2",
                },
            ],
        )
        context._mb_patch.start()

    # @recommendations: stub the AI client and the iTunes artist lookup.
    context._rec_patch = None
    context._artist_patch = None
    if "recommendations" in scenario.effective_tags:
        context._rec_patch = patch(
            "crate.views.rec_client.get_recommendations",
            return_value=REC_RETURN,
        )
        context._rec_patch.start()
        context._artist_patch = patch(
            "crate.views.itunes.lookup_artist",
            return_value=ARTIST_RETURN,
        )
        context._artist_patch.start()


def after_scenario(context, scenario):
    if getattr(context, "_cloud_patch", None) is not None:
        context._cloud_patch.stop()
        context._cloud_patch = None

    if getattr(context, "_mb_patch", None) is not None:
        context._mb_patch.stop()
        context._mb_patch = None

    if getattr(context, "_rec_patch", None) is not None:
        context._rec_patch.stop()
        context._rec_patch = None

    if getattr(context, "_artist_patch", None) is not None:
        context._artist_patch.stop()
        context._artist_patch = None
