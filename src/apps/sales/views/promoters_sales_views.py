from django.http import Http404, JsonResponse
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect
from django.shortcuts import render
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from utils.pagination import make_pagination
from utils.reporting_metrics import get_promoters_sales_metrics
from apps.sales.forms import PromoterSaleForm
from apps.sales.models import ChipSale
from apps.inventory.models import PromoterStock
from apps.sales.filters import ChipSaleFilter
from django.db import transaction
from django.db.models import F

User = get_user_model()

PER_PAGE = 10


def _can_sell_chips(user):
    """Admins (superusuários) e promotores podem registrar e editar vendas de chip."""
    return user.is_superuser or user.type == User.Type.PROMOTER


def _parse_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@login_required(login_url='users:login', redirect_field_name='next')
def promoters_sales_list(request):
    if not _can_sell_chips(request.user):
        messages.error(
            request, f"Você está logado como {request.user.username}, mas precisa ser um administrador ou promotor para acessar esta página.")
        return redirect('users:login')

    promoters_sales = User.objects.filter(
        type="promoter").order_by("-first_name")

    if request.user.is_superuser:
        queryset = ChipSale.objects.all().order_by('-created_at')
    else:
        queryset = ChipSale.objects.filter(
            promoter=request.user).order_by('-created_at')

    promoter_sale_filter = ChipSaleFilter(request.GET, queryset=queryset)

    sales, pagination_range = make_pagination(
        request, promoter_sale_filter.qs, PER_PAGE)

    metrics = get_promoters_sales_metrics(promoter_sale_filter.qs)

    get_copy = request.GET.copy()

    if 'page' in get_copy:
        del get_copy['page']

    additional_url_query = '&' + get_copy.urlencode() if get_copy else ''

    return render(request, 'sales/pages/promoters_sales.html', context={
        'page_title': 'Busca Avançada',
        'pagination_range': pagination_range,
        'objects': sales,
        'additional_url_query': additional_url_query,
        'promoters_sales_active': 'bg-amber-500 text-black font-semibold',
        'filter': promoter_sale_filter,
        "title": "Vendas de Chip",
        "page": "sales",
        'promoters_sales': promoters_sales,
        'total_sales_count': metrics['total_sales'] or 0,
        'total_revenue': metrics['revenue_sum'] or 0.00,
        'total_service_fee': metrics['service_fee_sum'] or 0.00,
        'total_services_count': metrics['services_count'] or 0,
        'total_commission': metrics['total_commission_sum'] or 0.00,
    })


@login_required(login_url='users:login', redirect_field_name='next')
def promoter_sale_form_view(request, pk=None):
    if not _can_sell_chips(request.user):
        raise Http404("Você não tem acesso a essa página")

    if pk:
        promoter_sale = get_object_or_404(ChipSale, id=pk)
        # Promotores só editam as próprias vendas; admins editam qualquer uma.
        if not request.user.is_superuser and promoter_sale.promoter_id != request.user.id:
            raise Http404("Você não tem permissão para editar esta venda")
        owner = promoter_sale.promoter
        original_stock_id = promoter_sale.product_id
        original_service = promoter_sale.service
        title = f"Editar Venda - {promoter_sale.id}#"
        path = f"Venda de chips > Editar Venda > {promoter_sale.id}"
        action = 'update'
        form_action = reverse('sales:update_promoter_sale', args=[promoter_sale.id])
    else:
        promoter_sale = None
        owner = request.user
        original_stock_id = None
        original_service = False
        title = "Registrar Venda"
        path = "Venda de chips > Registrar Venda"
        action = 'create'
        form_action = reverse('sales:create_promoter_sale')

    # O chip vendido sempre sai do estoque de quem fez a venda.
    products = PromoterStock.objects.filter(
        promoter=owner).select_related('product').order_by('product__description')

    form = PromoterSaleForm(request.POST or None,
                            request.FILES or None, instance=promoter_sale)
    selected_stock_id = original_stock_id

    if request.method == 'POST':
        selected_stock_id = _parse_id(request.POST.get("id_product"))
        if not products.filter(id=selected_stock_id).exists():
            form.add_error(None, "Selecione um chip do seu estoque.")

        if form.is_valid():
            stock_changed = selected_stock_id != original_stock_id
            out_of_stock = False

            with transaction.atomic():
                stock = PromoterStock.objects.select_for_update().get(
                    id=selected_stock_id)

                if stock_changed:
                    if stock.quantity <= 0:
                        out_of_stock = True
                    else:
                        PromoterStock.objects.filter(id=stock.id).update(
                            quantity=F('quantity') - 1)
                        if original_stock_id:
                            PromoterStock.objects.filter(id=original_stock_id).update(
                                quantity=F('quantity') + 1)

                if not out_of_stock:
                    sale = form.save(commit=False)
                    sale.product = stock
                    sale.promoter = owner
                    if stock_changed:
                        sale.price_sold = stock.sale_price

                    if not sale.service:
                        sale.service_fee_sold = 0
                    elif stock_changed or not original_service:
                        sale.service_fee_sold = stock.service_fee

                    sale.save()

            if out_of_stock:
                messages.error(request, "Produto esgotado")
            else:
                messages.success(
                    request, f"Venda {'atualizada' if pk else 'registrada'} com sucesso!")
                return redirect('sales:promoters_sales_list')
        else:
            messages.error(
                request, f"Erro ao {'atualizar' if pk else 'registrar'} venda. Verifique os dados e tente novamente.")
            for error in form.non_field_errors():
                messages.error(request, error)

    return render(request, 'sales/pages/promoter_sale_form.html',
                  context={
                      "section": "sale",
                      "form": form,
                      "title": title,
                      "path": path,
                      "action": action,
                      "form_action": form_action,
                      'promoters_sales_active': 'bg-amber-500 text-black font-semibold',
                      "indentifier": promoter_sale.id if promoter_sale else None,
                      "products": products,
                      "selected_stock_id": selected_stock_id,
                      "back_url": reverse('sales:promoters_sales_list'),
                      "page": "sale_form"
                  })


@login_required(login_url='users:login', redirect_field_name='next')
def delete_promoter_sale(request, pk):
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para deletar vendas")

    sale = get_object_or_404(ChipSale, id=pk)
    sale_id = sale.id

    with transaction.atomic():
        PromoterStock.objects.filter(id=sale.product_id).update(
            quantity=F('quantity') + 1)
        sale.delete()

    messages.success(request, f"Venda {sale_id}# deletada com sucesso")

    return redirect("sales:promoters_sales_list")


@login_required(login_url='users:login', redirect_field_name='next')
def get_stock_price(request):
    if not _can_sell_chips(request.user):
        raise Http404("Você não tem acesso a essa página")

    stocks = PromoterStock.objects.all()
    if not request.user.is_superuser:
        stocks = stocks.filter(promoter=request.user)

    stock = stocks.filter(id=_parse_id(request.GET.get('stock_id'))).first()
    if stock:
        return JsonResponse({
            'success': True,
            'price': float(stock.sale_price),
            'fee': float(stock.service_fee)
        })

    # Se der erro ou não achar, retorna zerado
    return JsonResponse({'success': False, 'price': 0.0, 'fee': 0.0})
