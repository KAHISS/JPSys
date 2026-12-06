from django.urls import path

from . import views

app_name = 'documents'

urlpatterns = [
    path('<int:pk>/', views.legal_document_detail, name='detail'),
]
