from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.shortcuts import redirect
from django.utils.safestring import mark_safe
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .models import DocumentSignature, LegalDocument
from .services import get_pending_documents
from .utils import sanitize_document_content


def _render_acceptance_page(request, pending_documents, next_url=''):
    documents = [
        {
            'document': document,
            'version_token': f'{document.pk}:{document.updated_at.isoformat()}',
        }
        for document in pending_documents
    ]
    return render(request, 'documents/pages/accept_documents.html', {
        'documents': documents,
        'next_url': next_url,
    })


def _safe_next_url(request, next_url):
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


@login_required(login_url='users:login')
def accept_active_documents(request):
    pending_documents = list(get_pending_documents(request.user))
    next_url = request.POST.get('next') or request.GET.get('next', '')

    if not pending_documents:
        return redirect(
            _safe_next_url(request, next_url) or 'catalog:catalog_list'
        )

    if request.method != 'POST':
        return _render_acceptance_page(request, pending_documents, next_url)

    submitted_versions = request.POST.getlist('legal_document_versions')
    expected_versions = {
        f'{document.pk}:{document.updated_at.isoformat()}'
        for document in pending_documents
    }
    if (
        len(submitted_versions) != len(expected_versions)
        or set(submitted_versions) != expected_versions
    ):
        messages.error(
            request,
            'Os documentos foram atualizados. Leia as versões atuais antes de aceitar.'
        )
        return _render_acceptance_page(
            request, list(get_pending_documents(request.user)), next_url
        )

    if request.POST.get('accept_terms') != 'on':
        messages.error(request, 'É necessário marcar o aceite para continuar.')
        return _render_acceptance_page(request, pending_documents, next_url)

    with transaction.atomic():
        current_pending_documents = list(
            get_pending_documents(request.user).select_for_update()
        )
        current_versions = {
            f'{document.pk}:{document.updated_at.isoformat()}'
            for document in current_pending_documents
        }
        if current_versions != expected_versions:
            current_pending_documents = None
        else:
            accepted_at = timezone.now()
            ip_address = request.META.get('REMOTE_ADDR') or None
            user_agent = request.META.get('HTTP_USER_AGENT', '')
            for document in current_pending_documents:
                DocumentSignature.objects.update_or_create(
                    document=document,
                    user=request.user,
                    defaults={
                        'accepted_at': accepted_at,
                        'ip_address': ip_address,
                        'user_agent': user_agent,
                        'is_revoked': False,
                    },
                )

    if current_pending_documents is None:
        messages.error(
            request,
            'Os documentos foram atualizados. Leia as versões atuais antes de aceitar.'
        )
        return _render_acceptance_page(
            request, list(get_pending_documents(request.user)), next_url
        )

    messages.success(request, 'Documentos aceitos com sucesso.')
    return redirect(
        _safe_next_url(request, next_url) or 'catalog:catalog_list'
    )


def legal_document_detail(request, pk):
    document = get_object_or_404(LegalDocument, pk=pk, is_active=True)
    return render(request, 'documents/pages/document.html', {
        'document': document,
        'sanitized_content': mark_safe(
            sanitize_document_content(document.content)
        ),
        'page_title': document.title,
        'allow_acceptance': False,
    })
