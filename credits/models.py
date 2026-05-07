from django.db import models
from customers.models import Customer
from invoices.models import Invoice


class CustomerCredit(models.Model):
    customer = models.OneToOneField(
        Customer,
        on_delete=models.CASCADE,
        related_name='credit'
    )
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.customer.name} - ₹{self.balance}"


class CreditTransaction(models.Model):
    TYPES = [
        ('credited', 'Credited'),
        ('used', 'Used'),
        ('refunded', 'Refunded'),
    ]
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name='credit_transactions'
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_type = models.CharField(max_length=20, choices=TYPES)
    note = models.TextField(blank=True, null=True)
    date = models.DateField(auto_now_add=True)
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='credit_transactions'
    )

    def __str__(self):
        return f"{self.customer.name} - {self.transaction_type} - ₹{self.amount}"