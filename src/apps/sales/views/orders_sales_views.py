from django.http import Http404, JsonResponse
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect
from django.shortcuts import render
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from utils.pagination import make_pagination
from utils.reporting_metrics import get_orders_sales_metrics
from apps.sales.forms import OrderSaleForm
from apps.sales.models import OrderSale, OrderItem
from apps.inventory.models import PromoterStock, Product
from apps.sales.filters import OrderSaleFilter
from django.db import transaction
from django.db.models import F, Q

User = get_user_model()

PER_PAGE = 10


@login_required(login_url='users:login', redirect_field_name='next')
def orders_sales_list(request):
    orders_sales = User.objects.filter(
        type__in=["client", "promoter"]).order_by("-first_name")

    if request.user.is_superuser:
        queryset = OrderSale.objects.all().order_by('-created_at')
    else:
        queryset = OrderSale.objects.filter(
            client=request.user).order_by('-created_at')

    promoter_sale_filter = OrderSaleFilter(request.GET, queryset=queryset)

    sales, pagination_range = make_pagination(
        request, promoter_sale_filter.qs, PER_PAGE)

    metrics = get_orders_sales_metrics(promoter_sale_filter.qs)

    get_copy = request.GET.copy()

    if 'page' in get_copy:
        del get_copy['page']

    additional_url_query = '&' + get_copy.urlencode() if get_copy else ''

    return render(request, 'sales/pages/orders_sales.html', context={
        'page_title': 'Busca Avançada',
        'pagination_range': pagination_range,
        'objects': sales,
        'additional_url_query': additional_url_query,
        'orders_sales_active': 'bg-amber-500 text-black font-semibold',
        'filter': promoter_sale_filter,
        "title": "Meus Pedidos" if not request.user.is_superuser else "Pedidos de Venda",
        "page": "sales",
        'orders_sales': orders_sales,
        'total_orders_count': metrics['total_orders_count'],
        'total_revenue': metrics['total_revenue'] or 0.00,
        'total_pending': metrics['total_pending'] or 0.00,
        'total_canceled_count': metrics['total_canceled_count'],
    })


def _parse_positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _get_editable_order(request, order_id):
    """Retorna o pedido se o usuário for admin e o pedido não estiver cancelado."""
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para alterar os itens do pedido")

    order = get_object_or_404(OrderSale, id=order_id)
    if order.status == OrderSale.Status.CANCELED:
        messages.error(
            request, "Pedido cancelado não pode ter itens alterados.")
        return None
    return order


def _unit_price_for(product, quantity):
    if quantity < product.wholesale_min_quantity and product.sale_price is not None:
        return product.sale_price
    return product.wholesale_price or product.sale_price or 0


@login_required(login_url='users:login', redirect_field_name='next')
def cancel_order_sale(request, pk):
    # Trava de segurança: apenas admins
    if not request.user.is_superuser or request.method != 'POST':
        messages.error(
            request, "Acesso negado. Apenas administradores podem cancelar pedidos.")
        return redirect('sales:orders_sales_list')

    order = get_object_or_404(OrderSale, id=pk)

    if order.cancel():
        messages.success(
            request, f"Pedido #{order.id} cancelado e produtos devolvidos ao estoque com sucesso!")
    else:
        messages.warning(
            request, f"O Pedido #{order.id} já se encontra cancelado.")

    return redirect('sales:orders_sales_list')


@login_required(login_url='users:login')
def order_sale_detail_view(request, pk):
    if request.user.is_superuser:
        order = get_object_or_404(OrderSale, id=pk)
    else:
        order = get_object_or_404(OrderSale, id=pk, client=request.user)

    if request.method == 'POST':
        if not request.user.is_superuser or order.status == OrderSale.Status.CANCELED:
            messages.error(
                request, "Acesso negado ou pedido trancado para alterações.")
            return redirect('sales:order_resume', pk=order.id)

        previous_status = order.status
        form = OrderSaleForm(request.POST, instance=order)

        if form.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                if order.status == OrderSale.Status.CANCELED:
                    # Cancela pelo mesmo caminho do botão de cancelar, para
                    # devolver os itens ao estoque.
                    order.status = previous_status
                    order.save()
                    order.cancel()
                else:
                    order.save()
            messages.success(
                request, f"Pedido #{order.id} atualizado com sucesso!")
            return redirect('sales:order_resume', pk=order.id)
        else:
            messages.error(
                request, "Erro ao atualizar o pedido. Verifique os dados informados.")

    else:
        if request.user.is_superuser and order.status != OrderSale.Status.CANCELED:
            form = OrderSaleForm(instance=order)
        else:
            form = None

    return render(request, 'sales/pages/order_resume.html', {
        'page_title': 'Resumo do pedido',
        'orders_sales_active': 'bg-amber-500 text-black font-semibold',
        "page": "sales_detail",
        'order': order,
        'form': form,
        'title': f"Detalhes do Pedido #{order.id}",
    })


@login_required(login_url='users:login', redirect_field_name='next')
def update_order_item(request, pk):
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para alterar os itens do pedido")

    item = get_object_or_404(OrderItem, id=pk)
    order = _get_editable_order(request, item.order_id)
    if order is None:
        return redirect("sales:order_resume", item.order_id)

    new_quantity = _parse_positive_int(request.POST.get("quantity"))
    if new_quantity is None:
        messages.error(request, "A quantidade deve ser maior que zero.")
        return redirect("sales:order_resume", order.id)

    try:
        item.quantity = new_quantity
        item.unit_price = _unit_price_for(item.product, new_quantity)
        item.save()
        messages.success(
            request, f"Quantidade do item '{item.product.description}' atualizada para {item.quantity}")
    except ValueError as e:
        messages.error(request, str(e))

    return redirect("sales:order_resume", order.id)


@login_required(login_url='users:login', redirect_field_name='next')
def delete_order_item(request, pk):
    if not request.user.is_superuser or request.method != 'POST':
        raise Http404("Você não tem permissão para alterar os itens do pedido")

    item = get_object_or_404(OrderItem, id=pk)
    order = _get_editable_order(request, item.order_id)
    if order is None:
        return redirect("sales:order_resume", item.order_id)

    description = item.product.description
    with transaction.atomic():
        Product.objects.filter(pk=item.product_id).update(
            stock_quantity=F('stock_quantity') + item.quantity
        )
        item.delete()
        order.save()

    messages.success(
        request, f"Item '{description}' removido do pedido com sucesso!")
    return redirect("sales:order_resume", order.id)


@login_required(login_url='users:login', redirect_field_name='next')
def get_products_search(request):
    if not request.user.is_superuser or not request.GET:
        return JsonResponse({'results': []})

    query = request.GET.get('q', '')

    if not query:
        return JsonResponse({'results': []})

    products = Product.objects.filter(
        Q(description__icontains=query) | Q(barcode__icontains=query)
    )[:10]

    results = []

    for prod in products:
        results.append({
            'id': prod.id,
            'description': prod.description,
            'stock': prod.stock_quantity,
            'price': str(prod.sale_price),
        })

    return JsonResponse({'results': results})


@login_required(login_url='users:login', redirect_field_name='next')
def add_order_item(request, pk):
    order = _get_editable_order(request, pk)
    if order is None:
        return redirect("sales:order_resume", pk=pk)

    quantity = _parse_positive_int(request.POST.get("quantity"))
    if quantity is None:
        messages.error(request, "A quantidade deve ser maior que zero.")
        return redirect("sales:order_resume", pk=order.id)

    product = Product.objects.filter(
        id=_parse_positive_int(request.POST.get("product_id"))).first()
    if product is None:
        messages.error(request, "Selecione um produto válido.")
        return redirect("sales:order_resume", pk=order.id)

    try:
        item = OrderItem.objects.filter(order=order, product=product).first()
        if item is None:
            item = OrderItem(order=order, product=product, quantity=quantity)
        else:
            item.quantity += quantity
        item.unit_price = _unit_price_for(product, item.quantity)
        item.save()

        messages.success(
            request, f"Produto '{product.description}' adicionado ao pedido com sucesso!")
    except ValueError as e:
        messages.error(request, str(e))

    return redirect("sales:order_resume", pk=order.id)
