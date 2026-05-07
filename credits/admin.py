from django.contrib import admin
from .models import CustomerCredit, CreditTransaction

admin.site.register(CustomerCredit)
admin.site.register(CreditTransaction)