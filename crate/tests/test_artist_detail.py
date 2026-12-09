"""Tests for the artist page reached from a recommended artist.

The iTunes lookup is mocked (crate.views.itunes.lookup_artist), so no network.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from crate import views

from .helpers import STRONG_PASSWORD

User = get_user_model()

ARTIST = {
    "name": "Taylor Swift",
    "artist_url": "https://music.apple.com/ts",
    "songs": [
        {
            "title": "Style",
            "album": "1989",
            "length": "3:51",
            "artwork": "https://img/s.jpg",
        },
        {"title": "Lover", "album": "Lover", "length": "3:41", "artwork": ""},
    ],
    "albums": [
        {
            "title": "1989",
            "year": "2014",
            "artwork": "https://img/a.jpg",
            "track_count": 13,
        },
    ],
}


class ArtistDetailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password=STRONG_PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse("artist_detail")

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(self.url, {"name": "Taylor Swift"})
        self.assertEqual(r.status_code, 302)

    @patch("crate.views.itunes.lookup_artist", return_value=ARTIST)
    def test_shows_artist_songs_and_albums(self, mock_lookup):
        r = self.client.get(self.url, {"name": "Taylor Swift"})
        mock_lookup.assert_called_once_with("Taylor Swift")
        self.assertFalse(r.context["lookup_error"])
        self.assertEqual(r.context["artist"]["name"], "Taylor Swift")
        self.assertContains(r, "Style")  # a song
        self.assertContains(r, "1989")  # an album

    @patch("crate.views.itunes.lookup_artist")
    def test_no_name_skips_lookup(self, mock_lookup):
        r = self.client.get(self.url)  # no ?name=
        mock_lookup.assert_not_called()
        self.assertIsNone(r.context["artist"])

    @patch(
        "crate.views.itunes.lookup_artist",
        side_effect=views.requests.RequestException("down"),
    )
    def test_lookup_failure_sets_error_flag(self, _mock):
        r = self.client.get(self.url, {"name": "Taylor Swift"})
        self.assertTrue(r.context["lookup_error"])
        self.assertIsNone(r.context["artist"])

    @patch("crate.views.itunes.lookup_artist", return_value=None)
    def test_artist_not_found(self, _mock):
        r = self.client.get(self.url, {"name": "Nobody At All"})
        self.assertIsNone(r.context["artist"])
        self.assertContains(r, "couldn't find that artist")
