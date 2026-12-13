from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.contrib.auth import get_user_model

User = get_user_model()

TAILWIND_INPUT_CLASS = 'w-full bg-black/50 border border-zinc-800 text-zinc-100 rounded-lg px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-transparent transition-all placeholder-zinc-600'


class UniqueEmailMixin:
    """O login do site é pelo email, então cada conta precisa de um email único."""

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip()
        if not email:
            raise forms.ValidationError('Informe o email: ele é usado para entrar no sistema.')

        duplicates = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError('Já existe uma conta com esse email.')
        return email


class CustomUserCreationForm(UniqueEmailMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            'username', 'email', 'first_name', 'last_name',
            'type', 'document', 'phone', 'comission'
        )
        widgets = {
            'phone': forms.TextInput(attrs={'placeholder': '(00) 00000-0000'}),
            'document': forms.TextInput(attrs={'placeholder': 'Apenas números'}),
            'comission': forms.NumberInput(attrs={'placeholder': '0.00'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = TAILWIND_INPUT_CLASS


class CustomUserChangeForm(UniqueEmailMixin, UserChangeForm):
    class Meta:
        model = User
        fields = (
            'username', 'email', 'first_name', 'last_name',
            'type', 'document', 'phone', 'comission'
        )
        widgets = {
            'phone': forms.TextInput(attrs={'placeholder': '(00) 00000-0000'}),
            'document': forms.TextInput(attrs={'placeholder': 'Apenas números'}),
            'comission': forms.NumberInput(attrs={'placeholder': '0.00'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = TAILWIND_INPUT_CLASS
