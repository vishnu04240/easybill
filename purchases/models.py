from django.db import models
from products.models import Product


class Vendor(models.Model):
    name = models.CharField(max_length=255)
    gstin = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    state = models.CharField(max_length=100, blank=True, null=True)
    phone = models.CharField(max_length=15, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)

    def __str__(self):
        return self.name


PO_STATUS = [
    ('draft', 'Draft'),
    ('sent', 'Sent to Vendor'),
    ('received', 'Received'),
    ('cancelled', 'Cancelled'),
]


class PurchaseOrder(models.Model):
    po_number = models.CharField(max_length=50, unique=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name='purchase_orders')
    date = models.DateField()
    expected_delivery = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=PO_STATUS, default='draft')
    notes = models.TextField(blank=True, null=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def save(self, *args, **kwargs):
        if not self.po_number:
            last = PurchaseOrder.objects.order_by('-id').first()
            if last and last.po_number:
                try:
                    last_num = int(last.po_number.split('-')[-1])
                    self.po_number = f"PO-{last_num + 1:03d}"
                except ValueError:
                    self.po_number = "PO-001"
            else:
                self.po_number = "PO-001"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.po_number


class PurchaseOrderItem(models.Model):
    po = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    rate = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.po} - {self.product}"