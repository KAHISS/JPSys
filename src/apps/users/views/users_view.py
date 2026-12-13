from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import Http404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from apps.users.forms import CustomUserCreationForm, CustomUserChangeForm, AdminSetPasswordForm, ProfileForm, StyledPasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from apps.users.forms.address_form import AddressForm
from apps.users.models.user_models import Address
from utils.pagination import make_pagination
from utils.get_page import _get_previous_page_url
from apps.users.filters import UserFilter
from django.http import JsonResponse
from django.db.models import ProtectedError, Q

User = get_user_model()

PER_PAGE = 10


@login_required(login_url='users:login', redirect_field_name='next')
def users_list(request):
    # 1. Verifica permissão
    if not request.user.is_superuser:
        messages.error(
            request, f"Você está logado como {request.user.username}, mas precisa ser um administrador para acessar esta página.")
        return redirect('users:login')

    queryset = User.objects.all().order_by('-id')

    user_filter = UserFilter(request.GET, queryset=queryset)

    users, pagination_range = make_pagination(
        request, user_filter.qs, PER_PAGE)

    get_copy = request.GET.copy()

    if 'page' in get_copy:
        del get_copy['page']

    additional_url_query = '&' + get_copy.urlencode() if get_copy else ''

    return render(request, 'users/pages/users.html', context={
        'page_title': 'Busca Avançada',
        'pagination_range': pagination_range,
        'objects': users,
        'additional_url_query': additional_url_query,
        'user_active': 'bg-amber-500 text-black font-semibold',
        'filter': user_filter,
        'title': 'Usuários Cadastrados',
        "page": "users"
    })


@login_required(login_url='users:login', redirect_field_name='next')
def user_detail_view(request, pk):
    if not request.user.is_superuser:
        raise Http404("Você não tem permissão para acessar esta página.")

    user = get_object_or_404(User, id=pk)
    address_form = AddressForm()
    address = getattr(user, 'address', None)

    return render(request, 'users/pages/user_detail.html', {
        'page_title': 'Detalhes do usuário',
        'user_active': 'bg-amber-500 text-black font-semibold',
        'page': 'users',
        'user_detail': user,
        'address': address,
        'form': address_form,
        'title': f'Detalhes do Usuário #{user.id}',
    })


@login_required(login_url='users:login', redirect_field_name='next')
def address_form_view(request, user_pk, pk=None):
    # Apenas o próprio usuário ou um administrador pode mexer no endereço.
    if not request.user.is_superuser and request.user.id != user_pk:
        raise Http404("Você não tem permissão para acessar esta página.")

    user_instance = get_object_or_404(User, id=user_pk)
    default_back_url = reverse('catalog:perfil') if user_instance.type == User.Type.CLIENT else reverse(
        'users:user_detail', args=[user_instance.id])
    back_url = _get_previous_page_url(request, default_back_url)

    if request.method == 'POST' and 'delete' in request.POST and pk:
        address_to_delete = get_object_or_404(
            Address, id=pk, user=user_instance)
        address_to_delete.delete()
        messages.success(request, "Endereço excluído com sucesso!")
        return redirect(back_url)

    if pk:
        address_instance = get_object_or_404(
            Address, id=pk, user=user_instance)
        title = f"Editar Endereço - {user_instance.username}"
        path = f"Usuários > Endereços > Editar"
        action = "update"
        indentifier = address_instance.id
        form = AddressForm(request.POST or None, instance=address_instance)
    else:
        # Cada usuário tem um único endereço: se já existir, ele é atualizado.
        address_instance = Address.objects.filter(user=user_instance).first()
        title = f"Novo Endereço - {user_instance.username}"
        path = f"Usuários > Endereços > Novo"
        action = "create"
        indentifier = None
        form = AddressForm(request.POST or None, instance=address_instance)

    if request.method == 'POST' and not 'delete' in request.POST:
        if form.is_valid():
            address = form.save(commit=False)
            address.user = user_instance
            address.save()

            messages.success(
                request, f"Endereço {'atualizado' if pk else 'registrado'} com sucesso!")
            return redirect(back_url)
        else:
            messages.error(
                request, "Erro ao processar o formulário. Verifique os dados fornecidos.")

    # A tela de detalhes é administrativa; os demais usuários voltam ao perfil.
    if not request.user.is_superuser:
        return redirect(back_url)

    return render(request, 'users/pages/user_detail.html', context={
        "section": "users",
        "form": form,
        "title": title,
        "path": path,
        "action": action,
        "indentifier": indentifier,
        "back_url": back_url,
        'user_detail': user_instance,
        'address': getattr(user_instance, 'address', None),
        'user_active': 'bg-amber-500 text-black font-semibold',
        "page": "users-detail"
    })


@login_required(login_url='users:login', redirect_field_name='next')
def delete_account_view(request):
    if not request.POST:
        raise Http404("No POST data found.")

    user = request.user
    username = user.username
    logout_url = reverse('users:login')

    try:
        user.delete()
    except ProtectedError:
        messages.error(
            request,
            'Sua conta possui vendas registradas e não pode ser excluída. '
            'Fale com o administrador.'
        )
        return redirect('catalog:perfil')

    messages.success(request, f'Conta de {username} excluída com sucesso!')
    return redirect(logout_url)


@login_required(login_url='users:login', redirect_field_name='next')
def user_form_view(request, pk=None):
    if not request.user.is_superuser:
        raise Http404("Você não tem permissão para acessar esta página.")

    if request.method == 'POST' and 'delete' in request.POST and pk:
        user_to_delete = get_object_or_404(User, id=pk)

        if user_to_delete == request.user:
            messages.error(
                request, "Você não pode excluir a sua própria conta.")
            return redirect('users:users_list')

        nome_usuario = user_to_delete.username
        try:
            user_to_delete.delete()
        except ProtectedError:
            messages.error(
                request,
                f"Usuário '{nome_usuario}' possui vendas registradas e não pode ser excluído. "
                "Desative a conta em vez de excluí-la."
            )
            return redirect('users:users_list')
        messages.success(
            request, f"Usuário '{nome_usuario}' excluído com sucesso!")
        return redirect('users:users_list')

    if pk:
        # Modo de Edição
        user_instance = get_object_or_404(User, id=pk)
        title = f"Editar Usuário - {user_instance.username}"
        path = f"Usuários > Editar > {user_instance.username}"
        action = "update"
        indentifier = user_instance.id

        form = CustomUserChangeForm(
            request.POST or None, instance=user_instance)
    else:
        # Modo de Criação
        user_instance = None
        title = "Registrar Novo Usuário"
        path = "Usuários > Registrar Usuário"
        action = "create"
        indentifier = None

        form = CustomUserCreationForm(request.POST or None)

    if request.method == 'POST' and not 'delete' in request.POST:
        if form.is_valid():
            user = form.save(commit=False)
            if user.type == User.Type.ADMIN:
                user.is_staff = True
                user.is_superuser = True
            elif user.type == User.Type.PROMOTER:
                user.is_staff = True
                user.is_superuser = False
            elif user.type == User.Type.CLIENT:
                user.is_staff = False
                user.is_superuser = False

            user.save()

            messages.success(
                request, f"Usuário {'atualizado' if pk else 'registrado'} com sucesso!")
            return redirect('users:users_list')
        else:
            messages.error(
                request, "Erro ao processar o formulário. Verifique os dados fornecidos.")

    return render(request, 'users/pages/user_form.html', context={
        "section": "users",  # Para controle do menu lateral ativo
        "form": form,
        "title": title,
        "path": path,
        "action": action,
        "indentifier": indentifier,
        "back_url": reverse('users:users_list'),
        'user_active': 'bg-amber-500 text-black font-semibold',
        "page": "users-form"
    })


@login_required(login_url='users:login', redirect_field_name='next')
def admin_reset_password_view(request, pk):
    if not request.user.is_superuser:
        messages.error(
            request, "Acesso negado. Apenas administradores podem redefinir senhas.")
        return redirect('inventory:promoter_inventory_list')

    target_user = get_object_or_404(User, id=pk)

    if request.method == 'POST':
        form = AdminSetPasswordForm(target_user, request.POST)

        if form.is_valid():
            form.save()
            messages.success(
                request, f'A senha de {target_user.first_name} foi redefinida com sucesso!')
            return redirect('users:users_list')
        else:
            messages.error(
                request, 'Erro ao redefinir a senha. Verifique os dados.')
    else:
        form = AdminSetPasswordForm(target_user)

    context = {
        'form': form,
        'target_user': target_user,
        'title': f'Redefinir Senha: {target_user.first_name}',
        'promoter_inventory_active': 'bg-amber-500 text-black font-semibold',
    }

    return render(request, 'users/pages/alter_password.html', context)


@login_required(login_url='users:login', redirect_field_name='next')
def get_clients_search(request):
    if not request.user.is_superuser or not request.GET:
        return JsonResponse({'results': []})

    query = request.GET.get('q', '')

    if not query:
        return JsonResponse({'results': []})

    clients = User.objects.filter(type__in=[User.Type.CLIENT, User.Type.PROMOTER]).filter(
        Q(username__icontains=query) |
        Q(first_name__icontains=query) |
        Q(phone__icontains=query)
    )[:10]

    results = []

    for client in clients:
        results.append({
            'id': client.id,
            'name': client.get_full_name() or client.username,
            'phone': client.phone or "Sem telefone",
            'document': client.document or "Sem documento"
        })

    return JsonResponse({'results': results})


@login_required(login_url='users:login', redirect_field_name='next')
def profile_edit_view(request):
    form = ProfileForm(request.POST or None, instance=request.user)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Dados atualizados com sucesso!')
            return redirect('catalog:perfil')
        messages.error(request, 'Erro ao atualizar os dados. Verifique os campos.')

    return render(request, 'users/pages/account_form.html', {
        'form': form,
        'title': 'Editar meus dados',
        'description': 'Atualize seu nome e telefone. Para trocar o email, fale com o administrador.',
        'submit_label': 'Salvar alterações',
    })


@login_required(login_url='users:login', redirect_field_name='next')
def password_change_view(request):
    form = StyledPasswordChangeForm(request.user, request.POST or None)

    if request.method == 'POST':
        if form.is_valid():
            user = form.save()
            # Mantém o usuário logado depois da troca de senha.
            update_session_auth_hash(request, user)
            messages.success(request, 'Senha alterada com sucesso!')
            return redirect('catalog:perfil')
        messages.error(request, 'Erro ao alterar a senha. Verifique os campos.')

    return render(request, 'users/pages/account_form.html', {
        'form': form,
        'title': 'Alterar senha',
        'description': 'Informe sua senha atual e escolha uma nova senha.',
        'submit_label': 'Alterar senha',
    })
