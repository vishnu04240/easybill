from django.urls import path
from . import views

urlpatterns = [
    # Vendor URLs
    path('vendors/', views.vendor_list, name='vendor_list'),
    path('vendors/add/', views.vendor_add, name='vendor_add'),
    path('vendors/<int:pk>/edit/', views.vendor_edit, name='vendor_edit'),
    path('vendors/<int:pk>/delete/', views.vendor_delete, name='vendor_delete'),

    # Purchase Order URLs
    path('', views.po_list, name='po_list'),
    path('create/', views.po_create, name='po_create'),
    path('<int:pk>/', views.po_detail, name='po_detail'),
    path('<int:pk>/edit/', views.po_edit, name='po_edit'),
    path('<int:pk>/delete/', views.po_delete, name='po_delete'),
    path('<int:pk>/receive/', views.po_receive, name='po_receive'),
    path('<int:pk>/cancel/', views.po_cancel, name='po_cancel'),
]