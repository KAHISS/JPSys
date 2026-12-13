import django_filters
from django.db.models import Q
from django.contrib.auth import get_user_model
from apps.sales.models import ChipSale

User = get_user_model()

class ChipSaleFilter(django_filters.FilterSet):
    # Busca customizada por ICCID, descrição do chip ou promotor
    search = django_filters.CharFilter(
        method='custom_search',
        label='Buscar (ICCID, chip ou promotor)'
    )

    service = django_filters.ChoiceFilter(
        label='Teve cadastro?',
        choices=[
            ('', 'Todos'),
            ('True', 'Sim'),
            ('False', 'Não')
        ],
        method='filter_service'
    )

    promoter = django_filters.ModelChoiceFilter(
        queryset=User.objects.filter(type__in=['admin', 'promoter'], is_active=True),
        empty_label="Todos os Promotores",
    )

    def filter_service(self, queryset, name, value):
        if value == 'True':
            return queryset.filter(service=True)
        elif value == 'False':
            return queryset.filter(service=False)
        return queryset

    # Filtro por período de data da venda (Muito útil para relatórios)
    start_date = django_filters.DateFilter(
        field_name='created_at',
        lookup_expr='date__gte',
        label='A partir de'
    )
    end_date = django_filters.DateFilter(
        field_name='created_at',
        lookup_expr='date__lte',
        label='Até'
    )

    class Meta:
        model = ChipSale
        fields = ['service', 'promoter']

    def custom_search(self, queryset, name, value):
        value = value.strip()

        return queryset.filter(
            Q(iccid__icontains=value) |
            Q(product__product__description__icontains=value) |
            Q(promoter__first_name__icontains=value) |
            Q(promoter__last_name__icontains=value) |
            Q(promoter__username__icontains=value)
        )
