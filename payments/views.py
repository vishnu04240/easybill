from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db import transaction
from .models import Payment, BulkPayment
from .forms import PaymentForm, BulkPaymentForm
from invoices.models import Invoice
from customers.models import Customer
from decimal import Decimal


@login_required
def payment_list(request):
    from django.db.models import Sum
    payments = Payment.objects.all().order_by('-date')
    bulk_payments = BulkPayment.objects.all().order_by('-date')
    total_collected = Payment.objects.aggregate(
        total=Sum('amount'))['total'] or 0
    return render(request, 'payments/payment_list.html', {
        'payments': payments,
        'bulk_payments': bulk_payments,
        'total_collected': total_collected,
    })


@login_required
def payment_add(request, invoice_pk):
    invoice = get_object_or_404(Invoice, pk=invoice_pk)
    if request.method == 'POST':
        form = PaymentForm(request.POST)
        if form.is_valid():
            payment = form.save()

            # Check if overpaid
            total_paid = sum(p.amount for p in invoice.payments.all())
            excess = total_paid - invoice.grand_total

            if excess > 0:
                from credits.models import CustomerCredit, CreditTransaction
                credit, created = CustomerCredit.objects.get_or_create(
                    customer=invoice.customer,
                    defaults={'balance': 0}
                )
                credit.balance += excess
                credit.save()

                CreditTransaction.objects.create(
                    customer=invoice.customer,
                    amount=excess,
                    transaction_type='credited',
                    note=f"Excess payment on {invoice.invoice_number}",
                    invoice=invoice
                )
                request.session['credit_added'] = float(excess)

            invoice.update_status()
            return redirect('invoice_detail', pk=invoice_pk)
    else:
        form = PaymentForm(initial={'invoice': invoice})
    return render(request, 'payments/payment_form.html', {
        'form': form,
        'invoice': invoice
    })


@login_required
def bulk_payment_add(request):
    if request.method == 'POST':
        form = BulkPaymentForm(request.POST)
        if form.is_valid():
            customer = form.cleaned_data['customer']
            total_amount = form.cleaned_data['total_amount']
            date = form.cleaned_data['date']
            payment_mode = form.cleaned_data['payment_mode']
            reference_number = form.cleaned_data['reference_number']

            bulk_payment = form.save()

            invoices = Invoice.objects.filter(
                customer=customer,
                status__in=['sent', 'partial', 'overdue', 'draft']
            ).order_by('date', 'id')

            remaining = Decimal(str(total_amount))

            with transaction.atomic():
                for invoice in invoices:
                    if remaining <= 0:
                        break

                    invoice.refresh_from_db()
                    total_paid_so_far = sum(
                        p.amount for p in invoice.payments.all()
                    )
                    balance_on_invoice = invoice.grand_total - total_paid_so_far

                    if balance_on_invoice <= 0:
                        continue

                    if remaining >= balance_on_invoice:
                        amount_to_pay = balance_on_invoice
                    else:
                        amount_to_pay = remaining

                    Payment.objects.create(
                        invoice=invoice,
                        amount=amount_to_pay,
                        date=date,
                        payment_mode=payment_mode,
                        reference_number=reference_number
                    )

                    remaining -= amount_to_pay
                    invoice.refresh_from_db()
                    invoice.update_status()

                # If remaining amount after all invoices → add to credit
                if remaining > 0:
                    from credits.models import CustomerCredit, CreditTransaction
                    credit, created = CustomerCredit.objects.get_or_create(
                        customer=customer,
                        defaults={'balance': 0}
                    )
                    credit.balance += remaining
                    credit.save()

                    CreditTransaction.objects.create(
                        customer=customer,
                        amount=remaining,
                        transaction_type='credited',
                        note=f"Excess from bulk payment on {date}",
                    )
                    request.session['credit_added'] = float(remaining)

            return redirect('bulk_payment_success', pk=bulk_payment.pk)
    else:
        form = BulkPaymentForm()

    customer_id = request.GET.get('customer')
    if customer_id:
        form.fields['customer'].initial = customer_id

    return render(request, 'payments/bulk_payment_form.html', {'form': form})


@login_required
def bulk_payment_success(request, pk):
    bulk_payment = get_object_or_404(BulkPayment, pk=pk)
    payments = Payment.objects.filter(
        date=bulk_payment.date,
        reference_number=bulk_payment.reference_number,
        invoice__customer=bulk_payment.customer
    ).order_by('invoice__date')
    return render(request, 'payments/bulk_payment_success.html', {
        'bulk_payment': bulk_payment,
        'payments': payments
    })


@login_required
def get_customer_invoices(request):
    from django.http import JsonResponse
    customer_id = request.GET.get('customer_id')
    if customer_id:
        invoices = Invoice.objects.filter(
            customer_id=customer_id,
            status__in=['sent', 'partial', 'overdue']
        ).order_by('date')
        data = []
        for inv in invoices:
            total_paid = sum(p.amount for p in inv.payments.all())
            balance = inv.grand_total - total_paid
            data.append({
                'number': inv.invoice_number,
                'total': str(inv.grand_total),
                'paid': str(total_paid),
                'balance': str(balance),
                'status': inv.status,
            })
        return JsonResponse({'invoices': data})
    return JsonResponse({'invoices': []})