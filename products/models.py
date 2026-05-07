from django.db import models

GST_RATES = [
    (0, '0%'),
    (5, '5%'),
    (12, '12%'),
    (18, '18%'),
    (28, '28%'),
]

class Product(models.Model):
    name = models.CharField(max_length=255)
    hsn_code = models.CharField(max_length=20)
    unit = models.CharField(max_length=20)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, choices=GST_RATES)
    stock = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    low_stock_alert = models.DecimalField(max_digits=10, decimal_places=2, default=10)

    def __str__(self):
        return self.name

    def is_low_stock(self):
        return self.stock <= self.low_stock_alert

    def is_out_of_stock(self):
        return self.stock <= 0


class StockEntry(models.Model):
    ENTRY_TYPES = [
        ('add', 'Stock Added'),
        ('reduce', 'Stock Reduced'),
        ('return', 'Stock Returned'),
    ]
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='stock_entries')
    entry_type = models.CharField(max_length=20, choices=ENTRY_TYPES)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    note = models.TextField(blank=True, null=True)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return f"{self.product.name} - {self.entry_type} - {self.quantity}"