from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from .models import Invoice, InvoiceItem
from .forms import InvoiceForm, InvoiceItemFormSet
from company.models import Company
from products.models import Product, StockEntry
from decimal import Decimal
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from django.db import models
from .models import STATUS_CHOICES
from django.core.mail import EmailMessage
import io


@login_required
def invoice_list(request):
    from django.utils import timezone
    today = timezone.now().date()

    # Auto update overdue
    Invoice.objects.filter(
        status='sent',
        due_date__lt=today
    ).update(status='overdue')

    invoices = Invoice.objects.all().order_by('-date')

    # Search
    search = request.GET.get('search', '')
    if search:
        invoices = invoices.filter(
            models.Q(invoice_number__icontains=search) |
            models.Q(customer__name__icontains=search)
        )

    # Filter by status
    status = request.GET.get('status', '')
    if status:
        invoices = invoices.filter(status=status)

    # Filter by date range
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        invoices = invoices.filter(date__gte=date_from)
    if date_to:
        invoices = invoices.filter(date__lte=date_to)

    return render(request, 'invoices/invoice_list.html', {
        'invoices': invoices,
        'search': search,
        'status': status,
        'date_from': date_from,
        'date_to': date_to,
        'status_choices': STATUS_CHOICES,
    })

@login_required
def invoice_create(request):
    company = Company.objects.first()
    if request.method == 'POST':
        form = InvoiceForm(request.POST)
        formset = InvoiceItemFormSet(request.POST)
        if form.is_valid() and formset.is_valid():

            # Check stock before saving anything
            stock_errors = []
            for item_form in formset:
                if item_form.cleaned_data and not item_form.cleaned_data.get('DELETE'):
                    product = item_form.cleaned_data.get('product')
                    quantity = item_form.cleaned_data.get('quantity')
                    if product and quantity:
                        if quantity > product.stock:
                            stock_errors.append(
                                f"{product.name} — requested {quantity} {product.unit} but only {product.stock} {product.unit} available"
                            )

            if stock_errors:
                return render(request, 'invoices/invoice_form.html', {
                    'form': form,
                    'formset': formset,
                    'company': company,
                    'stock_errors': stock_errors
                })

            # Auto generate invoice number
            invoice = form.save(commit=False)
            if not invoice.invoice_number:
                last = Invoice.objects.order_by('-id').first()
                if last and last.invoice_number:
                    try:
                        last_num = int(last.invoice_number.split('-')[-1])
                        invoice.invoice_number = f"INV-{last_num + 1:03d}"
                    except ValueError:
                        invoice.invoice_number = "INV-001"
                else:
                    invoice.invoice_number = "INV-001"
            invoice.status = 'sent'
            invoice.save()

            items = formset.save(commit=False)
            subtotal = Decimal('0')
            total_cgst = Decimal('0')
            total_sgst = Decimal('0')
            total_igst = Decimal('0')
            low_stock_warnings = []

            for item in items:
                item.invoice = invoice
                item.taxable_amount = item.quantity * item.rate
                gst_rate = item.product.gst_rate

                if company and company.state_code == invoice.place_of_supply:
                    item.cgst_rate = gst_rate / 2
                    item.sgst_rate = gst_rate / 2
                    item.cgst_amount = item.taxable_amount * item.cgst_rate / 100
                    item.sgst_amount = item.taxable_amount * item.sgst_rate / 100
                    item.igst_rate = 0
                    item.igst_amount = 0
                else:
                    item.igst_rate = gst_rate
                    item.igst_amount = item.taxable_amount * gst_rate / 100
                    item.cgst_rate = 0
                    item.cgst_amount = 0
                    item.sgst_rate = 0
                    item.sgst_amount = 0

                item.total = item.taxable_amount + item.cgst_amount + item.sgst_amount + item.igst_amount
                item.save()

                # Reduce stock
                product = item.product
                product.stock -= item.quantity
                product.save()

                # Record stock entry
                StockEntry.objects.create(
                    product=product,
                    entry_type='reduce',
                    quantity=item.quantity,
                    note=f"Invoice {invoice.invoice_number}"
                )

                # Check low stock
                if product.is_low_stock():
                    low_stock_warnings.append(product.name)

                subtotal += item.taxable_amount
                total_cgst += item.cgst_amount
                total_sgst += item.sgst_amount
                total_igst += item.igst_amount

            invoice.subtotal = subtotal
            invoice.total_cgst = total_cgst
            invoice.total_sgst = total_sgst
            invoice.total_igst = total_igst
            invoice.grand_total = subtotal + total_cgst + total_sgst + total_igst
            invoice.save()

            if low_stock_warnings:
                request.session['low_stock_warnings'] = low_stock_warnings

            return redirect('invoice_detail', pk=invoice.pk)
    else:
        form = InvoiceForm()
        formset = InvoiceItemFormSet()
    return render(request, 'invoices/invoice_form.html', {
        'form': form,
        'formset': formset,
        'company': company
    })


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    items = invoice.items.all()
    company = Company.objects.first()
    total_paid = sum(p.amount for p in invoice.payments.all())
    balance = invoice.grand_total - total_paid
    low_stock_warnings = request.session.pop('low_stock_warnings', [])
    email_sent = request.session.pop('email_sent', False)
    return render(request, 'invoices/invoice_detail.html', {
        'invoice': invoice,
        'items': items,
        'company': company,
        'total_paid': total_paid,
        'balance': balance,
        'low_stock_warnings': low_stock_warnings,
        'email_sent': email_sent,
    })


@login_required
def invoice_edit(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    company = Company.objects.first()
    if request.method == 'POST':
        form = InvoiceForm(request.POST, instance=invoice)
        formset = InvoiceItemFormSet(request.POST, instance=invoice)
        if form.is_valid() and formset.is_valid():

            # Check stock before saving
            stock_errors = []
            for item_form in formset:
                if item_form.cleaned_data and not item_form.cleaned_data.get('DELETE'):
                    product = item_form.cleaned_data.get('product')
                    quantity = item_form.cleaned_data.get('quantity')
                    if product and quantity:
                        original_quantity = 0
                        if item_form.instance.pk:
                            original_quantity = item_form.instance.quantity
                        extra_quantity = quantity - original_quantity
                        if extra_quantity > product.stock:
                            stock_errors.append(
                                f"{product.name} — requested {extra_quantity} extra {product.unit} but only {product.stock} {product.unit} available"
                            )

            if stock_errors:
                return render(request, 'invoices/invoice_form.html', {
                    'form': form,
                    'formset': formset,
                    'company': company,
                    'stock_errors': stock_errors
                })

            invoice = form.save(commit=False)
            invoice.save()
            items = formset.save(commit=False)

            for item in items:
                item.invoice = invoice
                item.taxable_amount = item.quantity * item.rate
                gst_rate = item.product.gst_rate

                if company and company.state_code == invoice.place_of_supply:
                    item.cgst_rate = gst_rate / 2
                    item.sgst_rate = gst_rate / 2
                    item.cgst_amount = item.taxable_amount * item.cgst_rate / 100
                    item.sgst_amount = item.taxable_amount * item.sgst_rate / 100
                    item.igst_rate = 0
                    item.igst_amount = 0
                else:
                    item.igst_rate = gst_rate
                    item.igst_amount = item.taxable_amount * gst_rate / 100
                    item.cgst_rate = 0
                    item.cgst_amount = 0
                    item.sgst_rate = 0
                    item.sgst_amount = 0

                item.total = item.taxable_amount + item.cgst_amount + item.sgst_amount + item.igst_amount
                item.save()

            for item in formset.deleted_objects:
                # Return stock for deleted items
                item.product.stock += item.quantity
                item.product.save()
                StockEntry.objects.create(
                    product=item.product,
                    entry_type='return',
                    quantity=item.quantity,
                    note=f"Invoice {invoice.invoice_number} edited"
                )
                item.delete()

            # Recalculate totals from all items
            all_items = invoice.items.all()
            subtotal = sum(i.taxable_amount for i in all_items)
            total_cgst = sum(i.cgst_amount for i in all_items)
            total_sgst = sum(i.sgst_amount for i in all_items)
            total_igst = sum(i.igst_amount for i in all_items)

            invoice.subtotal = subtotal
            invoice.total_cgst = total_cgst
            invoice.total_sgst = total_sgst
            invoice.total_igst = total_igst
            invoice.grand_total = subtotal + total_cgst + total_sgst + total_igst
            invoice.save()
            return redirect('invoice_detail', pk=invoice.pk)
        else:
            print("Form errors:", form.errors)
            print("Formset errors:", formset.errors)
    else:
        form = InvoiceForm(instance=invoice)
        formset = InvoiceItemFormSet(instance=invoice)
    return render(request, 'invoices/invoice_form.html', {
        'form': form,
        'formset': formset,
        'company': company
    })


@login_required
def invoice_delete(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    if request.method == 'POST':
        # Return stock for each item
        for item in invoice.items.all():
            product = item.product
            product.stock += item.quantity
            product.save()
            StockEntry.objects.create(
                product=product,
                entry_type='return',
                quantity=item.quantity,
                note=f"Invoice {invoice.invoice_number} deleted"
            )
        invoice.payments.all().delete()
        invoice.delete()
        return redirect('invoice_list')
    return render(request, 'invoices/invoice_confirm_delete.html', {
        'invoice': invoice
    })


@login_required
def invoice_pdf(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    items = invoice.items.all()
    company = Company.objects.first()

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="invoice_{invoice.invoice_number}.pdf"'

    doc = SimpleDocTemplate(
        response, pagesize=A4,
        rightMargin=12*mm, leftMargin=12*mm,
        topMargin=12*mm, bottomMargin=12*mm
    )
    styles = getSampleStyleSheet()
    story = []

    # Colors
    black = colors.black
    white = colors.white
    light_gray = colors.HexColor('#f5f5f5')
    border = colors.HexColor('#999999')
    dark = colors.HexColor('#1a1a1a')

    # Styles
    title_style = ParagraphStyle('title', parent=styles['Normal'],
        fontSize=13, fontName='Helvetica-Bold',
        textColor=black, alignment=1, spaceAfter=0)
    company_name_style = ParagraphStyle('cname', parent=styles['Normal'],
        fontSize=10, fontName='Helvetica-Bold', textColor=dark)
    normal_style = ParagraphStyle('normal', parent=styles['Normal'],
        fontSize=8, textColor=dark, leading=12)
    small_style = ParagraphStyle('small', parent=styles['Normal'],
        fontSize=7.5, textColor=dark, leading=11)
    bold_style = ParagraphStyle('bold', parent=styles['Normal'],
        fontSize=8, fontName='Helvetica-Bold', textColor=dark)
    center_style = ParagraphStyle('center', parent=styles['Normal'],
        fontSize=8, textColor=dark, alignment=1)
    label_style = ParagraphStyle('label', parent=styles['Normal'],
        fontSize=7, textColor=colors.HexColor('#555555'), leading=10)

    def clean(val):
        if not val:
            return ''
        return str(val).strip().strip(',')

    # ── Title ────────────────────────────────────────────
    title_table = Table(
        [[Paragraph('CUSTOMER INVOICE', title_style)]],
        colWidths=[181*mm]
    )
    title_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(title_table)

    # ── Header Row ───────────────────────────────────────
    company_info = Paragraph(
        f"<b>{clean(company.name)}</b><br/>"
        f"{clean(company.address)}<br/>"
        f"{clean(company.city)}, {clean(company.state)} {clean(company.pincode)}<br/>"
        f"Phone: {clean(company.phone)}   {clean(company.website) if company.website else ''}",
        small_style
    )

    invoice_label = Paragraph('INVOICE:', label_style)
    invoice_number = Paragraph(f"<b>{invoice.invoice_number}</b>", bold_style)
    date_label = Paragraph('DATE:', label_style)
    date_value = Paragraph(f"<b>{invoice.date.strftime('%b %d %Y')}</b>", bold_style)

    header_right = Table([
        [invoice_label, invoice_number, date_label, date_value],
    ], colWidths=[18*mm, 35*mm, 15*mm, 37*mm])
    header_right.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LINEBELOW', (0, 0), (-1, 0), 0.3, border),
    ]))

    header_table = Table(
        [[company_info, header_right]],
        colWidths=[86*mm, 95*mm]
    )
    header_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('LINEBEFORE', (1, 0), (1, 0), 0.8, black),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(header_table)

    # ── PO Number Row ────────────────────────────────────
    po_row = Table(
        [[Paragraph(f"P.O. #: {invoice.invoice_number}", normal_style)]],
        colWidths=[181*mm]
    )
    po_row.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 86*mm + 6),
    ]))
    story.append(po_row)

    # ── Bill To / Ship To ────────────────────────────────
    customer_address = (
        f"<b>Bill To:</b> {clean(invoice.customer.name)}<br/>"
        f"GSTIN: {clean(invoice.customer.gstin)}<br/>"
        f"{clean(invoice.customer.address)}<br/>"
        f"{clean(invoice.customer.city)}, {clean(invoice.customer.state)} {clean(invoice.customer.pincode)}<br/>"
        f"Phone: {clean(invoice.customer.phone)}<br/>"
        f"Email: {clean(invoice.customer.email)}"
    )

    ship_info = (
        f"<b>Shipping Information:</b><br/>"
        f"{clean(invoice.customer.name)}<br/>"
        f"GSTIN: {clean(invoice.customer.gstin)}<br/>"
        f"{clean(invoice.customer.address)}<br/>"
        f"{clean(invoice.customer.city)}, {clean(invoice.customer.state)} {clean(invoice.customer.pincode)}<br/>"
        f"Phone: {clean(invoice.customer.phone)}"
    )

    bill_ship_table = Table(
        [[
            Paragraph(customer_address, small_style),
            Paragraph(ship_info, small_style)
        ]],
        colWidths=[90*mm, 91*mm]
    )
    bill_ship_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('LINEBEFORE', (1, 0), (1, 0), 0.8, black),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(bill_ship_table)

    # ── Items Table ──────────────────────────────────────
    item_header = [
        Paragraph('Item ID', bold_style),
        Paragraph('HSN\nCode', bold_style),
        Paragraph('Description', bold_style),
        Paragraph('Qty.', bold_style),
        Paragraph('Unit Price', bold_style),
        Paragraph('Extended\nPrice', bold_style),
    ]
    table_data = [item_header]

    for item in items:
        desc = (
            f"{item.product.name}<br/>"
            f"HSN: {item.product.hsn_code}"
        )
        if item.cgst_amount > 0:
            desc += f"<br/>CGST: {item.cgst_rate}% = Rs.{item.cgst_amount}"
        if item.sgst_amount > 0:
            desc += f"<br/>SGST: {item.sgst_rate}% = Rs.{item.sgst_amount}"
        if item.igst_amount > 0:
            desc += f"<br/>IGST: {item.igst_rate}% = Rs.{item.igst_amount}"

        table_data.append([
            Paragraph(str(item.product.hsn_code), small_style),
            Paragraph(str(item.product.hsn_code), small_style),
            Paragraph(desc, small_style),
            Paragraph(str(item.quantity), center_style),
            Paragraph(f"Rs.{item.rate}", center_style),
            Paragraph(f"Rs.{item.total}", center_style),
        ])

    # Empty rows like the reference invoice
    for _ in range(max(0, 8 - len(items))):
        table_data.append(['', '', '', '', '', ''])

    col_widths = [22*mm, 18*mm, 80*mm, 16*mm, 22*mm, 23*mm]

    items_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    items_table.setStyle(TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), light_gray),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('INNERGRID', (0, 0), (-1, -1), 0.3, border),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (3, 0), (-1, -1), 'RIGHT'),
    ]))
    story.append(items_table)

    # ── Notes Row ────────────────────────────────────────
    notes_text = invoice.notes if invoice.notes else ''
    notes_row = Table(
        [[
            Paragraph(f"Comments: {notes_text}", small_style),
            Paragraph(
                f"Terms: {(invoice.due_date - invoice.date).days} Days",
                center_style
            ),
        ]],
        colWidths=[140*mm, 41*mm]
    )
    notes_row.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('LINEBEFORE', (1, 0), (1, 0), 0.8, black),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(notes_row)

    # ── Totals ───────────────────────────────────────────
    totals_data = [
        [
            Paragraph('', normal_style),
            Paragraph('Prod. Sub.', small_style),
            Paragraph(f"Rs.{invoice.subtotal}", small_style)
        ],
        [
            Paragraph('', normal_style),
            Paragraph('CGST', small_style),
            Paragraph(f"Rs.{invoice.total_cgst}", small_style)
        ],
        [
            Paragraph('', normal_style),
            Paragraph('SGST', small_style),
            Paragraph(f"Rs.{invoice.total_sgst}", small_style)
        ],
        [
            Paragraph('', normal_style),
            Paragraph('IGST', small_style),
            Paragraph(f"Rs.{invoice.total_igst}", small_style)
        ],
        [
            Paragraph('', normal_style),
            Paragraph('<b>Total (Rs.)</b>', bold_style),
            Paragraph(f"<b>Rs.{invoice.grand_total}</b>", bold_style)
        ],
    ]

    totals_table = Table(
        totals_data,
        colWidths=[122*mm, 35*mm, 24*mm]
    )
    totals_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, black),
        ('LINEBEFORE', (1, 0), (1, -1), 0.8, black),
        ('LINEBEFORE', (2, 0), (2, -1), 0.3, border),
        ('LINEABOVE', (0, -1), (-1, -1), 0.8, black),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BACKGROUND', (1, -1), (-1, -1), light_gray),
    ]))
    story.append(totals_table)

    # ── Footer ───────────────────────────────────────────
    story.append(Spacer(1, 6*mm))
    footer_table = Table(
        [[
            Paragraph('', normal_style),
            Paragraph(
                f"<b>{clean(company.name)}</b><br/>"
                f"{clean(company.address)}<br/>"
                f"{clean(company.city)}, {clean(company.state)} {clean(company.pincode)}",
                ParagraphStyle('footer_right', parent=styles['Normal'],
                    fontSize=7, textColor=colors.HexColor('#555'),
                    alignment=2, leading=10)
            )
        ]],
        colWidths=[130*mm, 51*mm]
    )
    footer_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(footer_table)

    doc.build(story)
    return response


@login_required
def invoice_send_email(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    items = invoice.items.all()
    company = Company.objects.first()

    if request.method == 'POST':
        # Generate PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            rightMargin=20*mm, leftMargin=20*mm,
            topMargin=20*mm, bottomMargin=20*mm
        )
        styles = getSampleStyleSheet()
        story = []

        title_style = ParagraphStyle('title', parent=styles['Normal'], fontSize=20, textColor=colors.HexColor('#534AB7'), spaceAfter=5)
        heading_style = ParagraphStyle('heading', parent=styles['Normal'], fontSize=11, fontName='Helvetica-Bold', spaceAfter=3)
        normal_style = ParagraphStyle('normal', parent=styles['Normal'], fontSize=9, spaceAfter=2)
        small_style = ParagraphStyle('small', parent=styles['Normal'], fontSize=8, textColor=colors.grey)

        header_data = [
            [Paragraph(f"<b>{company.name}</b>", title_style), Paragraph("<b>INVOICE</b>", title_style)],
            [
                Paragraph(f"GSTIN: {company.gstin}<br/>{company.address}, {company.city}<br/>{company.state} - {company.pincode}<br/>{company.phone}", normal_style),
                Paragraph(f"<b>{invoice.invoice_number}</b><br/>Date: {invoice.date}<br/>Due: {invoice.due_date}<br/>Status: {invoice.status.upper()}", normal_style)
            ]
        ]
        header_table = Table(header_data, colWidths=[90*mm, 90*mm])
        header_table.setStyle(TableStyle([
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(header_table)
        story.append(Spacer(1, 5*mm))

        story.append(Paragraph("BILL TO", small_style))
        story.append(Paragraph(f"<b>{invoice.customer.name}</b>", heading_style))
        story.append(Paragraph(f"GSTIN: {invoice.customer.gstin}", normal_style))
        story.append(Paragraph(f"{invoice.customer.address}, {invoice.customer.city}", normal_style))
        story.append(Paragraph(f"{invoice.customer.state} - {invoice.customer.pincode}", normal_style))
        story.append(Spacer(1, 5*mm))

        table_data = [['#', 'Product', 'HSN', 'Qty', 'Rate', 'Taxable', 'CGST', 'SGST', 'IGST', 'Total']]
        for i, item in enumerate(items, 1):
            table_data.append([
                str(i),
                item.product.name,
                item.product.hsn_code,
                str(item.quantity),
                f"Rs.{item.rate}",
                f"Rs.{item.taxable_amount}",
                f"{item.cgst_rate}%/Rs.{item.cgst_amount}",
                f"{item.sgst_rate}%/Rs.{item.sgst_amount}",
                f"{item.igst_rate}%/Rs.{item.igst_amount}",
                f"Rs.{item.total}",
            ])
        table_data.append(['', '', '', '', 'Subtotal', f"Rs.{invoice.subtotal}", f"Rs.{invoice.total_cgst}", f"Rs.{invoice.total_sgst}", f"Rs.{invoice.total_igst}", ''])
        table_data.append(['', '', '', '', '', '', '', '', 'Grand Total', f"Rs.{invoice.grand_total}"])

        items_table = Table(table_data, colWidths=[8*mm, 35*mm, 15*mm, 12*mm, 18*mm, 18*mm, 20*mm, 20*mm, 20*mm, 18*mm])
        items_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#534AB7')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -3), [colors.white, colors.HexColor('#f8f9fa')]),
            ('GRID', (0, 0), (-1, -3), 0.5, colors.HexColor('#e9ecef')),
            ('BACKGROUND', (-2, -1), (-1, -1), colors.HexColor('#534AB7')),
            ('TEXTCOLOR', (-2, -1), (-1, -1), colors.white),
            ('FONTNAME', (-2, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTNAME', (0, -2), (-1, -2), 'Helvetica-Bold'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(items_table)

        if invoice.notes:
            story.append(Spacer(1, 5*mm))
            story.append(Paragraph(f"<b>Notes:</b> {invoice.notes}", normal_style))

        story.append(Spacer(1, 10*mm))
        story.append(Paragraph(f"Thank you for your business! | {company.name} | {company.email}", small_style))

        doc.build(story)
        buffer.seek(0)

        # Get custom message from form
        custom_message = request.POST.get('message', '')

        # Email body
        email_body = f"""Dear {invoice.customer.name},

Please find attached invoice {invoice.invoice_number} for Rs.{invoice.grand_total}.

Due Date: {invoice.due_date}

{custom_message}

Thank you for your business!

Regards,
{company.name}
{company.phone}
{company.email}"""

        # Send email
        try:
            email = EmailMessage(
                subject=f"Invoice {invoice.invoice_number} from {company.name}",
                body=email_body,
                from_email=company.email,
                to=[invoice.customer.email],
            )
            email.attach(
                f"invoice_{invoice.invoice_number}.pdf",
                buffer.read(),
                'application/pdf'
            )
            email.send()

            # Update invoice status to sent
            if invoice.status == 'draft':
                invoice.status = 'sent'
                invoice.save()

            request.session['email_sent'] = True
            return redirect('invoice_detail', pk=pk)

        except Exception as e:
            return render(request, 'invoices/invoice_send_email.html', {
                'invoice': invoice,
                'company': company,
                'error': str(e)
            })

    return render(request, 'invoices/invoice_send_email.html', {
        'invoice': invoice,
        'company': company,
    })