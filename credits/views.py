from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.db import transaction
from decimal import Decimal
from .models import CustomerCredit, CreditTransaction
from customers.models import Customer
from invoices.models import Invoice
from payments.models import Payment


def get_or_create_credit(customer):
    credit, created = CustomerCredit.objects.get_or_create(
        customer=customer,
        defaults={'balance': 0}
    )
    return credit


@login_required
def credit_list(request):
    credits = CustomerCredit.objects.all().order_by('-balance')
    return render(request, 'credits/credit_list.html', {'credits': credits})


@login_required
def credit_detail(request, customer_pk):
    customer = get_object_or_404(Customer, pk=customer_pk)
    credit = get_or_create_credit(customer)
    transactions = CreditTransaction.objects.filter(
        customer=customer
    ).order_by('-date')
    return render(request, 'credits/credit_detail.html', {
        'customer': customer,
        'credit': credit,
        'transactions': transactions
    })


@login_required
def apply_credit(request, invoice_pk):
    invoice = get_object_or_404(Invoice, pk=invoice_pk)
    customer = invoice.customer
    credit = get_or_create_credit(customer)

    # Calculate remaining balance on invoice
    total_paid = sum(p.amount for p in invoice.payments.all())
    balance_due = invoice.grand_total - total_paid

    if request.method == 'POST':
        amount_to_use = Decimal(request.POST.get('amount', 0))

        # Validate amount
        if amount_to_use <= 0:
            return render(request, 'credits/apply_credit.html', {
                'invoice': invoice,
                'credit': credit,
                'balance_due': balance_due,
                'error': 'Amount must be greater than 0'
            })

        if amount_to_use > credit.balance:
            return render(request, 'credits/apply_credit.html', {
                'invoice': invoice,
                'credit': credit,
                'balance_due': balance_due,
                'error': f'Amount cannot exceed credit balance ₹{credit.balance}'
            })

        if amount_to_use > balance_due:
            return render(request, 'credits/apply_credit.html', {
                'invoice': invoice,
                'credit': credit,
                'balance_due': balance_due,
                'error': f'Amount cannot exceed invoice balance ₹{balance_due}'
            })

        with transaction.atomic():
            # Create payment from credit
            Payment.objects.create(
                invoice=invoice,
                amount=amount_to_use,
                date=__import__('datetime').date.today(),
                payment_mode='credit',
                reference_number='Credit adjustment'
            )

            # Deduct from credit balance
            credit.balance -= amount_to_use
            credit.save()

            # Record credit transaction
            CreditTransaction.objects.create(
                customer=customer,
                amount=amount_to_use,
                transaction_type='used',
                note=f"Applied to {invoice.invoice_number}",
                invoice=invoice
            )

            # Update invoice status
            invoice.update_status()

        return redirect('invoice_detail', pk=invoice_pk)

    return render(request, 'credits/apply_credit.html', {
        'invoice': invoice,
        'credit': credit,
        'balance_due': balance_due,
    })


@login_required
def refund_credit(request, customer_pk):
    customer = get_object_or_404(Customer, pk=customer_pk)
    credit = get_or_create_credit(customer)

    if request.method == 'POST':
        amount = Decimal(request.POST.get('amount', 0))
        note = request.POST.get('note', '')

        if amount <= 0:
            return render(request, 'credits/refund_credit.html', {
                'customer': customer,
                'credit': credit,
                'error': 'Amount must be greater than 0'
            })

        if amount > credit.balance:
            return render(request, 'credits/refund_credit.html', {
                'customer': customer,
                'credit': credit,
                'error': f'Amount cannot exceed credit balance ₹{credit.balance}'
            })

        with transaction.atomic():
            credit.balance -= amount
            credit.save()

            CreditTransaction.objects.create(
                customer=customer,
                amount=amount,
                transaction_type='refunded',
                note=note or f"Refund to {customer.name}",
            )

        return redirect('credit_detail', customer_pk=customer_pk)

    return render(request, 'credits/refund_credit.html', {
        'customer': customer,
        'credit': credit,
    })