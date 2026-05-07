from django.contrib import admin
from .models import Payment, BulkPayment

admin.site.register(Payment)
admin.site.register(BulkPayment)