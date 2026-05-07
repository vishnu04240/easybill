from django.urls import path
from . import views

urlpatterns = [
    path('', views.quotation_list, name='quotation_list'),
    path('create/', views.quotation_create, name='quotation_create'),
    path('<int:pk>/', views.quotation_detail, name='quotation_detail'),
    path('<int:pk>/edit/', views.quotation_edit, name='quotation_edit'),
    path('<int:pk>/delete/', views.quotation_delete, name='quotation_delete'),
    path('<int:pk>/convert/', views.quotation_convert, name='quotation_convert'),
    path('<int:pk>/pdf/', views.quotation_pdf, name='quotation_pdf'),
]