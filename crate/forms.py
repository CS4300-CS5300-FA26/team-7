"""Forms for song upload/editing, profile editing, signup and account deletion."""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Song, UserProfile


class SongForm(forms.ModelForm):
    """Song upload form (Title, Artist, Genre, Album, File)"""

    class Meta:  # pylint: disable=too-few-public-methods
        """Bind the form to Song and list the upload fields."""

        model = Song
        fields = ["title", "artist", "genre", "album", "audio_file"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The model allows songs without audio (e.g. via admin), but the upload page needs a file.
        self.fields["audio_file"].required = True


class EditSongForm(forms.ModelForm):
    """Edit song form (title, artist, genre, album, year, cover)"""

    class Meta:  # pylint: disable=too-few-public-methods
        """Bind the form to Song and list the editable fields."""

        model = Song
        fields = ["title", "artist", "genre", "album", "year", "cover"]

    def clean_year(self):
        """Reject years that are not four digits."""
        year = self.cleaned_data.get("year")
        if year is not None and not 1000 <= year <= 9999:
            raise forms.ValidationError("Enter a four-digit release year.")
        return year


class EditProfileForm(forms.ModelForm):
    """Form to edit profile."""

    email = forms.EmailField(required=False)

    class Meta:  # pylint: disable=too-few-public-methods
        """Bind the form to UserProfile's display name and image."""

        model = UserProfile
        fields = ("display_name", "image")

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.order_fields(("display_name", "email", "image"))
        self.fields["email"].initial = user.email
        self.fields["image"].error_messages["invalid_image"] = "This file type is not supported."
        self.fields["image"].widget.attrs["accept"] = ".jpg,.jpeg,.png,.gif,.webp,.bmp"

    def clean_email(self):
        """Reject an email already used by another user."""
        email = self.cleaned_data["email"]
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("A user with that email already exists.")
        return email

    def clean_image(self):
        """Reject images that are not JPEG, PNG, GIF, WEBP or BMP."""
        image = self.cleaned_data.get("image")
        supported_formats = {"JPEG", "PNG", "GIF", "WEBP", "BMP"}
        if (
            image
            and getattr(getattr(image, "image", None), "format", None) not in supported_formats
        ):
            raise forms.ValidationError("This file type is not supported.")
        return image

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            self.user.email = self.cleaned_data["email"]
            self.user.save(update_fields=["email"])
        return profile


class EmailUserCreationForm(UserCreationForm):  # pylint: disable=too-many-ancestors
    """Form for signup -- the default user fields + email"""

    # Explicitly define email to make it required (it is optional on the default User model)
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):  # pylint: disable=too-few-public-methods
        """Use the User model with username and email fields."""

        model = User
        fields = ("username", "email")

    def clean_email(self):
        """Reject an email that already belongs to an account."""
        email = self.cleaned_data.get("email")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with that email already exists.")
        return email


class DeleteAccountForm(forms.Form):
    """Delete account verification form

    Fields: username, password, confirm (bool)"""

    username = forms.CharField(label="Username")
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
    )
    confirm = forms.BooleanField(label="I understand this action cannot be undone.")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_username(self):
        """Require the logged-in user's own username as confirmation."""
        username = self.cleaned_data["username"]
        if username != self.user.get_username():
            raise forms.ValidationError("Enter your username to confirm.")
        return username

    def clean_password(self):
        """Require the user's current password."""
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("That password is incorrect.")
        return password
