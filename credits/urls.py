from django.urls import path
from . import views

urlpatterns = [
    path('', views.credit_list, name='credit_list'),
    path('customer/<int:customer_pk>/', views.credit_detail, name='credit_detail'),
    path('apply/<int:invoice_pk>/', views.apply_credit, name='apply_credit'),
    path('refund/<int:customer_pk>/', views.refund_credit, name='refund_credit'),
]