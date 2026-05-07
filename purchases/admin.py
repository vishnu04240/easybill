from django.contrib import admin
from .models import Vendor, PurchaseOrder, PurchaseOrderItem

admin.site.register(Vendor)
admin.site.register(PurchaseOrder)
admin.site.register(PurchaseOrderItem)