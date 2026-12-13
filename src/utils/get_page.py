from django.utils.http import url_has_allowed_host_and_scheme


def _get_previous_page_url(request, default_url):
    referer = request.META.get('HTTP_REFERER')
    if referer and url_has_allowed_host_and_scheme(
        url=referer,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return referer
    return default_url
