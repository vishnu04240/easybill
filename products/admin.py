from django.contrib import admin
from .models import Product, StockEntry

admin.site.register(Product)
admin.site.register(StockEntry)