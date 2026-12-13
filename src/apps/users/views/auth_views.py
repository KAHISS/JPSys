from django.shortcuts import render, redirect
from django.http import Http404
from django.contrib import messages
from django.db import transaction
from apps.users.forms import LoginForm
from django.urls import reverse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str
from apps.users.forms import RegisterForm
from apps.users.utils import email_verification_token, send_verification_email
from apps.users import login_throttle
from apps.documents.models import DocumentSignature, LegalDocument
from django.contrib.auth import get_user_model


User = get_user_model()


def _render_register_page(request, form, legal_documents=None):
    if legal_documents is None:
        legal_documents = list(
            LegalDocument.objects.filter(is_active=True).order_by(
                'document_type', 'title', '-updated_at'
            )
        )

    return render(request, 'users/pages/register.html', {
        'form': form,
        'form_action': reverse('users:register_create'),
        'legal_documents': legal_documents,
    })


def register_view(request):
    return _render_register_page(request, RegisterForm())


def register_create(request):
    if not request.POST:
        raise Http404("No POST data found.")

    form = RegisterForm(request.POST)
    legal_documents = list(
        LegalDocument.objects.filter(is_active=True).order_by(
            'document_type', 'title', '-updated_at'
        )
    )

    if not legal_documents:
        messages.error(
            request,
            'O cadastro está temporariamente indisponível: os documentos legais ainda não foram publicados.'
        )
        return _render_register_page(request, form, legal_documents)

    submitted_document_ids = request.POST.getlist('legal_document_ids')
    active_document_ids = {str(document.pk) for document in legal_documents}
    if (
        len(submitted_document_ids) != len(active_document_ids)
        or set(submitted_document_ids) != active_document_ids
    ):
        messages.error(
            request,
            'Os documentos legais foram atualizados. Confira a versão atual antes de concordar.'
        )
        return _render_register_page(request, form, legal_documents)

    if form.is_valid():
        with transaction.atomic():
            user = form.save(commit=False)
            user.type = User.Type.CLIENT
            user.save()
            DocumentSignature.objects.bulk_create([
                DocumentSignature(
                    document=document,
                    user=user,
                    ip_address=request.META.get('REMOTE_ADDR') or None,
                    user_agent=request.META.get('HTTP_USER_AGENT', ''),
                )
                for document in legal_documents
            ])

        send_verification_email(request, user)
        messages.success(
            request,
            'Cadastro realizado! Verifique seu email para ativar sua conta.'
        )
        return redirect(reverse('catalog:catalog_list'))
    else:
        for error in form.errors.values():
            messages.error(request, error.as_text())
        return _render_register_page(request, form, legal_documents)


def verify_email_view(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    # Só ativa contas que ainda aguardam a primeira confirmação. Uma conta que
    # já fez login e está inativa foi desativada por um administrador.
    if (
        user is not None
        and user.last_login is None
        and email_verification_token.check_token(user, token)
    ):
        user.is_active = True
        user.save(update_fields=['is_active'])
        messages.success(request, 'Email confirmado com sucesso! Faça login.')
    else:
        messages.error(request, 'Link de confirmação inválido ou expirado.')

    return redirect(reverse('users:login'))


def resend_verification_view(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        user = User.objects.filter(
            email__iexact=email,
            is_active=False,
            last_login__isnull=True,
        ).first()
        if user:
            send_verification_email(request, user)
        messages.success(
            request,
            'Se o email existir e a conta ainda estiver pendente, enviaremos um novo link de confirmação.',
        )
        return redirect(reverse('users:login'))

    return render(request, 'users/pages/resend_verification.html')


def login_view(request):
    form = LoginForm()
    return render(request, 'users/pages/login.html', {
        'form': form,
        'form_action': reverse('users:login_create')
    })


def _too_many_attempts_message():
    return (
        'Muitas tentativas de login sem sucesso. Tente novamente em '
        f'{login_throttle.lockout_minutes()} minutos ou redefina sua senha.'
    )


def login_create(request):
    if not request.POST:
        raise Http404("No POST data found.")

    form = LoginForm(request.POST)

    if form.is_valid():
        email = form.cleaned_data.get('email')
        password = form.cleaned_data.get('password')

        if login_throttle.is_locked(email):
            messages.error(request, _too_many_attempts_message())
            return redirect(reverse('users:login'))

        authenticate_user = authenticate(
            request,
            email=email,
            password=password
        )

        if authenticate_user is not None:
            messages.success(request, 'Login realizado com sucesso!')
            login(request, authenticate_user)

            next_url = request.POST.get('next') or request.GET.get('next')

            if next_url and url_has_allowed_host_and_scheme(url=next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)

            if request.user.is_superuser:
                return redirect(reverse('inventory:inventory_list'))
            if request.user.type == User.Type.PROMOTER:
                return redirect(reverse('sales:promoters_sales_list'))
            return redirect(reverse('catalog:catalog_list'))

        else:
            # Verifica se a conta existe mas está inativa. Só explica o motivo se a senha estiver certa, para não revelar
            # quais emails têm conta.
            inactive_user = User.objects.filter(
                email__iexact=email, is_active=False).first()
            if inactive_user and not inactive_user.check_password(password):
                inactive_user = None

            if inactive_user and inactive_user.last_login is None:
                messages.error(
                    request, 'Confirme seu email antes de fazer login.')
            elif inactive_user:
                messages.error(
                    request, 'Conta desativada. Fale com o administrador.')
            elif login_throttle.is_locked(email):
                messages.error(request, _too_many_attempts_message())
            else:
                messages.error(request, 'Credenciais inválidas!')
            return redirect(reverse('users:login'))
    else:
        messages.error(request, 'Informe um email válido e a senha.')
        return redirect(reverse('users:login'))


@login_required(login_url='users:login', redirect_field_name='next')
def logout_view(request):
    if not request.POST:
        raise Http404("No POST data found.")

    if request.POST.get('username') != request.user.username:
        return redirect(reverse('users:login'))

    logout(request)
    return redirect(reverse('users:login'))
