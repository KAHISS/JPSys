from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required


@login_required(login_url='users:login', redirect_field_name='next')
def chips_sales_list(request):
    # A tela de vendas de chip fica no app de vendas.
    return redirect('sales:promoters_sales_list')
