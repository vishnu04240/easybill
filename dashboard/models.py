from django.db import models

# Create your models here.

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

    def __str__(self):
        return self.name