"""Views for Crate: auth, songs, playlists, search, recommendations and account pages."""

import requests

# Imports for my_account view
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.paginator import Paginator
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.db.models.functions import Coalesce, Lower
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from crate import itunes
from crate import recommendations as rec_client
from crate.models import Playlist, Song, UserProfile, read_audio_metadata

from .forms import DeleteAccountForm, EditProfileForm, EditSongForm, SongForm
from .forms import EmailUserCreationForm as UserCreationForm

# ============ VIEWS ==============


def home_view(request):
    """Render the home page."""
    return render(request, "crate/home.html")


def signup_view(request):
    """ Handles new-user registration.
    On POST: validates the submitted signup form; if valid, creates the user,
    logs them in immediately, and sends them to the homepage.
    On GET (or invalid form): shows a blank/re-rendered signup form. """
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()  # Saves the new user to the database
            login(request, user)  # Automatically logs the user in after signing up
            return redirect("home")
    else:
        form = UserCreationForm()
    return render(request, "registration/signup.html", {"form": form})


# Length buckets in seconds: shor < 3:00, medium 3:00-5:00, long > 5:00
LENGTH_BUCKETS = {
    "short": (0, 179),
    "medium": (180, 300),
    "long": (301, None),
}


@login_required
def song_list(request):
    """
    Displays the logged-in user's own songs as a list.
    Login required — only authenticated users can view it, and nobody sees
    anyone else's songs."""

    # grab this user's songs from the database store it in songs
    songs = Song.objects.filter(user=request.user)

    # Read the chosen filters from the query string (GET) Each is optional.
    name = request.GET.get("name", "").strip()
    genre = request.GET.get("genre", "").strip()
    length = request.GET.get("length", "").strip()

    # Apply each filter only if the user actually chose it, so any
    # combination of 1, 2, or 3 works — and no filters means "show all".
    if name:
        songs = songs.filter(title__icontains=name)
    if genre:
        songs = songs.filter(genre__iexact=genre)
    if length in LENGTH_BUCKETS:
        lo, hi = LENGTH_BUCKETS[length]
        songs = songs.annotate(
            total_seconds=Coalesce(F("minutes"), Value(0)) * 60 + Coalesce(F("seconds"), Value(0))
        ).filter(total_seconds__gte=lo)
        if hi is not None:
            songs = songs.filter(total_seconds__lte=hi)

    # The genres this user actually has, for the dropdown (no empty values).
    genre_options = (
        Song.objects.filter(user=request.user)
        .exclude(genre="")
        .values_list("genre", flat=True)
        .distinct()
        .order_by("genre")
    )

    # allows this user's playlists to displayed on song page
    user_playlists = Playlist.objects.filter(user=request.user)
    # pass the songs to the template as songs and render the page
    return render(
        request,
        "crate/song_list.html",
        {
            "songs": songs,
            "playlists": user_playlists,
            "genre_options": genre_options,
            # pass current selections back so the form stays filled in after submitting
            "current_name": name,
            "current_genre": genre,
            "current_length": length,
        },
    )


@login_required
def playlists(request):
    """Displays the user's playlists (newest first) plus the user's song list.
    The playlists populate the page's table; the songs feed the
    "Create Playlist" popup's song picker. Login required."""
    user_playlists = Playlist.objects.filter(user=request.user).order_by("-created_at")
    songs = Song.objects.filter(user=request.user).order_by("title")
    return render(
        request,
        "crate/playlists.html",
        {
            "playlists": user_playlists,
            "songs": songs,
        },
    )


@require_POST
@login_required
def create_playlist(request):
    """
    Handles the "Create Playlist" form submission (POST only).
    Reads the playlist name and the set of checked song IDs, creates the
    playlist, then attaches the selected songs via the M:N relationship.
    Redirects back to the playlists page when done."""
    name = request.POST.get("name", "").strip()
    song_ids = request.POST.getlist("songs")  # all checked boxes named "songs"
    if name:
        playlist = Playlist.objects.create(name=name, user=request.user)
        # only the user's own songs can be attached, whatever ids were submitted
        song_ids = [i for i in song_ids if i.isdigit()]
        playlist.songs.set(Song.objects.filter(user=request.user, id__in=song_ids))
    return redirect("playlists")


@login_required
def playlist_detail(request, playlist_id):
    """Allows viewing a playlist. Takes in request and playlist id"""
    # Searches for playlist from id and returns a 404 error if not found
    # (only the owner's playlists are found; anyone else's is a 404)
    playlist = get_object_or_404(Playlist, id=playlist_id, user=request.user)

    # Finds songs that are already in the playlist
    songs_in_playlist = playlist.songs.filter(user=request.user)

    # Finds the user's songs that are not in the playlist
    available_songs = Song.objects.filter(user=request.user).exclude(playlists=playlist)

    return render(
        request,
        "crate/playlist_detail.html",
        {
            "playlist": playlist,
            "songs": songs_in_playlist,
            "available_songs": available_songs,
        },
    )


@login_required
@require_POST
def add_song_to_playlist(request, song_id):
    """Allows adding a song to playlist.  Takes in a song id for context"""
    # Searches for playlist and song from id and returns a 404 error if not found
    playlist_id = request.POST.get("playlist_id")
    # (both must belong to the logged-in user)
    playlist = get_object_or_404(Playlist, id=playlist_id, user=request.user)
    song = get_object_or_404(Song, id=song_id, user=request.user)

    # Adds song to playlist
    playlist.songs.add(song)

    # Returns user to either playlist detail page or song list page
    next_page = request.POST.get("next")
    if next_page == "playlist_detail":
        return redirect("playlist_detail", playlist_id=playlist.id)

    return redirect("song_list")


@login_required
@require_POST
def remove_song_from_playlist(request, playlist_id, song_id):
    """Allows removing a song from playlist without deleting the song itself"""

    # Searches for playlist and song from id and returns a 404 error if not found
    # (both must belong to the logged-in user)
    playlist = get_object_or_404(Playlist, id=playlist_id, user=request.user)
    song = get_object_or_404(Song, id=song_id, user=request.user)

    # Removes song from playlist
    playlist.songs.remove(song)

    # Returns user to playlist detail page
    return redirect("playlist_detail", playlist_id=playlist.id)


@login_required
def my_account(request):
    """Renders the user's account page. Handles user password change"""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = None
    # If the user submits the form
    if request.method == "POST":
        # using djangos builtin password change form for simple implimentation
        form = PasswordChangeForm(request.user, request.POST)
        # If the user enters valid current password, and new passwords
        if form.is_valid():
            # sets the password for the user
            user = form.save()
            update_session_auth_hash(request, user)  # keeps the user logged in
            messages.success(request, "Your password has been updated.")
            # back to account page
            return redirect("my_account")
    # If not a POST
    elif "change_password" in request.GET:
        # Display empty form
        form = PasswordChangeForm(request.user)
    # renders template and passes the form
    return render(
        request,
        "crate/my_account.html",
        {
            "form": form,
            "delete_form": DeleteAccountForm(user=request.user),
            "profile": profile,
        },
    )


@login_required
def edit_profile(request):
    """Edit a profile or provide the form to do so"""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = EditProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("my_account")
    else:
        form = EditProfileForm(instance=profile, user=request.user)
    return render(
        request,
        "crate/edit_profile.html",
        {
            "form": form,
            "profile": profile,
        },
    )


@login_required
def recommendations(request):
    """
    Songs and artists similar to the currently playing song.

    The currently playing song is passed statelessly as ?title=&artist= (set by the
    info button on web results). With no song, we show a prompt instead of calling
    the API (Scenario 3). Recommendations are only offered for songs with real
    metadata — uploaded songs are gated out via Song.can_recommend, and the info
    button that reaches this view only appears on web/search results.
    """
    title = request.GET.get("title", "").strip()
    artist = request.GET.get("artist", "").strip()

    # Scenario 3: nothing playing -> ask the user to pick a song
    if not title:
        return render(request, "crate/recommendations.html", {"no_song": True})

    context = {
        "no_song": False,
        "seed_title": title,
        "seed_artist": artist,
        "seed_audio_url": ROYALTY_FREE_AUDIO_URL,
        "rec_songs": [],
        "rec_artists": [],
        "rec_error": False,
    }
    try:
        data = rec_client.get_recommendations(title, artist)
        context["rec_songs"] = data["songs"]
        context["rec_artists"] = data["artists"]
    except (requests.RequestException, ValueError):
        # network error, missing API key, or unparseable response
        context["rec_error"] = True

    return render(request, "crate/recommendations.html", context)


@login_required
def artist_detail(request):
    """
    Artist page for a recommended artist: their songs and albums, from iTunes.
    Reached from the recommendations page via ?name=<artist>.
    """
    name = request.GET.get("name", "").strip()
    context = {"name": name, "artist": None, "lookup_error": False}
    if name:
        try:
            context["artist"] = itunes.lookup_artist(name)
        except requests.RequestException:
            context["lookup_error"] = True
    return render(request, "crate/artist_detail.html", context)


@login_required
def upload_song(request):
    """Upload a song to crate"""
    if request.method == "POST":
        form = SongForm(request.POST, request.FILES)
        # Song.clean()/save() read the audio file, validate it, and set minutes/seconds
        if form.is_valid():
            song = form.save(commit=False)
            song.user = request.user  # the uploader owns the song
            song.save()
            return redirect("song_list")
    else:
        form = SongForm()
    return render(request, "crate/upload_song.html", {"form": form})


@login_required
@require_POST
def song_metadata(request):
    """
    Called by the upload page's JavaScript as soon as a file is chosen. Reads the
    file's tags (title/artist/album/genre) and returns them as JSON so the form
    can be pre-filled. Nothing is saved here."""
    audio_file = request.FILES.get("audio_file")
    if audio_file is None:
        return JsonResponse({"error": "No file uploaded."}, status=400)
    return JsonResponse(read_audio_metadata(audio_file))


@login_required
@require_POST
def song_delete(request, song_id):
    """Delete one of the user's songs (POST only), then go back to the song list."""
    song = get_object_or_404(Song, id=song_id, user=request.user)  # other users' songs are a 404
    song.delete()
    return redirect("song_list")


# The four current options to search by
SORT_CHOICES = ["title", "artist", "genre", "length"]


def sort_songs(songs, sort, direction):
    """Recieves songs, what to sort by, and wheter it is ascending or descending"""
    descending = direction == "desc"

    def ordered(expression):
        return expression.desc() if descending else expression.asc()

    # Calculates total length of song in seconds for sorting purposes
    if sort == "length":
        songs = songs.annotate(total_seconds=F("minutes") * 60 + F("seconds"))
        primary = [
            F("total_seconds").desc(nulls_last=True)
            if descending
            else F("total_seconds").asc(nulls_last=True)
        ]

    # Makes it so songs without a genre will always appear at the bottom (May Change)
    elif sort == "genre":
        songs = songs.annotate(
            has_no_genre=Case(
                When(genre="", then=1),
                default=0,
                output_field=IntegerField(),
            ),
        )
        primary = ["has_no_genre", ordered(Lower("genre"))]
    else:
        primary = [ordered(Lower(sort))]

    return songs.order_by(*primary, Lower("title"), "id")


# A royalty-free track played for web results (songs the user doesn't own).
# Set this to your Cloudinary-hosted royalty-free audio in step 4.
ROYALTY_FREE_AUDIO_URL = ("https://res.cloudinary.com/oxvrky66/video/upload/"
                          "v1792950032/media/audio/Bennets_Conquest_nnadly.mp3")


def _normalize(text):
    return (text or "").strip().lower()


@login_required
def search(request):
    """Search both Crate and iTunes for a song or artist"""
    songs = Song.objects.filter(user=request.user)

    q = request.GET.get("q", "").strip()
    if q:
        songs = songs.filter(
            Q(title__icontains=q)
            | Q(artist__icontains=q)
            | Q(album__icontains=q)
            | Q(genre__icontains=q)
        )

    sort = request.GET.get("sort", "").strip().lower()
    if sort not in SORT_CHOICES:
        sort = ""
    direction = "desc" if request.GET.get("dir") == "desc" else "asc"
    songs = sort_songs(songs, sort, direction) if sort else songs.order_by("id")

    # Web results from MusicBrainz, only when the user actually searched.
    # Songs the user already owns are skipped here (they appear above with
    # their real audio); everything else gets a royalty-free sample.
    web_results = []
    web_error = False
    if q:
        owned = {(_normalize(s.title), _normalize(s.artist)) for s in songs}
        try:
            for result in itunes.search_songs(q, limit=200):
                key = (_normalize(result["title"]), _normalize(result["artist"]))
                if key in owned:
                    continue
                result["source"] = "web"
                result["audio_url"] = ROYALTY_FREE_AUDIO_URL
                web_results.append(result)
        except requests.RequestException:
            web_error = True

    # Paginate the web results (iTunes caps a query at 200 results).
    paginator = Paginator(web_results, 10)
    web_page = paginator.get_page(request.GET.get("page"))
    page_range = list(paginator.get_elided_page_range(web_page.number, on_each_side=2, on_ends=1))

    return render(
        request,
        "crate/search.html",
        {
            "songs": songs,
            "q": q,
            "sort_choices": SORT_CHOICES,
            "current_sort": sort,
            "current_dir": direction,
            "web_results": web_results,
            "web_page": web_page,
            "page_range": page_range,
            "web_error": web_error,
        },
    )


#######################################
# Edit song details
#######################################


@login_required
def edit_song(request, song_id):
    """Edit a song or provide the form to do so.

    Takes in a song id as context"""
    song = get_object_or_404(Song, id=song_id, user=request.user)
    if request.method == "POST":
        form = EditSongForm(request.POST, request.FILES, instance=song)
        if form.is_valid():
            form.save()
            messages.success(request, "Song details updated.")
            return redirect("song_list")
    else:
        form = EditSongForm(instance=song)
    return render(request, "crate/edit_song.html", {"form": form, "song": song})


#######################################
# Delete account
#######################################


@require_POST
@login_required
def delete_account(request):
    """Delete an account or provide the form to do so.

    Part of the account view"""
    form = DeleteAccountForm(request.POST, user=request.user)

    if form.is_valid():
        user = request.user
        user.delete()
        logout(request)
        return redirect("home")

    return render(
        request,
        "crate/my_account.html",
        {
            "form": None,
            "delete_form": form,
        },
        status=400,
    )
