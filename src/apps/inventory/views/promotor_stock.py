from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect
from django.db import transaction
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from utils.pagination import make_pagination
from utils.reporting_metrics import get_promoters_inventory_metrics
from apps.inventory.models import PromoterStock, Product
from django.http import Http404, JsonResponse
from apps.inventory.filters import PromoterStockFilter
from django.shortcuts import render

User = get_user_model()

PER_PAGE = 10


def _parse_positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _parse_money(value):
    if value in (None, ''):
        return None
    try:
        number = Decimal(str(value).replace(',', '.'))
    except InvalidOperation:
        raise ValueError('Valor monetário inválido.')
    if number < 0:
        raise ValueError('Valores não podem ser negativos.')
    return number


@login_required(login_url='users:login', redirect_field_name='next')
def promoter_inventory_list(request):
    # 1. Verifica permissão
    if not (request.user.is_superuser or request.user.type == User.Type.PROMOTER):
        messages.error(
            request, f"Você está logado como {request.user.username}, mas precisa ser um administrador ou promotor para acessar esta página.")
        return redirect('users:login')

    if request.user.is_superuser:
        queryset = PromoterStock.objects.all().order_by('-created_at')
    else:
        queryset = PromoterStock.objects.filter(
            promoter=request.user).order_by('-created_at')

    product_filter = PromoterStockFilter(request.GET, queryset=queryset)

    products, pagination_range = make_pagination(
        request, product_filter.qs, PER_PAGE)

    metrics = get_promoters_inventory_metrics(product_filter.qs)

    get_copy = request.GET.copy()

    if 'page' in get_copy:
        del get_copy['page']

    additional_url_query = '&' + get_copy.urlencode() if get_copy else ''

    return render(request, 'inventory/pages/promoter_inventory.html', context={
        'page_title': 'Busca Avançada',
        'pagination_range': pagination_range,
        'objects': products,
        'additional_url_query': additional_url_query,
        'promoter_inventory_active': 'bg-amber-500 text-black font-semibold',
        'filter': product_filter,
        "title": "Estoque de promotores",
        "page": "inventory",
        'total_promoters_with_stock': metrics['unique_promoters'] or 0,
        'total_chips_in_hand': metrics['total_units'] or 0,
        'total_products': metrics['total_products'] or 0,
        'total_potential_revenue': metrics['potential_revenue'] or 0.00,
        'total_potential_revenue_with_service': metrics['potential_revenue_with_service'] or 0,
    })


@login_required(login_url='users:login', redirect_field_name='next')
def promotor_stock_view(request):
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para acessar esta página.")

    quantity = _parse_positive_int(request.POST.get('quantity'))
    if quantity is None:
        messages.error(request, 'A quantidade deve ser maior que zero.')
        return redirect('inventory:inventory_list')

    try:
        sale_price = _parse_money(request.POST.get('sale_price'))
        service_fee = _parse_money(request.POST.get('service_fee'))
    except ValueError as e:
        messages.error(request, str(e))
        return redirect('inventory:inventory_list')

    promoter = get_object_or_404(
        User,
        id=request.POST.get('promoter_id') or 0,
        type__in=[User.Type.ADMIN, User.Type.PROMOTER],
    )

    with transaction.atomic():
        product = get_object_or_404(
            Product.objects.select_for_update(),
            id=request.POST.get('product_id') or 0,
            type=Product.Type.CHIP,
        )

        if product.stock_quantity < quantity:
            messages.error(
                request, 'Estoque insuficiente no inventário central.')
            return redirect('inventory:inventory_list')

        # 1. Desconta do inventário principal
        product.stock_quantity -= quantity
        product.save(update_fields=['stock_quantity', 'updated_at'])

        # 2. Adiciona ao estoque do promotor
        promoter_stock, created = PromoterStock.objects.select_for_update().get_or_create(
            promoter=promoter,
            product=product,
            defaults={
                'quantity': 0,
                'sale_price': sale_price or Decimal('0.00'),
                'service_fee': service_fee or Decimal('0.00'),
            }
        )

        promoter_stock.quantity += quantity
        if sale_price is not None:
            promoter_stock.sale_price = sale_price
        if service_fee is not None:
            promoter_stock.service_fee = service_fee
        promoter_stock.save()

    messages.success(
        request, f'{quantity}x {product.description} transferidos para {promoter.first_name or promoter.username}!')

    return redirect('inventory:inventory_list')


@login_required(login_url='users:login', redirect_field_name='next')
def check_promoter_stock(request):
    if not request.user.is_superuser:
        raise Http404("Você não tem permissão para acessar esta página.")

    product_id = request.GET.get('product_id')
    promoter_id = request.GET.get('promoter_id')

    if product_id and promoter_id:
        stock = PromoterStock.objects.filter(
            product_id=product_id, promoter_id=promoter_id).first()

        if stock:
            return JsonResponse({'exists': True, 'sale_price': stock.sale_price, 'service_fee': stock.service_fee})

        product = get_object_or_404(Product, id=product_id)
        return JsonResponse({'exists': False, 'sale_price': product.sale_price})

    return JsonResponse({'exists': False})


@login_required(login_url='users:login', redirect_field_name='next')
def return_to_inventory_view(request):
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para acessar esta página.")

    qty_to_return = _parse_positive_int(request.POST.get('quantity'))
    if qty_to_return is None:
        messages.error(request, "A quantidade a devolver deve ser maior que zero.")
        return redirect('inventory:promoter_inventory_list')

    with transaction.atomic():
        promoter_stock = get_object_or_404(
            PromoterStock.objects.select_for_update(),
            id=request.POST.get('stock_id') or 0,
        )
        product = Product.objects.select_for_update().get(
            id=promoter_stock.product_id)

        if qty_to_return > promoter_stock.quantity:
            messages.error(request, "Quantidade inválida para retorno.")
            return redirect('inventory:promoter_inventory_list')

        promoter_stock.quantity -= qty_to_return
        promoter_stock.save(update_fields=['quantity', 'updated_at'])

        product.stock_quantity += qty_to_return
        product.save(update_fields=['stock_quantity', 'updated_at'])

    messages.success(
        request, f"Sucesso! {qty_to_return} unidades de {product.description} retornaram ao Estoque Central.")

    return redirect('inventory:promoter_inventory_list')
