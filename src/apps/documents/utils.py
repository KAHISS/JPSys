import nh3


_DOCUMENT_CLEANER = nh3.Cleaner(
    tags={
        'blockquote',
        'br',
        'code',
        'dd',
        'del',
        'dl',
        'dt',
        'em',
        'h1',
        'h2',
        'h3',
        'h4',
        'h5',
        'h6',
        'hr',
        'i',
        'li',
        'ol',
        'p',
        'pre',
        's',
        'strong',
        'sub',
        'sup',
        'table',
        'tbody',
        'td',
        'tfoot',
        'th',
        'thead',
        'tr',
        'u',
        'ul',
    },
    clean_content_tags={'iframe', 'object', 'script', 'style', 'template'},
    attributes={},
    strip_comments=True,
)


def sanitize_document_content(content: str) -> str:
    return _DOCUMENT_CLEANER.clean(content)
