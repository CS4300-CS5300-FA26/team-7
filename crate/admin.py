"""Django admin registrations for Crate's Song and Playlist models."""

from django.contrib import admin

from .models import Playlist, Song


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    """Admin view for songs; duration fields are read-only."""

    # Duration comes from the audio file, so it can't be edited by hand.
    readonly_fields = ("minutes", "seconds")
    list_display = ("title", "artist", "user", "genre", "minutes", "seconds")
    list_filter = ("user",)


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    """Admin view for playlists, filterable by owner."""

    list_display = ("name", "user", "created_at")
    list_filter = ("user",)
