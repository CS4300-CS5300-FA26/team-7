from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Song, UserProfile

class SongForm(forms.ModelForm):
    class Meta:
        model = Song
        fields = ['title', 'artist', 'genre', 'album', 'audio_file']
        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The model allows songs without audio (e.g. via admin), but the upload page needs a file.
        self.fields['audio_file'].required = True

class EditSongForm(forms.ModelForm):
    class Meta:
        model = Song
        fields = ['title', 'artist', 'genre', 'album', 'year', 'cover']

    def clean_year(self):
        year = self.cleaned_data.get('year')
        if year is not None and not 1000 <= year <= 9999:
            raise forms.ValidationError('Enter a four-digit release year.')
        return year


class EditProfileForm(forms.ModelForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = UserProfile
        fields = ("display_name", "image")

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.order_fields(("display_name", "email", "image"))
        self.fields["email"].initial = user.email
        self.fields["image"].error_messages["invalid_image"] = (
            "This file type is not supported."
        )
        self.fields["image"].widget.attrs["accept"] = (
            ".jpg,.jpeg,.png,.gif,.webp,.bmp"
        )

    def clean_email(self):
        email = self.cleaned_data["email"]
        if email and User.objects.filter(email__iexact=email).exclude(
            pk=self.user.pk
        ).exists():
            raise forms.ValidationError(
                "A user with that email already exists."
            )
        return email

    def clean_image(self):
        image = self.cleaned_data.get("image")
        supported_types = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
        if image and "." in image.name:
            extension = "." + image.name.rsplit(".", 1)[-1].lower()
            if extension not in supported_types:
                raise forms.ValidationError(
                    "This file type is not supported."
                )
        return image

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            self.user.email = self.cleaned_data["email"]
            self.user.save(update_fields=["email"])
        return profile

class EmailUserCreationForm(UserCreationForm):
    # Explicitly define email to make it required (it is optional on the default User model)
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


    def clean_email(self):
        email = self.cleaned_data.get("email")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with that email already exists.")
        return email