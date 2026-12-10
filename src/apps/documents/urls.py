from django.urls import path

from . import views

app_name = 'documents'

urlpatterns = [
    path('accept/', views.accept_active_documents, name='accept'),
    path('<int:pk>/', views.legal_document_detail, name='detail'),
]
