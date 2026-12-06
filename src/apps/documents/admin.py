from django.contrib import admin
from .models import DocumentSignature, LegalDocument


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'document_type',
        'version',
        'is_active',
        'updated_at',
    )
    list_display_links = ('title',)
    list_filter = ('document_type', 'is_active')
    search_fields = ('title', 'version', 'content')
    readonly_fields = ('created_at', 'updated_at')
    fields = (
        'title',
        'document_type',
        'version',
        'content',
        'is_active',
        'created_at',
        'updated_at',
    )
    list_per_page = 20
    actions = None

    def has_delete_permission(self, request, obj=None):
        has_permission = super().has_delete_permission(request, obj)
        return has_permission and (obj is None or not obj.signatures.exists())

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == 'content':
            formfield.label = 'Conteúdo (HTML)'
            formfield.help_text = (
                'Digite o conteúdo usando HTML. Tags de formatação como <h2>, '
                '<p>, <strong>, <em>, <ul> e <ol> são permitidas. Links, botões, '
                'scripts, estilos e atributos HTML serão removidos ao salvar.'
            )
            formfield.widget.attrs.update({
                'rows': 30,
                'spellcheck': 'false',
            })
        return formfield


@admin.register(DocumentSignature)
class DocumentSignatureAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'document',
        'accepted_at',
        'ip_address',
        'is_revoked',
    )
    list_display_links = ('user',)
    list_filter = ('document__document_type', 'is_revoked', 'accepted_at')
    search_fields = (
        'user__username',
        'user__email',
        'document__title',
        'document__version',
    )
    readonly_fields = (
        'document',
        'user',
        'ip_address',
        'user_agent',
        'accepted_at',
        'is_revoked',
    )
    fields = readonly_fields
    list_select_related = ('document', 'user')
    list_per_page = 20
    actions = None

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
