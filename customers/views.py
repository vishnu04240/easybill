from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect
from .models import Customer
from .forms import CustomerForm
from django.db.models import Min, Max, Count, Sum, Q
from django.utils import timezone
from invoices.models import Invoice
import datetime


@login_required
def customer_list(request):
    from django.db import models
    customers = Customer.objects.all()

    search = request.GET.get('search', '')
    if search:
        customers = customers.filter(
            models.Q(name__icontains=search) |
            models.Q(gstin__icontains=search) |
            models.Q(city__icontains=search) |
            models.Q(email__icontains=search)
        )

    return render(request, 'customers/customer_list.html', {
        'customers': customers,
        'search': search,
    })

@login_required
def customer_add(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('customer_list')
    else:
        form = CustomerForm()
    return render(request, 'customers/customer_form.html', {'form': form})

@login_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            return redirect('customer_list')
    else:
        form = CustomerForm(instance=customer)
    return render(request, 'customers/customer_form.html', {'form': form})

@login_required
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    
    has_invoices = customer.invoice_set.exists()
    has_quotations = customer.quotation_set.exists()
    has_bulk_payments = customer.bulkpayment_set.exists()
    
    can_delete = not has_invoices and not has_quotations and not has_bulk_payments

    if request.method == 'POST':
        if can_delete:
            customer.delete()
            return redirect('customer_list')
        # if cannot delete just fall through to template with error

    return render(request, 'customers/customer_confirm_delete.html', {
        'customer': customer,
        'error': not can_delete,
        'invoice_count': customer.invoice_set.count(),
        'quotation_count': customer.quotation_set.count(),
        'bulk_payment_count': customer.bulkpayment_set.count(),
    })
    


@login_required
def customer_analytics(request):
    # Get filter parameters
    filter_type = request.GET.get('filter_type', 'year')
    year = request.GET.get('year', str(timezone.now().year))
    month = request.GET.get('month', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    segment = request.GET.get('segment', 'all')

    # Build date range based on filter type
    today = timezone.now().date()

    if filter_type == 'year' and year:
        period_start = datetime.date(int(year), 1, 1)
        period_end = datetime.date(int(year), 12, 31)
        period_label = year

    elif filter_type == 'month' and month:
        year_val, month_val = month.split('-')
        period_start = datetime.date(int(year_val), int(month_val), 1)
        import calendar
        last_day = calendar.monthrange(int(year_val), int(month_val))[1]
        period_end = datetime.date(int(year_val), int(month_val), last_day)
        period_label = datetime.date(int(year_val), int(month_val), 1).strftime('%B %Y')

    elif filter_type == 'custom' and date_from and date_to:
        period_start = datetime.date.fromisoformat(date_from)
        period_end = datetime.date.fromisoformat(date_to)
        period_label = f"{date_from} to {date_to}"

    else:
        period_start = datetime.date(today.year, 1, 1)
        period_end = datetime.date(today.year, 12, 31)
        period_label = str(today.year)

    # Get all customers with invoice stats
    all_customers = Customer.objects.annotate(
        first_invoice_date=Min('invoice__date'),
        last_invoice_date=Max('invoice__date'),
        total_invoices=Count('invoice'),
        total_revenue=Sum('invoice__grand_total'),
    )

    # Segment customers
    new_customers = []
    churned_customers = []
    active_customers = []
    at_risk_customers = []

    six_months_ago = today - datetime.timedelta(days=180)

    for customer in all_customers:
        if not customer.first_invoice_date:
            continue

        # Has invoice in current period
        has_invoice_in_period = Invoice.objects.filter(
            customer=customer,
            date__gte=period_start,
            date__lte=period_end
        ).exists()

        # Has invoice before current period
        has_invoice_before_period = Invoice.objects.filter(
            customer=customer,
            date__lt=period_start
        ).exists()

        # Revenue in period
        period_revenue = Invoice.objects.filter(
            customer=customer,
            date__gte=period_start,
            date__lte=period_end
        ).aggregate(total=Sum('grand_total'))['total'] or 0

        # Invoice count in period
        period_invoice_count = Invoice.objects.filter(
            customer=customer,
            date__gte=period_start,
            date__lte=period_end
        ).count()

        customer_data = {
            'customer': customer,
            'first_invoice_date': customer.first_invoice_date,
            'last_invoice_date': customer.last_invoice_date,
            'total_invoices': customer.total_invoices,
            'total_revenue': customer.total_revenue or 0,
            'period_revenue': period_revenue,
            'period_invoice_count': period_invoice_count,
        }

        # New customer — first invoice is in current period
        if has_invoice_in_period and not has_invoice_before_period:
            new_customers.append(customer_data)

        # Active customer — has invoice in period
        if has_invoice_in_period:
            active_customers.append(customer_data)

        # Churned customer — had invoice before period but not in period
        if has_invoice_before_period and not has_invoice_in_period:
            churned_customers.append(customer_data)

        # At risk — last invoice more than 6 months ago
        if customer.last_invoice_date and customer.last_invoice_date < six_months_ago:
            at_risk_customers.append(customer_data)

    # Filter by segment
    if segment == 'new':
        results = new_customers
    elif segment == 'churned':
        results = churned_customers
    elif segment == 'active':
        results = active_customers
    elif segment == 'at_risk':
        results = at_risk_customers
    else:
        results = active_customers  # default show active

    # Available years for dropdown
    years = Invoice.objects.dates('date', 'year', order='DESC')
    year_list = [d.year for d in years]

    context = {
        'results': results,
        'segment': segment,
        'filter_type': filter_type,
        'year': year,
        'month': month,
        'date_from': date_from,
        'date_to': date_to,
        'period_label': period_label,
        'year_list': year_list,
        'new_count': len(new_customers),
        'active_count': len(active_customers),
        'churned_count': len(churned_customers),
        'at_risk_count': len(at_risk_customers),
    }
    return render(request, 'customers/customer_analytics.html', context)