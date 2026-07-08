from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import UserProfile


class CustomUserCreationForm(UserCreationForm):
    # Email field যোগ করা হলো — password reset এর জন্য আবশ্যক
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

        for field in self.fields.values():
            field.help_text = None
            field.widget.attrs.update({
                'class': 'form-control',
            })

        # placeholder গুলো বাংলায়
        self.fields['username'].widget.attrs['placeholder'] = 'ইউজারনেম দিন'
        self.fields['username'].label = 'ইউজারনেম'
        self.fields['email'].widget.attrs['placeholder'] = 'আপনার ইমেইল দিন'
        self.fields['password1'].widget.attrs['placeholder'] = 'পাসওয়ার্ড দিন'
        self.fields['password1'].label = 'পাসওয়ার্ড'
        self.fields['password2'].widget.attrs['placeholder'] = 'পাসওয়ার্ড নিশ্চিত করুন'
        self.fields['password2'].label = 'পাসওয়ার্ড নিশ্চিত করুন'

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['username', 'email', 'password1', 'password2']

