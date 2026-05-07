from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.db import transaction
from .models import Vendor, PurchaseOrder, PurchaseOrderItem
from .forms import VendorForm, PurchaseOrderForm, PurchaseOrderItemFormSet
from products.models import Product, StockEntry
from .models import PO_STATUS


# ─── Vendor Views ───────────────────────────────────────

@login_required
def vendor_list(request):
    vendors = Vendor.objects.all()
    return render(request, 'purchases/vendor_list.html', {'vendors': vendors})


@login_required
def vendor_add(request):
    if request.method == 'POST':
        form = VendorForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('vendor_list')
    else:
        form = VendorForm()
    return render(request, 'purchases/vendor_form.html', {'form': form})


@login_required
def vendor_edit(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk)
    if request.method == 'POST':
        form = VendorForm(request.POST, instance=vendor)
        if form.is_valid():
            form.save()
            return redirect('vendor_list')
    else:
        form = VendorForm(instance=vendor)
    return render(request, 'purchases/vendor_form.html', {'form': form})


@login_required
def vendor_delete(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk)
    if request.method == 'POST':
        vendor.delete()
        return redirect('vendor_list')
    return render(request, 'purchases/vendor_confirm_delete.html', {'vendor': vendor})


# ─── Purchase Order Views ────────────────────────────────

@login_required
def po_list(request):
    from django.db import models
    pos = PurchaseOrder.objects.all().order_by('-date')

    search = request.GET.get('search', '')
    if search:
        pos = pos.filter(
            models.Q(po_number__icontains=search) |
            models.Q(vendor__name__icontains=search)
        )

    status = request.GET.get('status', '')
    if status:
        pos = pos.filter(status=status)

    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        pos = pos.filter(date__gte=date_from)
    if date_to:
        pos = pos.filter(date__lte=date_to)

    return render(request, 'purchases/po_list.html', {
        'pos': pos,
        'search': search,
        'status': status,
        'date_from': date_from,
        'date_to': date_to,
        'po_status_choices': PO_STATUS,
    })


@login_required
def po_create(request):
    if request.method == 'POST':
        form = PurchaseOrderForm(request.POST)
        formset = PurchaseOrderItemFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            po = form.save(commit=False)
            po.save()
            items = formset.save(commit=False)
            total = 0

            for item in items:
                item.po = po
                item.total = item.quantity * item.rate
                item.save()
                total += item.total

            for item in formset.deleted_objects:
                item.delete()

            po.total_amount = total
            po.save()
            return redirect('po_detail', pk=po.pk)
    else:
        form = PurchaseOrderForm()
        formset = PurchaseOrderItemFormSet()
    return render(request, 'purchases/po_form.html', {
        'form': form,
        'formset': formset
    })


@login_required
def po_detail(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    items = po.items.all()
    return render(request, 'purchases/po_detail.html', {
        'po': po,
        'items': items
    })


@login_required
def po_edit(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    if po.status == 'received':
        return redirect('po_detail', pk=pk)
    if request.method == 'POST':
        form = PurchaseOrderForm(request.POST, instance=po)
        formset = PurchaseOrderItemFormSet(request.POST, instance=po)
        if form.is_valid() and formset.is_valid():
            po = form.save(commit=False)
            po.save()
            items = formset.save(commit=False)
            total = 0

            for item in items:
                item.po = po
                item.total = item.quantity * item.rate
                item.save()
                total += item.total

            for item in formset.deleted_objects:
                item.delete()

            all_items = po.items.all()
            po.total_amount = sum(i.total for i in all_items)
            po.save()
            return redirect('po_detail', pk=po.pk)
    else:
        form = PurchaseOrderForm(instance=po)
        formset = PurchaseOrderItemFormSet(instance=po)
    return render(request, 'purchases/po_form.html', {
        'form': form,
        'formset': formset
    })


@login_required
def po_delete(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    if request.method == 'POST':
        po.delete()
        return redirect('po_list')
    return render(request, 'purchases/po_confirm_delete.html', {'po': po})


@login_required
def po_receive(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    if po.status == 'received':
        return redirect('po_detail', pk=pk)

    if request.method == 'POST':
        with transaction.atomic():
            for item in po.items.all():
                # Increase stock
                product = item.product
                product.stock += item.quantity
                product.save()

                # Record stock entry
                StockEntry.objects.create(
                    product=product,
                    entry_type='add',
                    quantity=item.quantity,
                    note=f"Received from PO {po.po_number} - {po.vendor.name}"
                )

            po.status = 'received'
            po.save()

        return redirect('po_detail', pk=pk)

    return render(request, 'purchases/po_confirm_receive.html', {'po': po})


@login_required
def po_cancel(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    if request.method == 'POST':
        po.status = 'cancelled'
        po.save()
        return redirect('po_detail', pk=pk)
    return render(request, 'purchases/po_confirm_cancel.html', {'po': po})
