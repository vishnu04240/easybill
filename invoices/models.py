from django.db import models
from django.utils import timezone
from customers.models import Customer
from products.models import Product

STATUS_CHOICES = [
    ('draft', 'Draft'),
    ('sent', 'Sent'),
    ('partial', 'Partial'),
    ('paid', 'Paid'),
    ('overdue', 'Overdue'),
]

class Invoice(models.Model):
    invoice_number = models.CharField(max_length=50, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    date = models.DateField()
    due_date = models.DateField()
    place_of_supply = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    notes = models.TextField(blank=True, null=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_cgst = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_sgst = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_igst = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            last = Invoice.objects.order_by('-id').first()
            if last and last.invoice_number:
                try:
                    last_num = int(last.invoice_number.split('-')[-1])
                    self.invoice_number = f"INV-{last_num + 1:03d}"
                except ValueError:
                    self.invoice_number = "INV-001"
            else:
                self.invoice_number = "INV-001"
        super().save(*args, **kwargs)

    def update_status(self):
        from django.utils import timezone
        total_paid = sum(p.amount for p in self.payments.all())
        today = timezone.now().date()

        if total_paid >= self.grand_total and self.grand_total > 0:
            self.status = 'paid'
        elif total_paid > 0:
            self.status = 'partial'
        elif self.due_date and today > self.due_date:
            self.status = 'overdue'
        else:
            self.status = 'sent'
        self.save()

    def __str__(self):
        return self.invoice_number


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    rate = models.DecimalField(max_digits=10, decimal_places=2)
    taxable_amount = models.DecimalField(max_digits=10, decimal_places=2)
    cgst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    sgst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    igst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.invoice} - {self.product}"