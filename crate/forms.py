from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Song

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

class DeleteAccountForm(forms.Form):
    username = forms.CharField(label="Username")
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
    )
    confirm = forms.BooleanField(
        label="I understand this action cannot be undone."
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_username(self):
        username = self.cleaned_data["username"]
        if username != self.user.get_username():
            raise forms.ValidationError("Enter your username to confirm.")
        return username

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("That password is incorrect.")
        return password