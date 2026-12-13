from django import forms
from utils.django_forms import add_placeholder

INPUT_CLASS = 'w-full bg-[#1A1D20] border border-gray-700 text-gray-200 text-base rounded-lg focus:ring-2 focus:ring-[#D4AF37] focus:border-transparent block pl-5 p-3 transition-colors outline-none'


class LoginForm(forms.Form):
    email = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(
            attrs={'class': INPUT_CLASS, 'autocomplete': 'email'})
    )
    password = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(
            attrs={'class': INPUT_CLASS, 'autocomplete': 'current-password'})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_placeholder(self.fields['email'], 'Digite seu email')
        add_placeholder(self.fields['password'], 'Digite sua senha')
