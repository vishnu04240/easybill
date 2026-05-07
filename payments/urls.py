from django.urls import path
from . import views

urlpatterns = [
    path('', views.payment_list, name='payment_list'),
    path('add/<int:invoice_pk>/', views.payment_add, name='payment_add'),
    path('bulk/', views.bulk_payment_add, name='bulk_payment_add'),
    path('bulk/success/<int:pk>/', views.bulk_payment_success, name='bulk_payment_success'),
    path('customer-invoices/', views.get_customer_invoices, name='get_customer_invoices'),
]