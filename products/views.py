from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from .models import Product, StockEntry
from .forms import ProductForm, StockEntryForm

@login_required
def product_list(request):
    from django.db import models
    products = Product.objects.all()

    search = request.GET.get('search', '')
    if search:
        products = products.filter(
            models.Q(name__icontains=search) |
            models.Q(hsn_code__icontains=search)
        )

    stock_filter = request.GET.get('stock', '')
    if stock_filter == 'low':
        products = products.filter(stock__lte=models.F('low_stock_alert'))
    elif stock_filter == 'out':
        products = products.filter(stock__lte=0)

    return render(request, 'products/product_list.html', {
        'products': products,
        'search': search,
        'stock_filter': stock_filter,
    })

@login_required
def product_add(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('product_list')
    else:
        form = ProductForm()
    return render(request, 'products/product_form.html', {'form': form})

@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            return redirect('product_list')
    else:
        form = ProductForm(instance=product)
    return render(request, 'products/product_form.html', {'form': form})

@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.delete()
        return redirect('product_list')
    return render(request, 'products/product_confirm_delete.html', {'product': product})

@login_required
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    stock_entries = product.stock_entries.all().order_by('-date')
    return render(request, 'products/product_detail.html', {
        'product': product,
        'stock_entries': stock_entries
    })

@login_required
def stock_add(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = StockEntryForm(request.POST)
        if form.is_valid():
            quantity = form.cleaned_data['quantity']
            note = form.cleaned_data['note']
            product.stock += quantity
            product.save()
            StockEntry.objects.create(
                product=product,
                entry_type='add',
                quantity=quantity,
                note=note
            )
            return redirect('product_detail', pk=pk)
    else:
        form = StockEntryForm()
    return render(request, 'products/stock_add.html', {
        'form': form,
        'product': product
    })
    
from django.http import JsonResponse

@login_required
def product_stock_api(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return JsonResponse({
        'stock': float(product.stock),
        'unit': product.unit,
        'low_stock_alert': float(product.low_stock_alert)
    })