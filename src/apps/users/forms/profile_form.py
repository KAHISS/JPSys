from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm

User = get_user_model()

TAILWIND_INPUT_CLASS = 'w-full bg-black/50 border border-zinc-800 text-zinc-100 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-transparent transition-all placeholder-zinc-600'


class ProfileForm(forms.ModelForm):
    """Dados que o próprio usuário pode alterar no perfil.

    O email fica de fora porque o cadastro depende dele estar confirmado.
    """

    # Aceita o telefone com máscara; clean_phone guarda só os dígitos.
    phone = forms.CharField(
        label='Telefone',
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={'placeholder': '(00) 00000-0000'}),
    )

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'phone')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = TAILWIND_INPUT_CLASS

    def clean_phone(self):
        phone = self.cleaned_data.get('phone') or ''
        digits = ''.join(ch for ch in phone if ch.isdigit())
        if phone and len(digits) not in (10, 11):
            raise forms.ValidationError(
                'Informe o telefone com DDD (10 ou 11 dígitos).')
        return digits or None


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = TAILWIND_INPUT_CLASS
