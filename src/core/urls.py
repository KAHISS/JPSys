"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from django.conf.urls.static import static
from django.conf import settings
from core import settings

urlpatterns = [
    path('', include('apps.catalog.urls', namespace='catalog')),
    path('admin/', admin.site.urls),
    # O login do sistema fica em users:login; esta rota só redireciona para lá.
    path('accounts/login/', RedirectView.as_view(
        pattern_name='users:login', query_string=True)),
    path('accounts/', include('django.contrib.auth.urls')),
    path('inventory/', include('apps.inventory.urls', namespace='inventory')),
    path('users/', include('apps.users.urls', namespace='users')),
    path('promoters/', include('apps.promoters.urls', namespace='promoters')),
    path('sales/', include('apps.sales.urls', namespace='sales')),
    path('documents/', include('apps.documents.urls', namespace='documents')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL,
                          document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL,
                          document_root=settings.STATIC_ROOT)
