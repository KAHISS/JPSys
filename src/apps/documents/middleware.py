from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse

from .services import get_pending_documents


class LegalDocumentAcceptanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated or self._is_exempt(request):
            return self.get_response(request)

        if get_pending_documents(user).exists():
            accept_url = reverse('documents:accept')
            query_string = urlencode({'next': request.get_full_path()})
            return redirect(f'{accept_url}?{query_string}')

        return self.get_response(request)

    @staticmethod
    def _is_exempt(request):
        for prefix in (settings.STATIC_URL, settings.MEDIA_URL):
            if prefix and request.path_info.startswith(prefix):
                return True

        try:
            match = resolve(request.path_info)
        except Resolver404:
            return False

        if match.url_name == 'logout':
            return True

        return (
            match.namespace == 'documents'
            and match.url_name in {'accept', 'detail'}
        )
