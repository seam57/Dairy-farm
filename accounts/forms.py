from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from .models import UserProfile


class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        label='ইমেইল',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'আপনার ইমেইল দিন',
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # সব help_text বাদ দাও
        for field in self.fields.values():
            field.help_text = None
            field.widget.attrs.update({'class': 'form-control'})

        self.fields['username'].widget.attrs['placeholder'] = 'ইউজারনেম দিন (যেমন: seam, seam11)'
        self.fields['username'].label = 'ইউজারনেম'
        self.fields['email'].widget.attrs['placeholder'] = 'আপনার ইমেইল দিন'
        self.fields['password1'].widget.attrs['placeholder'] = 'যেকোনো পাসওয়ার্ড দিন'
        self.fields['password1'].label = 'পাসওয়ার্ড'
        self.fields['password2'].widget.attrs['placeholder'] = 'আবার পাসওয়ার্ড লিখুন'
        self.fields['password2'].label = 'পাসওয়ার্ড নিশ্চিত করুন'

        # ✅ Password validators সরিয়ে দাও
        self.fields['password1'].validators = []
        self.fields['password2'].validators = []

    def clean_username(self):
        # Username সবসময় lowercase এ save
        username = self.cleaned_data.get('username', '').lower().strip()

        # Case-insensitive check
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError(
                f'"{username}" ইউজারনেমটি আগে থেকেই নেওয়া আছে। অন্য নাম চেষ্টা করুন।'
            )
        return username

    def clean_password2(self):
        password1 = self.cleaned_data.get('password1', '')
        password2 = self.cleaned_data.get('password2', '')

        if password1 and password2 and password1 != password2:
            raise ValidationError('দুটি পাসওয়ার্ড মিলছে না। আবার চেষ্টা করুন।')

        if len(password1) < 3:
            raise ValidationError('পাসওয়ার্ড কমপক্ষে ৩ অক্ষরের হতে হবে।')

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['username'].lower()
        user.email = self.cleaned_data['email']
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['username', 'email', 'password1', 'password2']

