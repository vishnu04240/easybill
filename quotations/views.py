from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from .models import Quotation, QuotationItem
from .forms import QuotationForm, QuotationItemFormSet
from company.models import Company
from invoices.models import Invoice, InvoiceItem
from decimal import Decimal
from .models import STATUS_CHOICES
from django.http import HttpResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

@login_required
def quotation_list(request):
    quotations = Quotation.objects.all().order_by('-date')

    search = request.GET.get('search', '')
    if search:
        from django.db import models
        quotations = quotations.filter(
            models.Q(quotation_number__icontains=search) |
            models.Q(customer__name__icontains=search)
        )

    status = request.GET.get('status', '')
    if status:
        quotations = quotations.filter(status=status)

    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        quotations = quotations.filter(date__gte=date_from)
    if date_to:
        quotations = quotations.filter(date__lte=date_to)

    return render(request, 'quotations/quotation_list.html', {
        'quotations': quotations,
        'search': search,
        'status': status,
        'date_from': date_from,
        'date_to': date_to,
        'status_choices': STATUS_CHOICES,
    })


@login_required
def quotation_create(request):
    company = Company.objects.first()
    if request.method == 'POST':
        form = QuotationForm(request.POST)
        formset = QuotationItemFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            quotation = form.save(commit=False)
            quotation.save()
            items = formset.save(commit=False)
            subtotal = Decimal('0')
            total_cgst = Decimal('0')
            total_sgst = Decimal('0')
            total_igst = Decimal('0')

            for item in items:
                item.quotation = quotation
                item.taxable_amount = item.quantity * item.rate
                gst_rate = item.product.gst_rate

                if company and company.state_code == quotation.customer.state_code:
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

                subtotal += item.taxable_amount
                total_cgst += item.cgst_amount
                total_sgst += item.sgst_amount
                total_igst += item.igst_amount

            quotation.subtotal = subtotal
            quotation.total_cgst = total_cgst
            quotation.total_sgst = total_sgst
            quotation.total_igst = total_igst
            quotation.grand_total = subtotal + total_cgst + total_sgst + total_igst
            quotation.save()
            return redirect('quotation_list')
    else:
        form = QuotationForm()
        formset = QuotationItemFormSet()
    return render(request, 'quotations/quotation_form.html', {
        'form': form,
        'formset': formset,
        'company': company
    })


@login_required
def quotation_detail(request, pk):
    quotation = get_object_or_404(Quotation, pk=pk)
    items = quotation.items.all()
    company = Company.objects.first()
    return render(request, 'quotations/quotation_detail.html', {
        'quotation': quotation,
        'items': items,
        'company': company
    })


@login_required
def quotation_delete(request, pk):
    quotation = get_object_or_404(Quotation, pk=pk)
    quotation.delete()
    return redirect('quotation_list')


@login_required
def quotation_convert(request, pk):
    quotation = get_object_or_404(Quotation, pk=pk)
    items = quotation.items.all()

    # Create invoice from quotation
    invoice = Invoice.objects.create(
        customer=quotation.customer,
        date=quotation.date,
        due_date=quotation.valid_until,
        place_of_supply=quotation.customer.state_code,
        status='draft',
        notes=quotation.notes,
        subtotal=quotation.subtotal,
        total_cgst=quotation.total_cgst,
        total_sgst=quotation.total_sgst,
        total_igst=quotation.total_igst,
        grand_total=quotation.grand_total,
    )

    # Copy items from quotation to invoice
    for item in items:
        InvoiceItem.objects.create(
            invoice=invoice,
            product=item.product,
            quantity=item.quantity,
            rate=item.rate,
            taxable_amount=item.taxable_amount,
            cgst_rate=item.cgst_rate,
            cgst_amount=item.cgst_amount,
            sgst_rate=item.sgst_rate,
            sgst_amount=item.sgst_amount,
            igst_rate=item.igst_rate,
            igst_amount=item.igst_amount,
            total=item.total,
        )

    # Mark quotation as accepted
    quotation.status = 'accepted'
    quotation.save()

    return redirect('invoice_detail', pk=invoice.pk)

@login_required
def quotation_edit(request, pk):
    quotation = get_object_or_404(Quotation, pk=pk)
    company = Company.objects.first()
    if request.method == 'POST':
        form = QuotationForm(request.POST, instance=quotation)
        formset = QuotationItemFormSet(request.POST, instance=quotation)
        if form.is_valid() and formset.is_valid():
            quotation = form.save(commit=False)
            quotation.save()
            items = formset.save(commit=False)
            subtotal = Decimal('0')
            total_cgst = Decimal('0')
            total_sgst = Decimal('0')
            total_igst = Decimal('0')

            for item in items:
                item.quotation = quotation
                item.taxable_amount = item.quantity * item.rate
                gst_rate = item.product.gst_rate

                if company and company.state_code == quotation.customer.state_code:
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

                subtotal += item.taxable_amount
                total_cgst += item.cgst_amount
                total_sgst += item.sgst_amount
                total_igst += item.igst_amount

            for item in formset.deleted_objects:
                item.delete()

            quotation.subtotal = subtotal
            quotation.total_cgst = total_cgst
            quotation.total_sgst = total_sgst
            quotation.total_igst = total_igst
            quotation.grand_total = subtotal + total_cgst + total_sgst + total_igst
            quotation.save()
            return redirect('quotation_detail', pk=quotation.pk)
    else:
        form = QuotationForm(instance=quotation)
        formset = QuotationItemFormSet(instance=quotation)
    return render(request, 'quotations/quotation_form.html', {
        'form': form,
        'formset': formset,
        'company': company
    })
    
    

@login_required
def quotation_pdf(request, pk):
    quotation = get_object_or_404(Quotation, pk=pk)
    items = quotation.items.all()
    company = Company.objects.first()

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="quotation_{quotation.quotation_number}.pdf"'

    doc = SimpleDocTemplate(
        response, pagesize=A4,
        rightMargin=20*mm, leftMargin=20*mm,
        topMargin=20*mm, bottomMargin=20*mm
    )
    styles = getSampleStyleSheet()
    story = []

    title_style = ParagraphStyle('title', parent=styles['Normal'], fontSize=20, textColor=colors.HexColor('#534AB7'), spaceAfter=5)
    heading_style = ParagraphStyle('heading', parent=styles['Normal'], fontSize=11, fontName='Helvetica-Bold', spaceAfter=3)
    normal_style = ParagraphStyle('normal', parent=styles['Normal'], fontSize=9, spaceAfter=2)
    small_style = ParagraphStyle('small', parent=styles['Normal'], fontSize=8, textColor=colors.grey)

    # Header
    header_data = [
        [
            Paragraph(f"<b>{company.name}</b>", title_style),
            Paragraph("<b>QUOTATION</b>", title_style)
        ],
        [
            Paragraph(
                f"GSTIN: {company.gstin}<br/>"
                f"{company.address}, {company.city}<br/>"
                f"{company.state} - {company.pincode}<br/>"
                f"{company.phone}",
                normal_style
            ),
            Paragraph(
                f"<b>{quotation.quotation_number}</b><br/>"
                f"Date: {quotation.date}<br/>"
                f"Valid until: {quotation.valid_until}<br/>"
                f"Status: {quotation.status.upper()}",
                normal_style
            )
        ]
    ]
    header_table = Table(header_data, colWidths=[90*mm, 90*mm])
    header_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 1), (-1, 1), 0.5, colors.HexColor('#e9ecef')),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 5*mm))

    # Bill To
    story.append(Paragraph("BILL TO", small_style))
    story.append(Paragraph(f"<b>{quotation.customer.name}</b>", heading_style))
    story.append(Paragraph(f"GSTIN: {quotation.customer.gstin}", normal_style))
    story.append(Paragraph(f"{quotation.customer.address}, {quotation.customer.city}", normal_style))
    story.append(Paragraph(f"{quotation.customer.state} - {quotation.customer.pincode}", normal_style))
    story.append(Spacer(1, 5*mm))

    # Items table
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

    # Totals rows
    table_data.append([
        '', '', '', '', 'Subtotal',
        f"Rs.{quotation.subtotal}",
        f"Rs.{quotation.total_cgst}",
        f"Rs.{quotation.total_sgst}",
        f"Rs.{quotation.total_igst}",
        ''
    ])
    table_data.append([
        '', '', '', '', '', '', '', '', 'Grand Total',
        f"Rs.{quotation.grand_total}"
    ])

    items_table = Table(
        table_data,
        colWidths=[8*mm, 35*mm, 15*mm, 12*mm, 18*mm, 18*mm, 20*mm, 20*mm, 20*mm, 18*mm]
    )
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

    # Notes
    if quotation.notes:
        story.append(Spacer(1, 5*mm))
        story.append(Paragraph(f"<b>Notes:</b> {quotation.notes}", normal_style))

    # Footer
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph(
        f"This is a quotation valid until {quotation.valid_until}. "
        f"For queries contact {company.email} | {company.phone}",
        small_style
    ))
    story.append(Spacer(1, 5*mm))
    story.append(Paragraph(
        f"Thank you for your interest! | {company.name}",
        small_style
    ))

    doc.build(story)
    return response