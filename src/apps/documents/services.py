from django.db.models import Exists, OuterRef

from .models import DocumentSignature, LegalDocument


def get_pending_documents(user):
    current_signatures = DocumentSignature.objects.filter(
        document_id=OuterRef('pk'),
        user=user,
        is_revoked=False,
    )
    return (
        LegalDocument.objects
        .filter(is_active=True)
        .annotate(has_current_signature=Exists(current_signatures))
        .filter(has_current_signature=False)
        .order_by('document_type', 'title', '-updated_at')
    )
