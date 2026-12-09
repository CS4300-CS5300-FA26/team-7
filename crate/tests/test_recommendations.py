"""Tests for the AI recommendations feature.

Two layers, both offline (no real network / no real API key):
  * the isolated client in crate/recommendations.py (parsing + request shape)
  * the recommendations view (mocking crate.views.rec_client.get_recommendations)
"""

import json

import os

from unittest.mock import patch, Mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from crate import recommendations, views

from .helpers import STRONG_PASSWORD


User = get_user_model()

# What the mocked AI client returns to the view (>= 3 songs and >= 3 artists)
RECS = {
    "songs": [
        {"title": "Style", "artist": "Taylor Swift"},
        {"title": "Cruel Summer", "artist": "Taylor Swift"},
        {"title": "greedy", "artist": "Tate Mcrae"},
    ],
    "artists": ["Olivia Rodrigo", "Katy Perry", "Carly Rae Jepsen"],
}


class RecommendationsParseTests(TestCase):
    """The client's JSON parser -- no network involved."""

    def test_parses_songs_and_artists(self):
        content = json.dumps(
            {
                "songs": [{"title": "A", "artist": "B"}, {"title": "C", "artist": "D"}],
                "artists": ["X", "Y"],
            }
        )
        data = recommendations._parse(content)
        self.assertEqual(
            data["songs"],
            [{"title": "A", "artist": "B"}, {"title": "C", "artist": "D"}],
        )
        self.assertEqual(data["artists"], ["X", "Y"])

    def test_skips_blank_titles_and_dedupes_artists(self):
        content = json.dumps(
            {
                "songs": [{"title": "", "artist": "B"}, {"title": "A", "artist": "B"}],
                "artists": ["X", "X", "Y"],
            }
        )
        data = recommendations._parse(content)
        self.assertEqual(
            data["songs"], [{"title": "A", "artist": "B"}]
        )  # blank title dropped
        self.assertEqual(data["artists"], ["X", "Y"])  # duplicate dropped

    def test_bad_json_raises_value_error(self):
        with self.assertRaises(ValueError):
            recommendations._parse("not json at all")

    def test_malformed_shapes_do_not_crash(self):
        content = json.dumps(
            {
                "songs": [None, {"title": "A", "artist": "B"}, "oops"],
                "artists": ["X", None, 123, "X"],
            }
        )
        data = recommendations._parse(content)
        self.assertEqual(data["songs"], [{"title": "A", "artist": "B"}])
        self.assertEqual(data["artists"], ["X"])

    def test_non_object_json_raises_value_error(self):
        with self.assertRaises(ValueError):
            recommendations._parse(json.dumps(["a", "b"]))


class RecommendationsRequestTests(TestCase):
    """get_recommendations() with requests.post mocked out."""

    @patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"})
    @patch("crate.recommendations.requests.post")
    def test_calls_api_and_returns_parsed(self, mock_post):
        resp = Mock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {
            "choices": [{"message": {"content": json.dumps(RECS)}}]
        }
        mock_post.return_value = resp

        data = recommendations.get_recommendations("Shake It Off", "Taylor Swift")

        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], recommendations.API_URL)
        self.assertEqual(kwargs["json"]["model"], recommendations.MODEL)
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-test")
        self.assertEqual(len(data["songs"]), 3)
        self.assertEqual(data["artists"][0], "Olivia Rodrigo")

    def test_missing_api_key_raises_value_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                recommendations.get_recommendations("x", "y")


class RecommendationsViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password=STRONG_PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse("recommendations")

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)  # redirected to login

    def test_no_song_shows_prompt(self):
        # Scenario 3: no song playing -> no API call, show the prompt
        r = self.client.get(self.url)  # no ?title=
        self.assertTrue(r.context["no_song"])
        self.assertContains(r, "No song is playing")

    @patch("crate.views.rec_client.get_recommendations", return_value=RECS)
    def test_shows_at_least_three_songs_and_artists(self, _mock):
        # Scenario 1
        r = self.client.get(
            self.url, {"title": "Shake It Off", "artist": "Taylor Swift"}
        )
        self.assertFalse(r.context["no_song"])
        self.assertFalse(r.context["rec_error"])
        self.assertGreaterEqual(len(r.context["rec_songs"]), 3)
        self.assertGreaterEqual(len(r.context["rec_artists"]), 3)
        self.assertEqual(r.context["seed_title"], "Shake It Off")
        self.assertEqual(r.context["seed_artist"], "Taylor Swift")

    @patch("crate.views.rec_client.get_recommendations", return_value=RECS)
    def test_seed_song_is_passed_to_the_client(self, mock_rec):
        self.client.get(self.url, {"title": "Shake It Off", "artist": "Taylor Swift"})
        mock_rec.assert_called_once_with("Shake It Off", "Taylor Swift")

    @patch(
        "crate.views.rec_client.get_recommendations",
        side_effect=views.requests.RequestException("down"),
    )
    def test_api_failure_sets_error_flag(self, _mock):
        r = self.client.get(self.url, {"title": "X", "artist": "Y"})
        self.assertTrue(r.context["rec_error"])
        self.assertEqual(r.context["rec_songs"], [])

    @patch(
        "crate.views.rec_client.get_recommendations",
        side_effect=ValueError("bad json or missing key"),
    )
    def test_bad_response_sets_error_flag(self, _mock):
        r = self.client.get(self.url, {"title": "X", "artist": "Y"})
        self.assertTrue(r.context["rec_error"])
