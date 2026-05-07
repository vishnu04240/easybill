from django.urls import path
from . import views

urlpatterns = [
    path('', views.company_profile, name='company_profile'),
]