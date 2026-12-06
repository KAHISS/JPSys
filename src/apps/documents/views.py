from django.shortcuts import get_object_or_404, render
from django.utils.safestring import mark_safe

from .models import LegalDocument
from .utils import sanitize_document_content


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
