"""Steps for the recommendations feature.

Driven through the Django test client (context.test.client), same as the other
step files. The AI client and the iTunes artist lookup are stubbed by the
@recommendations hook in environment.py, so nothing hits the network.

Note: the "I am a logged-in user" step is defined in search_steps.py and shared.
"""

from behave import given, when, then

from django.urls import reverse


@given('the song "{title}" by "{artist}" is playing')
def song_playing(context, title, artist):
    # "currently playing" is stateless: we just remember what to seed with.
    context.playing = (title, artist)


@when('I open the recommendations for the playing song')
def open_recs(context):
    title, artist = context.playing
    context.response = context.test.client.get(
        reverse("recommendations"), {"title": title, "artist": artist}
    )


@when('I open the recommendations with nothing playing')
def open_recs_empty(context):
    context.response = context.test.client.get(reverse("recommendations"))


@when('I select the recommended song "{title}" by "{artist}"')
def select_recommended_song(context, title, artist):
    # Selecting a recommended song reseeds the page from that song.
    context.response = context.test.client.get(
        reverse("recommendations"), {"title": title, "artist": artist}
    )


@when('I select the recommended artist "{name}"')
def select_recommended_artist(context, name):
    context.response = context.test.client.get(
        reverse("artist_detail"), {"name": name}
    )


@then('at least {count:d} similar songs are shown')
def at_least_songs(context, count):
    songs = context.response.context["rec_songs"]
    context.test.assertGreaterEqual(len(songs), count)


@then('at least {count:d} similar artists are shown')
def at_least_artists(context, count):
    artists = context.response.context["rec_artists"]
    context.test.assertGreaterEqual(len(artists), count)


@then('"{title}" by "{artist}" is set to play')
def song_set_to_play(context, title, artist):
    ctx = context.response.context
    context.test.assertEqual(ctx["seed_title"], title)
    context.test.assertEqual(ctx["seed_artist"], artist)
    context.test.assertTrue(ctx["seed_audio_url"])   # something will play


@then('I am told to select a song to get recommendations')
def told_to_select_a_song(context):
    context.test.assertTrue(context.response.context["no_song"])
    context.test.assertContains(context.response, "Select a song to play")


@then("I see that artist's songs and albums")
def see_songs_and_albums(context):
    artist = context.response.context["artist"]
    context.test.assertIsNotNone(artist)
    context.test.assertTrue(artist["songs"])
    context.test.assertTrue(artist["albums"])