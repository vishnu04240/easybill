from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from customers.models import Customer
from products.models import Product
from invoices.models import Invoice
from payments.models import Payment
from django.db.models import Sum

@login_required
def dashboard(request):
    from django.utils import timezone
    today = timezone.now().date()

    # Auto update overdue status
    overdue_invoices = Invoice.objects.filter(
        status='sent',
        due_date__lt=today
    )
    for invoice in overdue_invoices:
        invoice.status = 'overdue'
        invoice.save()

    # Counts
    total_customers = Customer.objects.count()
    total_products = Product.objects.count()
    total_invoices = Invoice.objects.count()
    paid_invoices = Invoice.objects.filter(status='paid').count()
    unpaid_invoices = Invoice.objects.filter(status='sent').count()
    overdue_invoices = Invoice.objects.filter(status='overdue').count()

    # Revenue
    total_revenue = Payment.objects.aggregate(Sum('amount'))['amount__sum'] or 0
    pending_amount = Invoice.objects.filter(
        status__in=['sent', 'overdue']
    ).aggregate(Sum('grand_total'))['grand_total__sum'] or 0

    # Recent invoices
    recent_invoices = Invoice.objects.all().order_by('-date')[:5]

    context = {
        'total_customers': total_customers,
        'total_products': total_products,
        'total_invoices': total_invoices,
        'paid_invoices': paid_invoices,
        'unpaid_invoices': unpaid_invoices,
        'overdue_invoices': overdue_invoices,
        'total_revenue': total_revenue,
        'pending_amount': pending_amount,
        'recent_invoices': recent_invoices,
    }
    return render(request, 'dashboard/dashboard.html', context)