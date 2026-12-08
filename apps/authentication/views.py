import csv
import json
import logging
import math
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.core.paginator import Paginator
from django.urls import reverse
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, ProtectedError, Sum, Count, Avg, F, ExpressionWrapper, DecimalField
from django.db.models.functions import Coalesce
from django.http import JsonResponse, HttpResponse
from .decorators import admin_required, distributor_required, is_admin_user, is_distributor_user
from .models import OTPVerification, UserProfile, Customer, Product, Invoice, InvoiceItem
from .services import OTPService, InvoiceQRService, InvoicePDFService, InvoiceEmailService, ReportPDFService
from .forms import (
    ForgotPasswordRequestForm,
    OTPVerificationForm,
    ResetPasswordForm,
    DistributorRegistrationForm,
    AdminRegistrationForm,
    DistributorProfileUpdateForm,
    CustomerForm,
    ProductForm,
    InvoiceCreateForm,
    InvoiceItemFormSet,
    QRUploadForm,
    DateRangeReportForm,
    AdminDistributorForm,
    AdminUserManageForm,
    AdminCustomerForm,
    AdminProductForm,
    AdminInvoiceUpdateForm,
)

logger = logging.getLogger(__name__)


def get_user_by_identifier(identifier):
    """
    Look up a User by username or email (case-insensitive).
    Returns User instance or None.
    """
    if not identifier:
        return None
    identifier = identifier.strip()
    user = User.objects.filter(username__iexact=identifier).first()
    if user:
        return user
    return User.objects.filter(email__iexact=identifier).first()


def portal_home_view(request):
    """
    Project entry view.
    If authenticated, redirects to respective portal.
    Otherwise renders a simple navigation selector to Admin or Distributor login.
    """
    if request.user.is_authenticated:
        if is_admin_user(request.user):
            return redirect('admin_dashboard')
        elif is_distributor_user(request.user):
            return redirect('distributor_dashboard')
    return render(request, 'portal_select.html')


@never_cache
def admin_login_view(request):
    """
    Admin Login View.
    Authenticates only users with Admin role.
    """
    if request.user.is_authenticated:
        if is_admin_user(request.user):
            return redirect('admin_dashboard')
        # If already logged in as Distributor, notify and remain on login
        messages.warning(request, "You are currently logged in as a Distributor. Please logout first to access Admin.")

    if request.method == 'POST':
        identifier = request.POST.get('username_or_email', '').strip()
        password = request.POST.get('password', '')

        # Basic input validation
        if not identifier or not password:
            messages.error(request, "Please enter both username/email and password.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        # 1. Verify user existence
        user_obj = get_user_by_identifier(identifier)
        if user_obj is None:
            messages.error(request, "Invalid username/email or password.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        # 2. Verify password with Django's check_password
        if not user_obj.check_password(password):
            messages.error(request, "Invalid username/email or password.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        # 3. Check account active status
        if not user_obj.is_active:
            messages.error(request, "This account is inactive. Please contact system support.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        # 4. Strict Role Separation: Must be Admin
        if not is_admin_user(user_obj):
            messages.error(request, "Access denied. This account does not possess Administrator privileges.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        # 5. Authenticate with Django auth API and log the user in
        user = authenticate(request, username=user_obj.username, password=password)
        if user is None:
            messages.error(request, "Authentication failed.")
            return render(request, 'admin/login.html', {'identifier': identifier})

        login(request, user)
        next_url = request.GET.get('next') or request.POST.get('next')
        if next_url and next_url.startswith('/admin'):
            return redirect(next_url)
        return redirect('admin_dashboard')

    return render(request, 'admin/login.html')


def _q2(value) -> Decimal:
    """Round any numeric value to exactly 2 decimal places as a Decimal."""
    try:
        dec = Decimal(str(value if value is not None and value != '' else '0.00'))
    except (InvalidOperation, ValueError, TypeError):
        dec = Decimal('0.00')
    return dec.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _build_date_range_report(request, base_invoices_qs):
    """
    Shared helper to validate date-range report inputs, filter invoices,
    and compute total invoice count and amount collected within the selected range.
    """
    has_range_query = (
        'generate_report' in request.GET or
        'start_date' in request.GET or
        'end_date' in request.GET
    )
    filtered_qs = base_invoices_qs
    report_generated = False
    start_date = None
    end_date = None

    if has_range_query:
        report_form = DateRangeReportForm(request.GET)
        if report_form.is_valid():
            start_date = report_form.cleaned_data['start_date']
            end_date = report_form.cleaned_data['end_date']
            rep_status = report_form.cleaned_data.get('status', '')
            filtered_qs = filtered_qs.filter(
                issued_at__date__gte=start_date,
                issued_at__date__lte=end_date,
            )
            if rep_status:
                filtered_qs = filtered_qs.filter(status=rep_status)
            report_generated = True
        else:
            err = (
                report_form.non_field_errors()[0]
                if report_form.non_field_errors()
                else next(iter(report_form.errors.values()))[0]
            )
            messages.error(request, err)
    else:
        today = timezone.localdate()
        report_form = DateRangeReportForm(initial={
            'start_date': today.replace(day=1),
            'end_date': today,
        })

    range_invoice_count = filtered_qs.count()
    range_active_qs = filtered_qs.exclude(status=Invoice.Status.CANCELLED)
    range_active_count = range_active_qs.count()
    range_cancelled_count = filtered_qs.filter(status=Invoice.Status.CANCELLED).count()
    range_amount_collected = _q2(filtered_qs.filter(status=Invoice.Status.PAID).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    range_total_billed = _q2(range_active_qs.aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    range_cancelled_amount = _q2(filtered_qs.filter(status=Invoice.Status.CANCELLED).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])

    return {
        'report_form': report_form,
        'report_generated': report_generated,
        'report_start_date': start_date,
        'report_end_date': end_date,
        'range_invoices': filtered_qs,
        'range_invoice_count': range_invoice_count,
        'range_active_count': range_active_count,
        'range_cancelled_count': range_cancelled_count,
        'range_amount_collected': range_amount_collected,
        'range_total_billed': range_total_billed,
        'range_cancelled_amount': range_cancelled_amount,
    }


def _build_pie_chart_slices(rows):
    """Build SVG donut/pie chart segments (top 4 categories + 'Other') with exact 2-decimal totals."""
    palette = ['#C65D00', '#1F2937', '#10B981', '#3B82F6', '#F59E0B']
    normalized = [
        {
            'label': (r.get('label') or 'Uncategorized').strip(),
            'amount': _q2(r.get('amount') or Decimal('0.00')),
            'qty': int(r.get('qty') or 0),
        }
        for r in rows
        if _q2(r.get('amount') or Decimal('0.00')) > Decimal('0.00')
    ]
    if not normalized:
        return [], Decimal('0.00')

    if len(normalized) > 5:
        top = normalized[:4]
        other_amt = _q2(sum((r['amount'] for r in normalized[4:]), Decimal('0.00')))
        other_qty = sum(r['qty'] for r in normalized[4:])
        top.append({'label': 'Other', 'amount': other_amt, 'qty': other_qty})
        normalized = top

    total = _q2(sum((r['amount'] for r in normalized), Decimal('0.00')))
    circumference = 2 * math.pi * 70.0
    cumulative = 0.0
    slices = []
    for idx, item in enumerate(normalized):
        pct = round(float(item['amount'] / total) * 100, 1) if total > 0 else 0.0
        dash_len = round((float(item['amount'] / total) * circumference), 2) if total > 0 else 0.0
        gap_len = round(max(0.0, circumference - dash_len), 2)
        offset = round(-cumulative, 2)
        cumulative += dash_len
        slices.append({
            'label': item['label'],
            'amount': item['amount'],
            'qty': item['qty'],
            'pct': pct,
            'color': palette[idx % len(palette)],
            'dash_len': dash_len,
            'gap_len': gap_len,
            'offset': offset,
        })
    return slices, total


def _build_weekly_chart_data(invoices_qs):
    """Compute 7-day daily revenue buckets (excluding cancelled invoices) for dashboard charts."""
    today = timezone.localdate()
    seven_days_ago = today - timedelta(days=6)
    recent_week_invoices = list(
        invoices_qs.exclude(status=Invoice.Status.CANCELLED)
        .filter(issued_at__gte=timezone.now() - timedelta(days=7))
        .values('issued_at', 'grand_total')
    )
    daily_buckets = {}
    for offset in range(7):
        d = seven_days_ago + timedelta(days=offset)
        daily_buckets[d] = {'total': Decimal('0.00'), 'count': 0}

    for row in recent_week_invoices:
        inv_date = timezone.localdate(row['issued_at'])
        if inv_date in daily_buckets:
            daily_buckets[inv_date]['total'] += row['grand_total'] or Decimal('0.00')
            daily_buckets[inv_date]['count'] += 1

    max_day_total = max((b['total'] for b in daily_buckets.values()), default=Decimal('0.00'))
    weekly_revenue = _q2(sum((b['total'] for b in daily_buckets.values()), Decimal('0.00')))
    weekly_invoice_count = sum(b['count'] for b in daily_buckets.values())
    weekly_chart = []
    for d, bucket in daily_buckets.items():
        day_total = _q2(bucket['total'])
        pct = round(float(day_total / max_day_total) * 100, 1) if max_day_total > 0 else 0
        bar_pct = max(pct, 10) if day_total > 0 else 4
        weekly_chart.append({
            'label': d.strftime('%a'),
            'date_str': d.strftime('%d %b'),
            'total': day_total,
            'count': bucket['count'],
            'bar_pct': bar_pct,
            'has_data': day_total > 0,
            'is_today': d == today,
        })
    return {
        'weekly_chart': weekly_chart,
        'weekly_revenue': weekly_revenue,
        'weekly_invoice_count': weekly_invoice_count,
    }


def _first_form_error(form, fallback="Please correct the highlighted fields and try again."):
    """Return the first human-readable validation error from a Django Form."""
    if form.errors:
        return next(iter(form.errors.values()))[0]
    return fallback


def _build_admin_analytics_context(invoices_scope=None):
    """
    Compute system-wide distributor, catalog, category, and invoice analytics.
    Cancelled invoices are strictly excluded from Net Revenue and revenue graphs
    while tracked separately under cancelled_revenue / cancelled_invoices_count.
    """
    distributors_qs = User.objects.filter(profile__role=UserProfile.Role.DISTRIBUTOR).select_related('profile')
    all_invoices = invoices_scope if invoices_scope is not None else Invoice.objects.all()
    active_invoices = all_invoices.exclude(status=Invoice.Status.CANCELLED)
    cancelled_invoices = all_invoices.filter(status=Invoice.Status.CANCELLED)

    invoice_count = all_invoices.count()
    active_invoices_count = active_invoices.count()
    paid_invoices_count = all_invoices.filter(status=Invoice.Status.PAID).count()
    unpaid_invoices_count = all_invoices.exclude(status__in=[Invoice.Status.PAID, Invoice.Status.CANCELLED]).count()
    cancelled_invoices_count = cancelled_invoices.count()

    total_revenue = _q2(active_invoices.aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    paid_revenue = _q2(all_invoices.filter(status=Invoice.Status.PAID).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    unpaid_revenue = _q2(all_invoices.exclude(status__in=[Invoice.Status.PAID, Invoice.Status.CANCELLED]).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    cancelled_revenue = _q2(cancelled_invoices.aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])

    if invoice_count > 0:
        paid_inv_pct = round((paid_invoices_count / invoice_count) * 100, 1)
        pending_inv_pct = round((unpaid_invoices_count / invoice_count) * 100, 1)
        cancelled_inv_pct = round((cancelled_invoices_count / invoice_count) * 100, 1)
    else:
        paid_inv_pct = pending_inv_pct = cancelled_inv_pct = 0

    collection_rate_pct = (
        round(float(paid_revenue / total_revenue) * 100, 1)
        if total_revenue > 0 else 0
    )

    weekly_ctx = _build_weekly_chart_data(all_invoices)

    all_products = Product.objects.all()
    product_count = all_products.count()
    stock_value_expr = ExpressionWrapper(
        F('price') * F('stock'),
        output_field=DecimalField(max_digits=14, decimal_places=2),
    )
    product_totals = all_products.aggregate(
        avg_price=Coalesce(Avg('price'), Decimal('0.00')),
        catalog_value=Coalesce(Sum(stock_value_expr), Decimal('0.00')),
        total_stock=Coalesce(Sum('stock'), 0),
    )
    avg_product_price = _q2(product_totals['avg_price'])
    total_catalog_value = _q2(product_totals['catalog_value'])
    total_stock_units = product_totals['total_stock'] or 0

    in_stock_count = all_products.filter(stock__gt=5).count()
    low_stock_count = all_products.filter(stock__gte=1, stock__lte=5).count()
    out_of_stock_count = all_products.filter(stock=0).count()
    if product_count > 0:
        in_stock_pct = round((in_stock_count / product_count) * 100, 1)
        low_stock_pct = round((low_stock_count / product_count) * 100, 1)
        out_of_stock_pct = round((out_of_stock_count / product_count) * 100, 1)
    else:
        in_stock_pct = low_stock_pct = out_of_stock_pct = 0

    cust_by_dist = {
        row['distributor_id']: row['customers_count']
        for row in Customer.objects.values('distributor_id').annotate(customers_count=Count('id'))
    }
    prod_by_dist = {
        row['distributor_id']: row
        for row in all_products.values('distributor_id').annotate(
            products_count=Count('id'),
            total_stock=Coalesce(Sum('stock'), 0),
            avg_price=Coalesce(Avg('price'), Decimal('0.00')),
            catalog_value=Coalesce(Sum(stock_value_expr), Decimal('0.00')),
        )
    }
    inv_by_dist = {
        row['distributor_id']: row
        for row in all_invoices.values('distributor_id').annotate(
            invoices_count=Count('id'),
            active_invoices_count=Count('id', filter=~Q(status=Invoice.Status.CANCELLED)),
            cancelled_invoices_count=Count('id', filter=Q(status=Invoice.Status.CANCELLED)),
            billed_revenue=Coalesce(Sum('grand_total', filter=~Q(status=Invoice.Status.CANCELLED)), Decimal('0.00')),
            paid_revenue=Coalesce(Sum('grand_total', filter=Q(status=Invoice.Status.PAID)), Decimal('0.00')),
            cancelled_revenue=Coalesce(Sum('grand_total', filter=Q(status=Invoice.Status.CANCELLED)), Decimal('0.00')),
        )
    }

    distributor_reports = []
    for dist in distributors_qs:
        p_stats = prod_by_dist.get(dist.id, {})
        i_stats = inv_by_dist.get(dist.id, {})
        dist.customers_count = cust_by_dist.get(dist.id, 0)
        dist.products_count = p_stats.get('products_count', 0)
        dist.total_stock = p_stats.get('total_stock', 0)
        dist.avg_product_price = _q2(p_stats.get('avg_price', Decimal('0.00')))
        dist.catalog_value = _q2(p_stats.get('catalog_value', Decimal('0.00')))
        dist.invoices_count = i_stats.get('invoices_count', 0)
        dist.active_invoices_count = i_stats.get('active_invoices_count', 0)
        dist.cancelled_invoices_count = i_stats.get('cancelled_invoices_count', 0)
        dist.billed_revenue = _q2(i_stats.get('billed_revenue', Decimal('0.00')))
        dist.paid_revenue = _q2(i_stats.get('paid_revenue', Decimal('0.00')))
        dist.cancelled_revenue = _q2(i_stats.get('cancelled_revenue', Decimal('0.00')))
        distributor_reports.append(dist)

    distributor_reports.sort(key=lambda d: (d.billed_revenue, d.catalog_value, d.username), reverse=True)
    distributor_reports = distributor_reports[:10]

    chart_dists = distributor_reports[:6]
    max_dist_metric = max(
        (max(d.billed_revenue, d.catalog_value) for d in chart_dists),
        default=Decimal('0.00'),
    )
    distributor_chart = []
    for d in chart_dists:
        display_name = (d.get_full_name() or d.username).strip()
        short_name = display_name if len(display_name) <= 13 else display_name[:11] + '..'
        rev_pct = round(float(d.billed_revenue / max_dist_metric) * 100, 1) if max_dist_metric > 0 else 0
        cat_pct = round(float(d.catalog_value / max_dist_metric) * 100, 1) if max_dist_metric > 0 else 0
        distributor_chart.append({
            'id': d.id,
            'name': display_name,
            'short_name': short_name,
            'billed_revenue': d.billed_revenue,
            'catalog_value': d.catalog_value,
            'cancelled_revenue': d.cancelled_revenue,
            'avg_price': d.avg_product_price,
            'products_count': d.products_count,
            'invoices_count': d.active_invoices_count,
            'rev_bar_pct': max(rev_pct, 8) if d.billed_revenue > 0 else 4,
            'cat_bar_pct': max(cat_pct, 8) if d.catalog_value > 0 else 4,
            'has_rev': d.billed_revenue > 0,
            'has_cat': d.catalog_value > 0,
        })

    raw_categories = list(
        all_products.values('category')
        .annotate(
            product_count=Count('id'),
            total_stock=Coalesce(Sum('stock'), 0),
            avg_price=Coalesce(Avg('price'), Decimal('0.00')),
            stock_value=Coalesce(Sum(stock_value_expr), Decimal('0.00')),
        )
        .order_by('-stock_value', '-product_count')[:6]
    )
    max_cat_val = max((_q2(c['stock_value']) for c in raw_categories), default=Decimal('0.00'))
    category_chart = []
    for c in raw_categories:
        stock_val = _q2(c['stock_value'])
        pct = round(float(stock_val / max_cat_val) * 100, 1) if max_cat_val > 0 else 0
        category_chart.append({
            'category': c['category'] or 'Uncategorized',
            'product_count': c['product_count'],
            'total_stock': c['total_stock'],
            'avg_price': _q2(c['avg_price']),
            'stock_value': stock_val,
            'bar_pct': max(pct, 6) if stock_val > 0 else 4,
        })

    return {
        'total_distributors': distributors_qs.count(),
        'active_distributors': distributors_qs.filter(is_active=True).count(),
        'total_customers': Customer.objects.count(),
        'total_products': product_count,
        'total_stock_units': total_stock_units,
        'avg_product_price': avg_product_price,
        'total_catalog_value': total_catalog_value,
        'in_stock_count': in_stock_count,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'in_stock_pct': in_stock_pct,
        'low_stock_pct': low_stock_pct,
        'out_of_stock_pct': out_of_stock_pct,
        'total_invoices': invoice_count,
        'active_invoices_count': active_invoices_count,
        'paid_invoices_count': paid_invoices_count,
        'unpaid_invoices_count': unpaid_invoices_count,
        'cancelled_invoices_count': cancelled_invoices_count,
        'paid_inv_pct': paid_inv_pct,
        'pending_inv_pct': pending_inv_pct,
        'cancelled_inv_pct': cancelled_inv_pct,
        'collection_rate_pct': collection_rate_pct,
        'total_revenue': total_revenue,
        'paid_revenue': paid_revenue,
        'unpaid_revenue': unpaid_revenue,
        'cancelled_revenue': cancelled_revenue,
        'distributor_reports': distributor_reports,
        'distributor_chart': distributor_chart,
        'category_chart': category_chart,
        **weekly_ctx,
    }


@admin_required
def admin_dashboard_view(request):
    """
    Protected Admin Dashboard focused on distributor-wise product pricing,
    inventory value, net active revenue (cancelled excluded), and analytics.
    """
    status_filter = request.GET.get('status', '').strip()
    query = request.GET.get('q', '').strip()

    base_invoices = Invoice.objects.select_related('customer', 'distributor').prefetch_related('items')
    report_ctx = _build_date_range_report(request, base_invoices)

    invoices_qs = report_ctx['range_invoices']
    if not report_ctx['report_generated'] and status_filter:
        invoices_qs = invoices_qs.filter(status=status_filter)
    if query:
        invoices_qs = invoices_qs.filter(
            Q(invoice_number__icontains=query) |
            Q(customer__name__icontains=query) |
            Q(distributor__first_name__icontains=query) |
            Q(distributor__username__icontains=query)
        )

    analytics_ctx = _build_admin_analytics_context()
    low_stock_products = Product.objects.select_related('distributor').filter(stock__lte=5).order_by('stock')[:8]

    activity_events = []
    for inv in base_invoices[:5]:
        activity_events.append({
            'timestamp': inv.issued_at,
            'title': f"Invoice {inv.invoice_number}",
            'subtitle': f"{inv.customer.name} · {inv.distributor.get_full_name() or inv.distributor.username} · \u20b9{_q2(inv.grand_total):.2f}",
            'badge': inv.get_status_display(),
            'badge_class': 'stock-ok' if inv.status == Invoice.Status.PAID else ('stock-out' if inv.status == Invoice.Status.CANCELLED else 'stock-low'),
            'url': reverse('admin_invoice_detail', args=[inv.id]),
        })
    for cust in Customer.objects.select_related('distributor')[:3]:
        activity_events.append({
            'timestamp': cust.created_at,
            'title': f"Customer: {cust.name}",
            'subtitle': f"{cust.email} · by {cust.distributor.get_full_name() or cust.distributor.username if cust.distributor else 'Unassigned'}",
            'badge': 'Client',
            'badge_class': 'category-pill',
            'url': reverse('admin_customer_edit', args=[cust.id]),
        })
    activity_events.sort(key=lambda e: e['timestamp'], reverse=True)

    context = {
        'user': request.user,
        'role': 'Administrator',
        'low_stock_products': low_stock_products,
        'recent_activity': activity_events[:6],
        'report_invoices': invoices_qs[:15],
        'status_filter': status_filter,
        'query': query,
        'status_choices': Invoice.Status.choices,
        **analytics_ctx,
        **report_ctx,
    }
    return render(request, 'admin/dashboard.html', context)


@admin_required
def admin_reports_pdf_view(request):
    """Downloads the tailored Admin Network, Catalog & Revenue PDF report via xhtml2pdf."""
    base_invoices = Invoice.objects.select_related('customer', 'distributor').prefetch_related('items')
    report_ctx = _build_date_range_report(request, base_invoices)
    if not report_ctx['report_generated'] and ('start_date' in request.GET or 'end_date' in request.GET):
        return redirect('admin_dashboard')

    scoped_invoices = report_ctx['range_invoices']
    analytics_ctx = _build_admin_analytics_context(invoices_scope=scoped_invoices)
    invoices = list(scoped_invoices)

    pdf_bytes = ReportPDFService.render_admin_report_pdf({
        **analytics_ctx,
        'invoices': invoices,
        'start_date': report_ctx['report_start_date'],
        'end_date': report_ctx['report_end_date'],
        'status_label': request.GET.get('status') or 'All Statuses',
        'generated_by': request.user.get_full_name() or request.user.username,
    })
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="Admin_Control_Panel_Report.pdf"'
    return response


@admin_required
def admin_reports_csv_view(request):
    """Exports the Admin Invoices Report as a downloadable CSV file."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="admin_billing_reports.csv"'
    writer = csv.writer(response)
    writer.writerow(['Invoice Number', 'Distributor', 'Customer', 'Items', 'Subtotal', 'Discount', 'GST', 'Grand Total', 'Status', 'Issued At'])

    for inv in Invoice.objects.select_related('customer', 'distributor').prefetch_related('items').all():
        writer.writerow([
            inv.invoice_number,
            inv.distributor.get_full_name() or inv.distributor.username,
            inv.customer.name,
            inv.items.count(),
            f"{_q2(inv.subtotal):.2f}",
            f"{_q2(inv.total_discount):.2f}",
            f"{_q2(inv.total_gst):.2f}",
            f"{_q2(inv.grand_total):.2f}",
            inv.get_status_display(),
            timezone.localtime(inv.issued_at).strftime('%Y-%m-%d %H:%M'),
        ])
    return response


@never_cache
def admin_logout_view(request):
    """
    Logs out the admin user, clears the session, and redirects to /admin/login/.
    """
    logout(request)
    messages.info(request, "You have been logged out from the Admin portal.")
    return redirect('admin_login')


def admin_register_view(request):
    """
    Front-end Admin Registration View.
    Validates inputs, creates an Admin account (is_staff=True, Role.ADMIN),
    stores registration data in DB, and redirects to Admin Login with success message.
    """
    if request.user.is_authenticated and is_admin_user(request.user):
        return redirect('admin_dashboard')

    form = AdminRegistrationForm(request.POST or None)

    if request.method == 'POST':
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            email = form.cleaned_data['email']
            phone = form.cleaned_data['phone']
            password = form.cleaned_data['password']

            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name,
                is_staff=True,
            )
            user.profile.role = UserProfile.Role.ADMIN
            user.profile.phone = phone
            user.profile.save()

            messages.success(
                request,
                f"Administrator account for {full_name} has been created successfully! Please sign in."
            )
            return redirect('admin_login')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the errors below."
            messages.error(request, first_err)

    return render(request, 'admin/register.html', {'form': form})


@never_cache
def distributor_login_view(request):
    """
    Distributor Login View.
    Authenticates only users with Distributor role.
    """
    if request.user.is_authenticated:
        if is_distributor_user(request.user):
            return redirect('distributor_dashboard')
        # If already logged in as Admin, notify and remain on login
        messages.warning(request, "You are currently logged in as an Admin. Please logout first to access Distributor portal.")

    if request.method == 'POST':
        identifier = request.POST.get('username_or_email', '').strip()
        password = request.POST.get('password', '')

        # Basic input validation
        if not identifier or not password:
            messages.error(request, "Please enter both username/email and password.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        # 1. Verify user existence
        user_obj = get_user_by_identifier(identifier)
        if user_obj is None:
            messages.error(request, "Invalid username/email or password.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        # 2. Verify password with Django's check_password
        if not user_obj.check_password(password):
            messages.error(request, "Invalid username/email or password.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        # 3. Check account active status
        if not user_obj.is_active:
            messages.error(request, "This account is inactive. Please contact customer support.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        # 4. Strict Role Separation: Must be Distributor (not Admin)
        if not is_distributor_user(user_obj):
            messages.error(request, "Access denied. This account does not possess Distributor privileges.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        # 5. Authenticate with Django auth API and log the user in
        user = authenticate(request, username=user_obj.username, password=password)
        if user is None:
            messages.error(request, "Authentication failed.")
            return render(request, 'distributor/login.html', {'identifier': identifier})

        login(request, user)
        next_url = request.GET.get('next') or request.POST.get('next')
        if next_url and next_url.startswith('/distributor'):
            return redirect(next_url)
        return redirect('distributor_dashboard')

    return render(request, 'distributor/login.html')



@distributor_required
def distributor_dashboard_view(request):
    """
    Protected Distributor Dashboard.
    Displays live product catalog overview, stock & customer status breakdown,
    recent customers, and recent invoices.
    """
    customers_qs = Customer.objects.filter(distributor=request.user)
    products_qs = Product.objects.filter(distributor=request.user)
    invoices_qs = Invoice.objects.filter(distributor=request.user).select_related('customer').prefetch_related('items')

    customer_count = customers_qs.count()
    product_count = products_qs.count()
    invoice_count = invoices_qs.count()

    in_stock_count = products_qs.filter(stock__gt=5).count()
    low_stock_count = products_qs.filter(stock__gte=1, stock__lte=5).count()
    out_of_stock_count = products_qs.filter(stock=0).count()

    if product_count > 0:
        in_stock_pct = round((in_stock_count / product_count) * 100, 1)
        low_stock_pct = round((low_stock_count / product_count) * 100, 1)
        out_of_stock_pct = round((out_of_stock_count / product_count) * 100, 1)
    else:
        in_stock_pct = low_stock_pct = out_of_stock_pct = 0

    total_revenue = _q2(invoices_qs.exclude(status=Invoice.Status.CANCELLED).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    paid_revenue = _q2(invoices_qs.filter(status=Invoice.Status.PAID).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    pending_revenue = _q2(invoices_qs.exclude(status__in=[Invoice.Status.PAID, Invoice.Status.CANCELLED]).aggregate(
        total=Coalesce(Sum('grand_total'), Decimal('0.00'))
    )['total'])
    paid_invoice_count = invoices_qs.filter(status=Invoice.Status.PAID).count()
    pending_invoice_count = invoices_qs.exclude(status__in=[Invoice.Status.PAID, Invoice.Status.CANCELLED]).count()
    cancelled_invoice_count = invoices_qs.filter(status=Invoice.Status.CANCELLED).count()

    if invoice_count > 0:
        paid_inv_pct = round((paid_invoice_count / invoice_count) * 100, 1)
        pending_inv_pct = round((pending_invoice_count / invoice_count) * 100, 1)
        cancelled_inv_pct = round((cancelled_invoice_count / invoice_count) * 100, 1)
    else:
        paid_inv_pct = pending_inv_pct = cancelled_inv_pct = 0

    collection_rate_pct = (
        round(float(paid_revenue / total_revenue) * 100, 1)
        if total_revenue > 0 else 0
    )

    # Last 7 days billing trend chart data
    weekly_ctx = _build_weekly_chart_data(invoices_qs)
    weekly_chart = weekly_ctx['weekly_chart']
    weekly_revenue = weekly_ctx['weekly_revenue']
    weekly_invoice_count = weekly_ctx['weekly_invoice_count']

    # Sales Revenue by Product Category Pie Chart (excludes cancelled invoices)
    cat_sales_rows = [
        {
            'label': row['product__category'],
            'amount': row['amount'],
            'qty': row['qty'],
        }
        for row in (
            InvoiceItem.objects.filter(invoice__distributor=request.user)
            .exclude(invoice__status=Invoice.Status.CANCELLED)
            .values('product__category')
            .annotate(
                amount=Coalesce(Sum('line_total'), Decimal('0.00')),
                qty=Coalesce(Sum('quantity'), 0),
            )
            .order_by('-amount')
        )
    ]
    category_pie_slices, pie_total_sales = _build_pie_chart_slices(cat_sales_rows)

    # Recent activity feed & stock alerts
    activity_events = []
    for inv in invoices_qs[:4]:
        activity_events.append({
            'timestamp': inv.issued_at,
            'title': f"Invoice {inv.invoice_number}",
            'subtitle': f"{inv.customer.name} · \u20b9{_q2(inv.grand_total):.2f}",
            'badge': inv.get_status_display(),
            'badge_class': 'stock-ok' if inv.status == Invoice.Status.PAID else ('stock-out' if inv.status == Invoice.Status.CANCELLED else 'stock-low'),
            'url': reverse('invoice_detail', args=[inv.id]),
        })
    for cust in customers_qs[:3]:
        activity_events.append({
            'timestamp': cust.created_at,
            'title': f"Customer: {cust.name}",
            'subtitle': cust.company_name or cust.phone,
            'badge': 'Client',
            'badge_class': 'category-pill',
            'url': reverse('customer_edit', args=[cust.id]),
        })
    for prod in products_qs.filter(stock__lte=5)[:3]:
        activity_events.append({
            'timestamp': prod.updated_at,
            'title': f"Stock Alert: {prod.name}",
            'subtitle': f"Only {prod.stock} {prod.unit} remaining",
            'badge': 'Out of Stock' if prod.stock == 0 else 'Low Stock',
            'badge_class': 'stock-out' if prod.stock == 0 else 'stock-low',
            'url': reverse('product_edit', args=[prod.id]),
        })
    activity_events.sort(key=lambda item: item['timestamp'], reverse=True)
    recent_activity = activity_events[:5]

    context = {
        'user': request.user,
        'role': 'Distributor',
        'customer_count': customer_count,
        'product_count': product_count,
        'invoice_count': invoice_count,
        'total_revenue': total_revenue,
        'paid_revenue': paid_revenue,
        'pending_revenue': pending_revenue,
        'paid_invoice_count': paid_invoice_count,
        'pending_invoice_count': pending_invoice_count,
        'cancelled_invoice_count': cancelled_invoice_count,
        'paid_inv_pct': paid_inv_pct,
        'pending_inv_pct': pending_inv_pct,
        'cancelled_inv_pct': cancelled_inv_pct,
        'collection_rate_pct': collection_rate_pct,
        'weekly_chart': weekly_chart,
        'weekly_revenue': weekly_revenue,
        'weekly_invoice_count': weekly_invoice_count,
        'category_pie_slices': category_pie_slices,
        'pie_total_sales': pie_total_sales,
        'recent_activity': recent_activity,
        'top_products': products_qs[:5],
        'recent_customers': customers_qs[:5],
        'recent_invoices': invoices_qs[:5],
        'in_stock_count': in_stock_count,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'in_stock_pct': in_stock_pct,
        'low_stock_pct': low_stock_pct,
        'out_of_stock_pct': out_of_stock_pct,
    }
    return render(request, 'distributor/dashboard.html', context)


def _build_profile_context(request, profile, form, edit_mode=False):
    customer_count = Customer.objects.filter(distributor=request.user).count()
    product_count = Product.objects.filter(distributor=request.user).count()
    display_name = request.user.get_full_name().strip() or request.user.username
    return {
        'user': request.user,
        'profile': profile,
        'display_name': display_name,
        'role': profile.get_role_display(),
        'customer_count': customer_count,
        'product_count': product_count,
        'form': form,
        'edit_mode': edit_mode,
    }


@distributor_required
def distributor_profile_view(request):
    """
    Protected Distributor Profile Page (unified view + inline edit).
    """
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'role': UserProfile.Role.DISTRIBUTOR}
    )
    initial_data = {
        'full_name': request.user.get_full_name().strip() or request.user.username,
        'email': request.user.email,
        'phone': profile.phone,
        'company_name': profile.company_name,
        'address': profile.address,
        'gst_number': profile.gst_number,
    }
    form = DistributorProfileUpdateForm(initial=initial_data, user=request.user)
    edit_mode = request.GET.get('edit') == '1'
    return render(request, 'distributor/profile.html', _build_profile_context(request, profile, form, edit_mode=edit_mode))


@distributor_required
def distributor_profile_edit_view(request):
    """
    Protected view allowing Distributors to update their profile fields inside profile.html.
    """
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'role': UserProfile.Role.DISTRIBUTOR}
    )
    initial_data = {
        'full_name': request.user.get_full_name().strip() or request.user.username,
        'email': request.user.email,
        'phone': profile.phone,
        'company_name': profile.company_name,
        'address': profile.address,
        'gst_number': profile.gst_number,
    }
    form = DistributorProfileUpdateForm(
        request.POST or None,
        initial=initial_data,
        user=request.user,
    )

    if request.method == 'POST':
        if form.is_valid():
            cleaned = form.cleaned_data
            request.user.first_name = cleaned['full_name']
            request.user.last_name = ''
            request.user.email = cleaned['email']
            request.user.save(update_fields=['first_name', 'last_name', 'email'])

            profile.phone = cleaned['phone']
            profile.company_name = cleaned['company_name']
            profile.address = cleaned['address']
            profile.gst_number = cleaned['gst_number']
            profile.save()

            messages.success(request, "Your distributor profile has been updated successfully!")
            return redirect('distributor_profile')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the highlighted errors below."
            messages.error(request, first_err)

    return render(request, 'distributor/profile.html', _build_profile_context(request, profile, form, edit_mode=True))


@never_cache
def distributor_logout_view(request):
    """
    Logs out the distributor user, clears the session, and redirects to /distributor/login/.
    """
    logout(request)
    messages.info(request, "You have been logged out from the Distributor portal.")
    return redirect('distributor_login')


# =========================================================================
# DAY 2 TASK 1 & TASK 2: FORGOT PASSWORD & OTP WORKFLOW VIEWS
# =========================================================================

def forgot_password_view(request, portal=None):
    """
    Task 1: Forgot Password View.
    Accepts identifier (email or username), generates a secure OTP, and redirects to OTP verification.
    Supports role-aware entry for Admin and Distributor portals.
    """
    # Auto-detect portal from URL parameter, query param, or default to distributor
    if not portal:
        portal = request.GET.get('portal', 'distributor').lower()
    if portal not in ['admin', 'distributor']:
        portal = 'distributor'

    portal_display = 'Admin Portal' if portal == 'admin' else 'Distributor Portal'
    back_login_url = reverse('admin_login') if portal == 'admin' else reverse('distributor_login')

    form = ForgotPasswordRequestForm(request.POST or None)

    if request.method == 'POST':
        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json'

        if form.is_valid():
            identifier = form.cleaned_data['identifier']
            user_obj = get_user_by_identifier(identifier)

            # Role verification for portal consistency
            if user_obj:
                if portal == 'admin' and not is_admin_user(user_obj):
                    err = "This account does not have Admin privileges. Please use Distributor recovery."
                    messages.error(request, err)
                    if is_ajax:
                        return JsonResponse({'success': False, 'message': err})
                    return render(request, 'authentication/forgot_password.html', {
                        'form': form, 'portal': portal, 'portal_display': portal_display, 'back_login_url': back_login_url
                    })
                elif portal == 'distributor' and not is_distributor_user(user_obj):
                    err = "This account possesses Admin privileges. Please use Admin recovery."
                    messages.error(request, err)
                    if is_ajax:
                        return JsonResponse({'success': False, 'message': err})
                    return render(request, 'authentication/forgot_password.html', {
                        'form': form, 'portal': portal, 'portal_display': portal_display, 'back_login_url': back_login_url
                    })
            else:
                err = "No account found matching this email or username."
                messages.error(request, err)
                if is_ajax:
                    return JsonResponse({'success': False, 'message': err})
                return render(request, 'authentication/forgot_password.html', {
                    'form': form, 'portal': portal, 'portal_display': portal_display, 'back_login_url': back_login_url
                })

            # Generate and dispatch OTP
            portal_enum = OTPVerification.Portal.ADMIN if portal == 'admin' else OTPVerification.Portal.DISTRIBUTOR
            success, msg, otp_record = OTPService.create_and_send_otp(
                identifier=identifier,
                portal=portal_enum,
                purpose=OTPVerification.Purpose.PASSWORD_RESET,
                user=user_obj
            )

            if success:
                request.session['reset_identifier'] = identifier
                request.session['reset_portal'] = portal
                request.session['otp_verified'] = False
                messages.success(request, msg)
                if is_ajax:
                    return JsonResponse({'success': True, 'message': msg, 'redirect_url': reverse('verify_otp')})
                return redirect('verify_otp')
            else:
                messages.error(request, msg)
                if is_ajax:
                    return JsonResponse({'success': False, 'message': msg})
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Invalid input."
            messages.error(request, first_err)
            if is_ajax:
                return JsonResponse({'success': False, 'message': first_err})

    return render(request, 'authentication/forgot_password.html', {
        'form': form,
        'portal': portal,
        'portal_display': portal_display,
        'back_login_url': back_login_url
    })


def verify_otp_view(request):
    """
    Task 1 & Task 2: OTP Verification View.
    Renders 6-digit OTP entry and validates the submitted OTP against temporary database records.
    """
    identifier = request.session.get('reset_identifier')
    portal = request.session.get('reset_portal', 'distributor')
    portal_display = 'Admin Portal' if portal == 'admin' else 'Distributor Portal'
    back_login_url = reverse('admin_login') if portal == 'admin' else reverse('distributor_login')

    if not identifier:
        messages.warning(request, "Please enter your email or username to request a verification OTP first.")
        return redirect('forgot_password')

    can_resend, seconds_remaining = OTPService.can_resend(identifier)

    if request.method == 'POST':
        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json'

        # Support both combined otp_code and 6 individual input fields
        otp_digits = [request.POST.get(f'otp_{i}', '') for i in range(1, 7)]
        combined_digits = ''.join(otp_digits).strip()
        otp_code = combined_digits if len(combined_digits) == 6 else request.POST.get('otp_code', '').strip()

        success, msg, otp_record = OTPService.verify_otp(
            identifier=identifier,
            submitted_otp=otp_code,
            purpose=OTPVerification.Purpose.PASSWORD_RESET
        )

        if success:
            request.session['otp_verified'] = True
            messages.success(request, "OTP verified successfully. Please enter your new password.")
            if is_ajax:
                return JsonResponse({'success': True, 'message': msg, 'redirect_url': reverse('reset_password')})
            return redirect('reset_password')
        else:
            messages.error(request, msg)
            if is_ajax:
                return JsonResponse({'success': False, 'message': msg})

    return render(request, 'authentication/verify_otp.html', {
        'identifier': identifier,
        'portal': portal,
        'portal_display': portal_display,
        'back_login_url': back_login_url,
        'can_resend': can_resend,
        'seconds_remaining': seconds_remaining,
    })


def resend_otp_view(request):
    """
    Task 2: Resend OTP Endpoint.
    Validates cooldown, generates a new 6-digit code, and invalidates previous active OTP.
    """
    if request.method != 'POST':
        return redirect('verify_otp')

    identifier = request.session.get('reset_identifier') or request.POST.get('identifier', '').strip()
    portal = request.session.get('reset_portal', 'distributor')
    portal_enum = OTPVerification.Portal.ADMIN if portal == 'admin' else OTPVerification.Portal.DISTRIBUTOR

    if not identifier:
        err = "Verification session expired. Please start over."
        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
            return JsonResponse({'success': False, 'message': err}, status=400)
        messages.error(request, err)
        return redirect('forgot_password')

    user_obj = get_user_by_identifier(identifier)
    success, msg, otp_record = OTPService.create_and_send_otp(
        identifier=identifier,
        portal=portal_enum,
        purpose=OTPVerification.Purpose.PASSWORD_RESET,
        user=user_obj
    )

    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
        cooldown = OTPService.DEFAULT_RESEND_COOLDOWN_SECONDS if success else 0
        return JsonResponse({
            'success': success,
            'message': msg,
            'cooldown_seconds': cooldown
        })

    if success:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('verify_otp')


def reset_password_view(request):
    """
    Task 1: Reset Password View.
    Allows user to set a new password after successful OTP verification.
    """
    identifier = request.session.get('reset_identifier')
    portal = request.session.get('reset_portal', 'distributor')
    is_verified = request.session.get('otp_verified', False)

    portal_display = 'Admin Portal' if portal == 'admin' else 'Distributor Portal'
    target_login_name = 'admin_login' if portal == 'admin' else 'distributor_login'
    back_login_url = reverse(target_login_name)

    if not identifier or not is_verified:
        messages.warning(request, "Please verify your OTP code before resetting your password.")
        return redirect('verify_otp' if identifier else 'forgot_password')

    form = ResetPasswordForm(request.POST or None)

    if request.method == 'POST':
        if form.is_valid():
            new_password = form.cleaned_data['new_password']
            success, msg = OTPService.consume_verified_otp_for_password_reset(
                identifier=identifier,
                new_password=new_password,
                purpose=OTPVerification.Purpose.PASSWORD_RESET
            )

            if success:
                # Clear recovery session state
                request.session.pop('reset_identifier', None)
                request.session.pop('reset_portal', None)
                request.session.pop('otp_verified', None)

                messages.success(request, "Password has been successfully updated! Please sign in with your new password.")
                return redirect(target_login_name)
            else:
                messages.error(request, msg)
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Invalid password input."
            messages.error(request, first_err)

    return render(request, 'authentication/reset_password.html', {
        'form': form,
        'identifier': identifier,
        'portal': portal,
        'portal_display': portal_display,
        'back_login_url': back_login_url,
    })


# =========================================================================
# DAY 2 TASK 3: DISTRIBUTOR REGISTRATION FRONTEND FORM VIEW
# =========================================================================

def distributor_register_view(request):
    """
    Task 3: Distributor Registration Frontend Form View.
    Provides professional registration UI with full name, email, phone, and password.
    Includes rich frontend validation and server-side fallback.
    """
    if request.user.is_authenticated and is_distributor_user(request.user):
        return redirect('distributor_dashboard')

    form = DistributorRegistrationForm(request.POST or None)

    if request.method == 'POST':
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            email = form.cleaned_data['email']
            phone = form.cleaned_data['phone']
            password = form.cleaned_data['password']

            # Create user account with Distributor role
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name
            )
            user.profile.role = UserProfile.Role.DISTRIBUTOR
            user.profile.phone = phone
            user.profile.save()

            # Dispatch account verification OTP by email
            OTPService.create_and_send_otp(
                identifier=email,
                portal=OTPVerification.Portal.DISTRIBUTOR,
                purpose=OTPVerification.Purpose.DISTRIBUTOR_REGISTRATION,
                user=user
            )

            messages.success(
                request,
                f"Welcome, {full_name}! Your distributor account has been created successfully. A verification code has been sent to your email. Please sign in."
            )
            return redirect('distributor_login')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the errors below."
            messages.error(request, first_err)

    return render(request, 'authentication/distributor_register.html', {'form': form})


# =========================================================================
# CUSTOMER MANAGEMENT VIEWS (UNIFIED IN customer_list.html)
# =========================================================================

def _build_customer_list_context(request, form=None, form_mode='list', editing_customer=None):
    query = request.GET.get('q', '').strip()
    customers = Customer.objects.filter(distributor=request.user)
    if query:
        customers = customers.filter(
            Q(name__icontains=query) |
            Q(email__icontains=query) |
            Q(phone__icontains=query) |
            Q(city__icontains=query) |
            Q(company_name__icontains=query)
        )
    return {
        'customers': customers,
        'query': query,
        'total_count': Customer.objects.filter(distributor=request.user).count(),
        'form': form or CustomerForm(distributor=request.user),
        'form_mode': form_mode,
        'customer': editing_customer,
    }


@distributor_required
def customer_add_view(request):
    """
    Protected view for Distributors to add a new customer inside customer_list.html.
    """
    form = CustomerForm(request.POST or None, distributor=request.user)

    if request.method == 'POST':
        if form.is_valid():
            customer = form.save(commit=False)
            customer.distributor = request.user
            customer.save()
            messages.success(
                request,
                f"Customer '{customer.name}' has been added successfully!"
            )
            return redirect('customer_add')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the highlighted errors below."
            messages.error(request, first_err)

    return render(
        request,
        'distributor/customer_list.html',
        _build_customer_list_context(request, form=form, form_mode='add'),
    )


@distributor_required
def customer_list_view(request):
    """
    Protected view listing customers with search, inline add, edit, and delete modal.
    """
    return render(
        request,
        'distributor/customer_list.html',
        _build_customer_list_context(request, form_mode='list'),
    )


@distributor_required
def customer_edit_view(request, customer_id):
    """
    Protected view to update an existing customer inside customer_list.html.
    """
    customer = get_object_or_404(Customer, pk=customer_id, distributor=request.user)
    form = CustomerForm(request.POST or None, instance=customer, distributor=request.user)

    if request.method == 'POST':
        if form.is_valid():
            updated_customer = form.save()
            messages.success(
                request,
                f"Customer '{updated_customer.name}' has been updated successfully!"
            )
            return redirect('customer_list')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the highlighted errors below."
            messages.error(request, first_err)

    return render(
        request,
        'distributor/customer_list.html',
        _build_customer_list_context(request, form=form, form_mode='edit', editing_customer=customer),
    )


@distributor_required
@require_POST
def customer_delete_view(request, customer_id):
    """
    Protected POST endpoint to delete a customer owned by the logged-in Distributor.
    """
    customer = get_object_or_404(Customer, pk=customer_id, distributor=request.user)
    customer_name = customer.name
    try:
        customer.delete()
        messages.success(request, f"Customer '{customer_name}' has been deleted successfully.")
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete '{customer_name}' because invoices are linked to this customer."
        )
    return redirect('customer_list')


# =========================================================================
# PRODUCT MANAGEMENT VIEWS (UNIFIED IN product_list.html)
# =========================================================================

def _build_product_list_context(request, form=None, form_mode='list', editing_product=None):
    query = request.GET.get('q', '').strip()
    category_filter = request.GET.get('category', '').strip()

    products_qs = Product.objects.filter(distributor=request.user)

    if query:
        products_qs = products_qs.filter(
            Q(name__icontains=query) |
            Q(category__icontains=query) |
            Q(sku__icontains=query) |
            Q(hsn_code__icontains=query)
        )

    if category_filter:
        products_qs = products_qs.filter(category__iexact=category_filter)

    categories = (
        Product.objects.filter(distributor=request.user)
        .values_list('category', flat=True)
        .distinct()
        .order_by('category')
    )

    paginator = Paginator(products_qs, 8)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    all_products = Product.objects.filter(distributor=request.user)
    return {
        'products': page_obj,
        'page_obj': page_obj,
        'query': query,
        'category_filter': category_filter,
        'categories': categories,
        'total_count': all_products.count(),
        'low_stock_count': all_products.filter(stock__lte=5).count(),
        'form': form or ProductForm(distributor=request.user),
        'form_mode': form_mode,
        'product': editing_product,
    }


@distributor_required
def product_list_view(request):
    """
    Protected view listing Distributor products with search, category filter, pagination,
    inline add, edit, and delete confirmation modal.
    """
    return render(
        request,
        'distributor/product_list.html',
        _build_product_list_context(request, form_mode='list'),
    )


@distributor_required
def product_add_view(request):
    """
    Protected view for Distributors to add a new product inside product_list.html.
    """
    form = ProductForm(request.POST or None, distributor=request.user)

    if request.method == 'POST':
        if form.is_valid():
            product = form.save(commit=False)
            product.distributor = request.user
            product.save()
            messages.success(
                request,
                f"Product '{product.name}' has been added successfully!"
            )
            return redirect('product_add')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the highlighted errors below."
            messages.error(request, first_err)

    return render(
        request,
        'distributor/product_list.html',
        _build_product_list_context(request, form=form, form_mode='add'),
    )


@distributor_required
def product_edit_view(request, product_id):
    """
    Protected view to update an existing product inside product_list.html.
    """
    product = get_object_or_404(Product, pk=product_id, distributor=request.user)
    form = ProductForm(request.POST or None, instance=product, distributor=request.user)

    if request.method == 'POST':
        if form.is_valid():
            updated_product = form.save()
            messages.success(
                request,
                f"Product '{updated_product.name}' has been updated successfully!"
            )
            return redirect('product_list')
        else:
            first_err = next(iter(form.errors.values()))[0] if form.errors else "Please fix the highlighted errors below."
            messages.error(request, first_err)

    return render(
        request,
        'distributor/product_list.html',
        _build_product_list_context(request, form=form, form_mode='edit', editing_product=product),
    )


@distributor_required
@require_POST
def product_delete_view(request, product_id):
    """
    Protected POST endpoint to delete a product owned by the logged-in Distributor.
    """
    product = get_object_or_404(Product, pk=product_id, distributor=request.user)
    product_name = product.name
    try:
        product.delete()
        messages.success(request, f"Product '{product_name}' has been deleted successfully.")
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete '{product_name}' because it is linked to existing invoices."
        )
    return redirect('product_list')


# =========================================================================
# INVOICE, QR CODE & PDF EXPORT VIEWS (UNIFIED IN invoice_list.html)
# =========================================================================

def _generate_invoice_number():
    today_prefix = timezone.localdate().strftime('%Y%m%d')
    prefix = f"INV-{today_prefix}-"
    last_inv = Invoice.objects.filter(invoice_number__startswith=prefix).order_by('-invoice_number').first()
    if last_inv:
        try:
            seq = int(last_inv.invoice_number.rsplit('-', 1)[-1]) + 1
        except (ValueError, IndexError):
            seq = Invoice.objects.count() + 1
    else:
        seq = 1
    return f"{prefix}{seq:04d}"


def _build_invoice_list_context(request, invoice_form=None, item_formset=None, form_mode='list'):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    invoices_qs = (
        Invoice.objects.filter(distributor=request.user)
        .select_related('customer')
        .prefetch_related('items__product')
    )

    if query:
        invoices_qs = invoices_qs.filter(
            Q(invoice_number__icontains=query) |
            Q(customer__name__icontains=query) |
            Q(customer__email__icontains=query) |
            Q(items__product_name__icontains=query)
        ).distinct()

    if status_filter:
        invoices_qs = invoices_qs.filter(status=status_filter)

    paginator = Paginator(invoices_qs, 8)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Attach dynamic QR image data URI for each invoice on the active page
    for inv in page_obj:
        payload = inv.qr_code_data or InvoiceQRService.build_invoice_qr_payload(inv)
        inv.qr_data_uri = InvoiceQRService.generate_qr_data_uri(payload)

    products_qs = Product.objects.filter(distributor=request.user, is_active=True).order_by('name')
    products_catalog = {
        str(p.id): {
            'name': p.name,
            'price': f"{_q2(p.price):.2f}",
            'gst_rate': str(p.gst_rate),
            'stock': p.stock,
            'unit': p.unit,
        }
        for p in products_qs
    }

    if invoice_form is None:
        invoice_form = InvoiceCreateForm(distributor=request.user)
    if item_formset is None:
        item_formset = InvoiceItemFormSet(prefix='items', form_kwargs={'distributor': request.user})

    all_invoices = Invoice.objects.filter(distributor=request.user)
    return {
        'invoices': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'status_choices': Invoice.Status.choices,
        'total_count': all_invoices.count(),
        'paid_count': all_invoices.filter(status=Invoice.Status.PAID).count(),
        'invoice_form': invoice_form,
        'item_formset': item_formset,
        'form_mode': form_mode,
        'products_catalog': products_catalog,
        'has_customers': Customer.objects.filter(distributor=request.user, is_active=True).exists(),
        'has_products': products_qs.exists(),
    }


@distributor_required
def invoice_list_view(request):
    """
    Protected view listing all invoices with customer name, product summary,
    total bill, date, QR code preview, PDF export, search, and pagination.
    """
    return render(
        request,
        'distributor/invoice_list.html',
        _build_invoice_list_context(request, form_mode='list'),
    )


@distributor_required
def invoice_create_view(request):
    """
    Protected view to create a new multi-product invoice with dynamic JS calculations,
    save Invoice + InvoiceItems to DB, generate QR payload, and show a success toast/alert.
    """
    invoice_form = InvoiceCreateForm(request.POST or None, distributor=request.user)
    item_formset = InvoiceItemFormSet(
        request.POST or None,
        prefix='items',
        form_kwargs={'distributor': request.user},
    )

    if request.method == 'POST':
        if invoice_form.is_valid() and item_formset.is_valid():
            with transaction.atomic():
                invoice = Invoice.objects.create(
                    distributor=request.user,
                    customer=invoice_form.cleaned_data['customer'],
                    invoice_number=_generate_invoice_number(),
                    status=invoice_form.cleaned_data['status'],
                    notes=invoice_form.cleaned_data.get('notes', '').strip(),
                )

                for item_form in item_formset:
                    cleaned = item_form.cleaned_data
                    if not cleaned or cleaned.get('DELETE'):
                        continue
                    product = Product.objects.select_for_update().get(pk=cleaned['product'].pk)
                    qty = cleaned['quantity']
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        product=product,
                        product_name=product.name,
                        quantity=qty,
                        unit_price=product.price,
                        gst_rate=cleaned['gst_rate'] if cleaned.get('gst_rate') is not None else product.gst_rate,
                        discount_percent=cleaned.get('discount_percent') or 0,
                    )
                    if invoice.status != Invoice.Status.CANCELLED:
                        product.stock = max(0, product.stock - qty)
                        product.save(update_fields=['stock', 'updated_at'])

                invoice.recalculate_totals()
                invoice.qr_code_data = InvoiceQRService.build_invoice_qr_payload(invoice)
                invoice.save(update_fields=['qr_code_data'])

            email_sent, recipient, email_msg = InvoiceEmailService.send_invoice_pdf_email(
                invoice,
                sender_user=request.user,
            )
            if email_sent:
                messages.success(
                    request,
                    f"Invoice {invoice.invoice_number} created successfully for {invoice.customer.name}! Grand Total: ₹{_q2(invoice.grand_total):.2f}. Invoice PDF emailed to {recipient}."
                )
            else:
                messages.success(
                    request,
                    f"Invoice {invoice.invoice_number} created successfully for {invoice.customer.name}! Grand Total: ₹{_q2(invoice.grand_total):.2f}"
                )
                messages.warning(request, email_msg)
            return redirect('invoice_list')
        else:
            err_msg = None
            if invoice_form.errors:
                err_msg = next(iter(invoice_form.errors.values()))[0]
            elif item_formset.non_form_errors():
                err_msg = item_formset.non_form_errors()[0]
            else:
                for f in item_formset:
                    if f.errors:
                        err_msg = next(iter(f.errors.values()))[0]
                        break
            messages.error(request, err_msg or "Please check the invoice items and try again.")

    return render(
        request,
        'distributor/invoice_list.html',
        _build_invoice_list_context(
            request,
            invoice_form=invoice_form,
            item_formset=item_formset,
            form_mode='create',
        ),
    )


@distributor_required
def invoice_detail_view(request, invoice_id):
    """
    Protected Invoice View Page showing full invoice breakdown, QR code,
    and a prominent Download Invoice as PDF button inside invoice_list.html.
    """
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
        distributor=request.user,
    )
    payload = invoice.qr_code_data or InvoiceQRService.build_invoice_qr_payload(invoice)
    invoice.qr_data_uri = InvoiceQRService.generate_qr_data_uri(payload)

    context = _build_invoice_list_context(request, form_mode='detail')
    context['selected_invoice'] = invoice
    context['selected_items'] = list(invoice.items.all())
    return render(request, 'distributor/invoice_list.html', context)


@distributor_required
def invoice_pdf_view(request, invoice_id):
    """
    Exports a branded PDF invoice with dynamically embedded QR code via xhtml2pdf.
    """
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
        distributor=request.user,
    )
    pdf_bytes = InvoicePDFService.render_invoice_pdf(invoice)
    disposition = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'{disposition}; filename="Invoice_{invoice.invoice_number}.pdf"'
    return response


@distributor_required
@require_POST
def invoice_email_share_view(request, invoice_id):
    """Email the generated invoice PDF to the invoice's customer."""
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
        distributor=request.user,
    )
    email_sent, _recipient, email_msg = InvoiceEmailService.send_invoice_pdf_email(
        invoice,
        sender_user=request.user,
    )
    if email_sent:
        messages.success(request, email_msg)
    else:
        messages.error(request, email_msg)

    return redirect('invoice_detail', invoice_id=invoice.id)


# =========================================================================
# JSON API ENDPOINTS (ADMIN REGISTRATION & DISTRIBUTOR CUSTOMER REGISTRATION)
# =========================================================================

def _parse_api_payload(request):
    """Parse JSON request body or fallback to POST form data."""
    if request.content_type and 'application/json' in request.content_type:
        try:
            body = request.body.decode('utf-8') if request.body else '{}'
            data = json.loads(body or '{}')
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeDecodeError):
            return None
    return request.POST


@csrf_exempt
@require_POST
def api_admin_register_view(request):
    """
    JSON API endpoint to register an Admin user.
    Accepts full_name, email, phone, password, confirm_password (defaults confirm_password to password if omitted).
    """
    payload = _parse_api_payload(request)
    if payload is None:
        return JsonResponse({'success': False, 'message': 'Invalid JSON payload.'}, status=400)

    data = dict(payload.items()) if hasattr(payload, 'items') else {}
    if 'confirm_password' not in data and 'password' in data:
        data['confirm_password'] = data['password']

    form = AdminRegistrationForm(data)
    if form.is_valid():
        cleaned = form.cleaned_data
        user = User.objects.create_user(
            username=cleaned['email'],
            email=cleaned['email'],
            password=cleaned['password'],
            first_name=cleaned['full_name'],
            is_staff=True,
        )
        user.profile.role = UserProfile.Role.ADMIN
        user.profile.phone = cleaned['phone']
        user.profile.save()
        return JsonResponse({
            'success': True,
            'message': f"Admin account for {cleaned['full_name']} registered successfully.",
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'full_name': user.first_name,
                'phone': user.profile.phone,
                'role': user.profile.role,
            },
        }, status=201)

    return JsonResponse({
        'success': False,
        'message': 'Validation failed.',
        'errors': {field: list(errs) for field, errs in form.errors.items()},
    }, status=400)


@csrf_exempt
@require_POST
def api_distributor_customer_register_view(request):
    """
    JSON API endpoint for authenticated Distributors to register a new Customer.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'message': 'Authentication required.'}, status=401)
    if not is_distributor_user(request.user):
        return JsonResponse({'success': False, 'message': 'Distributor privileges required.'}, status=403)

    payload = _parse_api_payload(request)
    if payload is None:
        return JsonResponse({'success': False, 'message': 'Invalid JSON payload.'}, status=400)

    data = dict(payload.items()) if hasattr(payload, 'items') else {}
    form = CustomerForm(data, distributor=request.user)
    if form.is_valid():
        customer = form.save(commit=False)
        customer.distributor = request.user
        customer.save()
        return JsonResponse({
            'success': True,
            'message': f"Customer '{customer.name}' registered successfully.",
            'customer': {
                'id': customer.id,
                'name': customer.name,
                'email': customer.email,
                'phone': customer.phone,
                'company_name': customer.company_name,
                'address': customer.address,
                'city': customer.city,
                'state': customer.state,
                'postal_code': customer.postal_code,
                'gst_number': customer.gst_number,
            },
        }, status=201)

    return JsonResponse({
        'success': False,
        'message': 'Validation failed.',
        'errors': {field: list(errs) for field, errs in form.errors.items()},
    }, status=400)


# =========================================================================
# QR CODE DECODER & DISTRIBUTOR DATE-RANGE REPORTS
# =========================================================================

@distributor_required
def qr_decoder_view(request):
    """
    QR Code Decoder endpoint & UI accepting uploaded QR images, decoding via OpenCV,
    parsing invoice data, handling invalid/empty uploads, and displaying toast/alerts.
    """
    form = QRUploadForm(request.POST, request.FILES) if request.method == 'POST' else QRUploadForm()
    decoded_invoice = None
    matched_invoice = None

    if request.method == 'POST':
        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'
        if form.is_valid():
            uploaded_file = form.cleaned_data['qr_image']
            success, msg, parsed = InvoiceQRService.decode_qr_from_uploaded_file(uploaded_file)
            if success and parsed:
                decoded_invoice = parsed
                matched_invoice = (
                    Invoice.objects.filter(
                        distributor=request.user,
                        invoice_number=parsed['invoice_number'],
                    )
                    .select_related('customer')
                    .prefetch_related('items__product')
                    .first()
                )
                messages.success(request, msg)
                if is_ajax:
                    return JsonResponse({'success': True, 'message': msg, 'invoice': parsed})
            else:
                messages.error(request, msg)
                if is_ajax:
                    return JsonResponse({'success': False, 'message': msg}, status=400)
        else:
            err = next(iter(form.errors.values()))[0] if form.errors else "Please upload a valid QR code image."
            messages.error(request, err)
            if is_ajax:
                return JsonResponse({'success': False, 'message': err}, status=400)

    return render(request, 'distributor/qr_scanner.html', {
        'form': form,
        'decoded_invoice': decoded_invoice,
        'matched_invoice': matched_invoice,
    })


@distributor_required
def distributor_reports_view(request):
    """
    Distributor Date-Range Report view displaying filtered invoices, total count,
    amount collected, and PDF download option.
    """
    base_invoices = (
        Invoice.objects.filter(distributor=request.user)
        .select_related('customer')
        .prefetch_related('items__product')
    )
    report_ctx = _build_date_range_report(request, base_invoices)
    return render(request, 'distributor/reports.html', report_ctx)


@distributor_required
def distributor_reports_pdf_view(request):
    """Downloads the Distributor date-range invoice report as PDF via xhtml2pdf."""
    base_invoices = (
        Invoice.objects.filter(distributor=request.user)
        .select_related('customer')
        .prefetch_related('items__product')
    )
    report_ctx = _build_date_range_report(request, base_invoices)
    if not report_ctx['report_generated'] and ('start_date' in request.GET or 'end_date' in request.GET):
        return redirect('distributor_reports')

    invoices = list(report_ctx['range_invoices'])
    pdf_bytes = ReportPDFService.render_date_range_report_pdf(
        invoices=invoices,
        start_date=report_ctx['report_start_date'],
        end_date=report_ctx['report_end_date'],
        total_invoices=report_ctx['range_invoice_count'],
        amount_collected=report_ctx['range_amount_collected'],
        total_billed=report_ctx['range_total_billed'],
        status_label=request.GET.get('status') or 'All Statuses',
        portal_title='Distributor Sales & Collection Report',
        generated_by=request.user.get_full_name() or request.user.username,
    )
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="Distributor_Billing_Report.pdf"'
    return response


# =========================================================================
# ADMIN DATA MANAGEMENT VIEWS (FULL ACCESS: VIEW, ADD, EDIT, DELETE)
# =========================================================================

def _admin_distributors_queryset():
    return User.objects.filter(profile__role=UserProfile.Role.DISTRIBUTOR).select_related('profile')


def _admin_admins_queryset():
    return User.objects.filter(profile__role=UserProfile.Role.ADMIN).select_related('profile')


def _build_admin_distributor_context(request, form=None, form_mode='list', editing_user=None):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    distributors = (
        _admin_distributors_queryset()
        .annotate(
            customers_count=Count('customers', distinct=True),
            products_count=Count('products', distinct=True),
            invoices_count=Count('invoices', distinct=True, filter=~Q(invoices__status=Invoice.Status.CANCELLED)),
        )
        .order_by('-date_joined')
    )
    if query:
        distributors = distributors.filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query) |
            Q(username__icontains=query) |
            Q(profile__phone__icontains=query) |
            Q(profile__company_name__icontains=query)
        )
    if status_filter == 'active':
        distributors = distributors.filter(is_active=True)
    elif status_filter == 'inactive':
        distributors = distributors.filter(is_active=False)

    paginator = Paginator(distributors, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    all_dist = _admin_distributors_queryset()
    return {
        'distributors': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'total_count': all_dist.count(),
        'active_count': all_dist.filter(is_active=True).count(),
        'form': form or AdminDistributorForm(),
        'form_mode': form_mode,
        'editing_user': editing_user,
    }


@admin_required
def admin_distributor_list_view(request):
    return render(request, 'admin/distributor_list.html', _build_admin_distributor_context(request, form_mode='list'))


@admin_required
def admin_distributor_add_view(request):
    form = AdminDistributorForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            cleaned = form.cleaned_data
            with transaction.atomic():
                user = User.objects.create_user(
                    username=cleaned['email'],
                    email=cleaned['email'],
                    password=cleaned['password'],
                    first_name=cleaned['full_name'],
                    is_active=cleaned.get('is_active', True),
                )
                profile = user.profile
                profile.role = UserProfile.Role.DISTRIBUTOR
                profile.phone = cleaned.get('phone', '')
                profile.company_name = cleaned.get('company_name', '').strip()
                profile.address = cleaned.get('address', '').strip()
                profile.gst_number = cleaned.get('gst_number', '').strip()
                profile.save()
            messages.success(request, f"Distributor '{cleaned['full_name']}' created successfully.")
            return redirect('admin_distributor_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/distributor_list.html',
        _build_admin_distributor_context(request, form=form, form_mode='add'),
    )


@admin_required
def admin_distributor_edit_view(request, user_id):
    dist_user = get_object_or_404(_admin_distributors_queryset(), pk=user_id)
    profile = dist_user.profile
    initial = {
        'full_name': dist_user.get_full_name() or dist_user.first_name or dist_user.username,
        'email': dist_user.email,
        'phone': profile.phone,
        'company_name': profile.company_name,
        'address': profile.address,
        'gst_number': profile.gst_number,
        'is_active': dist_user.is_active,
    }
    form = AdminDistributorForm(request.POST or None, initial=initial, user_instance=dist_user)
    if request.method == 'POST':
        if form.is_valid():
            cleaned = form.cleaned_data
            with transaction.atomic():
                dist_user.first_name = cleaned['full_name']
                dist_user.last_name = ''
                dist_user.email = cleaned['email']
                dist_user.username = cleaned['email']
                dist_user.is_active = cleaned.get('is_active', False)
                if cleaned.get('password'):
                    dist_user.set_password(cleaned['password'])
                dist_user.save()

                profile.phone = cleaned.get('phone', '')
                profile.company_name = cleaned.get('company_name', '').strip()
                profile.address = cleaned.get('address', '').strip()
                profile.gst_number = cleaned.get('gst_number', '').strip()
                profile.save()
            messages.success(request, f"Distributor '{cleaned['full_name']}' updated successfully.")
            return redirect('admin_distributor_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/distributor_list.html',
        _build_admin_distributor_context(request, form=form, form_mode='edit', editing_user=dist_user),
    )


@admin_required
@require_POST
def admin_distributor_delete_view(request, user_id):
    dist_user = get_object_or_404(_admin_distributors_queryset(), pk=user_id)
    display_name = dist_user.get_full_name() or dist_user.username
    if dist_user.invoices.exists():
        messages.error(
            request,
            f"Cannot delete distributor '{display_name}' because invoices are linked to this account. You can deactivate the account instead."
        )
        return redirect('admin_distributor_list')
    try:
        dist_user.delete()
        messages.success(request, f"Distributor '{display_name}' deleted permanently.")
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete distributor '{display_name}' because protected billing records reference it."
        )
    return redirect('admin_distributor_list')


def _build_admin_customer_context(request, form=None, form_mode='list', customer=None):
    query = request.GET.get('q', '').strip()
    dist_filter = request.GET.get('distributor', '').strip()

    customers = Customer.objects.select_related('distributor').annotate(
        invoice_count=Count('invoices', distinct=True, filter=~Q(invoices__status=Invoice.Status.CANCELLED)),
        total_billed=Coalesce(Sum('invoices__grand_total', filter=~Q(invoices__status=Invoice.Status.CANCELLED)), Decimal('0.00')),
    ).order_by('-created_at')

    if query:
        customers = customers.filter(
            Q(name__icontains=query) |
            Q(email__icontains=query) |
            Q(phone__icontains=query) |
            Q(city__icontains=query) |
            Q(company_name__icontains=query) |
            Q(distributor__first_name__icontains=query) |
            Q(distributor__username__icontains=query)
        )
    if dist_filter.isdigit():
        customers = customers.filter(distributor_id=int(dist_filter))

    paginator = Paginator(customers, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return {
        'customers': page_obj,
        'page_obj': page_obj,
        'query': query,
        'dist_filter': dist_filter,
        'distributors_list': _admin_distributors_queryset().order_by('first_name', 'username'),
        'total_count': Customer.objects.count(),
        'form': form or AdminCustomerForm(),
        'form_mode': form_mode,
        'customer': customer,
    }


@admin_required
def admin_customer_list_view(request):
    return render(request, 'admin/customer_list.html', _build_admin_customer_context(request, form_mode='list'))


@admin_required
def admin_customer_add_view(request):
    form = AdminCustomerForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Customer '{customer.name}' added successfully.")
            return redirect('admin_customer_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/customer_list.html',
        _build_admin_customer_context(request, form=form, form_mode='add'),
    )


@admin_required
def admin_customer_edit_view(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)
    form = AdminCustomerForm(request.POST or None, instance=customer)
    if request.method == 'POST':
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Customer '{updated.name}' updated successfully.")
            return redirect('admin_customer_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/customer_list.html',
        _build_admin_customer_context(request, form=form, form_mode='edit', customer=customer),
    )


@admin_required
@require_POST
def admin_customer_delete_view(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)
    name = customer.name
    try:
        customer.delete()
        messages.success(request, f"Customer '{name}' deleted successfully.")
    except ProtectedError:
        messages.error(request, f"Cannot delete '{name}' because invoices are linked to this customer.")
    return redirect('admin_customer_list')


def _build_admin_product_context(request, form=None, form_mode='list', product=None):
    query = request.GET.get('q', '').strip()
    dist_filter = request.GET.get('distributor', '').strip()
    stock_filter = request.GET.get('stock', '').strip()

    products = Product.objects.select_related('distributor').order_by('-created_at')
    if query:
        products = products.filter(
            Q(name__icontains=query) |
            Q(category__icontains=query) |
            Q(sku__icontains=query) |
            Q(hsn_code__icontains=query) |
            Q(distributor__first_name__icontains=query) |
            Q(distributor__username__icontains=query)
        )
    if dist_filter.isdigit():
        products = products.filter(distributor_id=int(dist_filter))
    if stock_filter == 'out':
        products = products.filter(stock=0)
    elif stock_filter == 'low':
        products = products.filter(stock__gte=1, stock__lte=5)
    elif stock_filter == 'in':
        products = products.filter(stock__gt=5)

    paginator = Paginator(products, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return {
        'products': page_obj,
        'page_obj': page_obj,
        'query': query,
        'dist_filter': dist_filter,
        'stock_filter': stock_filter,
        'distributors_list': _admin_distributors_queryset().order_by('first_name', 'username'),
        'total_count': Product.objects.count(),
        'low_stock_count': Product.objects.filter(stock__lte=5).count(),
        'form': form or AdminProductForm(),
        'form_mode': form_mode,
        'product': product,
    }


@admin_required
def admin_product_list_view(request):
    return render(request, 'admin/product_list.html', _build_admin_product_context(request, form_mode='list'))


@admin_required
def admin_product_add_view(request):
    form = AdminProductForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            product = form.save()
            messages.success(request, f"Product '{product.name}' added successfully.")
            return redirect('admin_product_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/product_list.html',
        _build_admin_product_context(request, form=form, form_mode='add'),
    )


@admin_required
def admin_product_edit_view(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    form = AdminProductForm(request.POST or None, instance=product)
    if request.method == 'POST':
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Product '{updated.name}' updated successfully.")
            return redirect('admin_product_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/product_list.html',
        _build_admin_product_context(request, form=form, form_mode='edit', product=product),
    )


@admin_required
@require_POST
def admin_product_delete_view(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    name = product.name
    try:
        product.delete()
        messages.success(request, f"Product '{name}' deleted successfully.")
    except ProtectedError:
        messages.error(request, f"Cannot delete '{name}' because it is linked to existing invoices.")
    return redirect('admin_product_list')


def _build_admin_invoice_context(request, form_mode='list', selected_invoice=None, edit_form=None):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    dist_filter = request.GET.get('distributor', '').strip()

    invoices = (
        Invoice.objects.select_related('customer', 'distributor')
        .prefetch_related('items__product')
        .order_by('-issued_at')
    )
    if query:
        invoices = invoices.filter(
            Q(invoice_number__icontains=query) |
            Q(customer__name__icontains=query) |
            Q(customer__email__icontains=query) |
            Q(distributor__first_name__icontains=query) |
            Q(distributor__username__icontains=query) |
            Q(items__product_name__icontains=query)
        ).distinct()
    if status_filter:
        invoices = invoices.filter(status=status_filter)
    if dist_filter.isdigit():
        invoices = invoices.filter(distributor_id=int(dist_filter))

    paginator = Paginator(invoices, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    for inv in page_obj:
        payload = inv.qr_code_data or InvoiceQRService.build_invoice_qr_payload(inv)
        inv.qr_data_uri = InvoiceQRService.generate_qr_data_uri(payload)

    all_invoices = Invoice.objects.all()
    return {
        'invoices': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'dist_filter': dist_filter,
        'status_choices': Invoice.Status.choices,
        'distributors_list': _admin_distributors_queryset().order_by('first_name', 'username'),
        'total_count': all_invoices.count(),
        'paid_count': all_invoices.filter(status=Invoice.Status.PAID).count(),
        'form_mode': form_mode,
        'selected_invoice': selected_invoice,
        'selected_items': list(selected_invoice.items.all()) if selected_invoice else [],
        'edit_form': edit_form,
    }


@admin_required
def admin_invoice_list_view(request):
    return render(request, 'admin/invoice_list.html', _build_admin_invoice_context(request, form_mode='list'))


@admin_required
def admin_invoice_detail_view(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
    )
    payload = invoice.qr_code_data or InvoiceQRService.build_invoice_qr_payload(invoice)
    invoice.qr_data_uri = InvoiceQRService.generate_qr_data_uri(payload)
    edit_form = AdminInvoiceUpdateForm(instance=invoice)
    return render(
        request,
        'admin/invoice_list.html',
        _build_admin_invoice_context(request, form_mode='detail', selected_invoice=invoice, edit_form=edit_form),
    )


@admin_required
def admin_invoice_edit_view(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
    )
    old_status = invoice.status
    form = AdminInvoiceUpdateForm(request.POST or None, instance=invoice)
    if request.method == 'POST':
        if form.is_valid():
            with transaction.atomic():
                updated = form.save(commit=False)
                new_status = updated.status
                if old_status != Invoice.Status.CANCELLED and new_status == Invoice.Status.CANCELLED:
                    for item in invoice.items.select_related('product'):
                        product = Product.objects.select_for_update().get(pk=item.product_id)
                        product.stock += item.quantity
                        product.save(update_fields=['stock', 'updated_at'])
                elif old_status == Invoice.Status.CANCELLED and new_status != Invoice.Status.CANCELLED:
                    for item in invoice.items.select_related('product'):
                        product = Product.objects.select_for_update().get(pk=item.product_id)
                        product.stock = max(0, product.stock - item.quantity)
                        product.save(update_fields=['stock', 'updated_at'])
                updated.qr_code_data = InvoiceQRService.build_invoice_qr_payload(updated)
                updated.save(update_fields=['status', 'notes', 'qr_code_data', 'updated_at'])
            messages.success(request, f"Invoice {updated.invoice_number} updated to '{updated.get_status_display()}'.")
            return redirect('admin_invoice_detail', invoice_id=updated.id)
        messages.error(request, _first_form_error(form))

    payload = invoice.qr_code_data or InvoiceQRService.build_invoice_qr_payload(invoice)
    invoice.qr_data_uri = InvoiceQRService.generate_qr_data_uri(payload)
    return render(
        request,
        'admin/invoice_list.html',
        _build_admin_invoice_context(request, form_mode='detail', selected_invoice=invoice, edit_form=form),
    )


@admin_required
def admin_invoice_pdf_view(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
    )
    pdf_bytes = InvoicePDFService.render_invoice_pdf(invoice)
    disposition = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'{disposition}; filename="Invoice_{invoice.invoice_number}.pdf"'
    return response


@admin_required
@require_POST
def admin_invoice_email_view(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'distributor').prefetch_related('items__product'),
        pk=invoice_id,
    )
    email_sent, _recipient, email_msg = InvoiceEmailService.send_invoice_pdf_email(
        invoice,
        sender_user=invoice.distributor,
    )
    if email_sent:
        messages.success(request, email_msg)
    else:
        messages.error(request, email_msg)
    return redirect('admin_invoice_detail', invoice_id=invoice.id)


@admin_required
@require_POST
def admin_invoice_delete_view(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.prefetch_related('items__product'),
        pk=invoice_id,
    )
    inv_number = invoice.invoice_number
    with transaction.atomic():
        if invoice.status != Invoice.Status.CANCELLED:
            for item in invoice.items.select_related('product'):
                product = Product.objects.select_for_update().get(pk=item.product_id)
                product.stock += item.quantity
                product.save(update_fields=['stock', 'updated_at'])
        invoice.delete()
    messages.success(request, f"Invoice {inv_number} deleted and inventory stock restored.")
    return redirect('admin_invoice_list')


def _build_admin_user_context(request, form=None, form_mode='list', editing_user=None):
    query = request.GET.get('q', '').strip()
    admins = _admin_admins_queryset().order_by('-date_joined')
    if query:
        admins = admins.filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query) |
            Q(username__icontains=query) |
            Q(profile__phone__icontains=query)
        )
    paginator = Paginator(admins, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return {
        'admin_users': page_obj,
        'page_obj': page_obj,
        'query': query,
        'total_count': _admin_admins_queryset().count(),
        'form': form or AdminUserManageForm(),
        'form_mode': form_mode,
        'editing_user': editing_user,
    }


@admin_required
def admin_user_list_view(request):
    return render(request, 'admin/admin_user_list.html', _build_admin_user_context(request, form_mode='list'))


@admin_required
def admin_user_add_view(request):
    form = AdminUserManageForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            cleaned = form.cleaned_data
            with transaction.atomic():
                user = User.objects.create_user(
                    username=cleaned['email'],
                    email=cleaned['email'],
                    password=cleaned['password'],
                    first_name=cleaned['full_name'],
                    is_staff=True,
                    is_active=cleaned.get('is_active', True),
                )
                profile = user.profile
                profile.role = UserProfile.Role.ADMIN
                profile.phone = cleaned.get('phone', '')
                profile.save()
            messages.success(request, f"Administrator '{cleaned['full_name']}' created successfully.")
            return redirect('admin_user_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/admin_user_list.html',
        _build_admin_user_context(request, form=form, form_mode='add'),
    )


@admin_required
def admin_user_edit_view(request, user_id):
    target_user = get_object_or_404(_admin_admins_queryset(), pk=user_id)
    initial = {
        'full_name': target_user.get_full_name() or target_user.first_name or target_user.username,
        'email': target_user.email,
        'phone': target_user.profile.phone if hasattr(target_user, 'profile') else '',
        'is_active': target_user.is_active,
    }
    form = AdminUserManageForm(request.POST or None, initial=initial, user_instance=target_user)
    if request.method == 'POST':
        if form.is_valid():
            cleaned = form.cleaned_data
            if target_user.pk == request.user.pk and not cleaned.get('is_active', False):
                messages.error(request, "You cannot deactivate your own currently logged-in administrator account.")
                return redirect('admin_user_edit', user_id=target_user.pk)
            with transaction.atomic():
                target_user.first_name = cleaned['full_name']
                target_user.last_name = ''
                target_user.email = cleaned['email']
                target_user.username = cleaned['email']
                target_user.is_active = cleaned.get('is_active', False)
                if cleaned.get('password'):
                    target_user.set_password(cleaned['password'])
                target_user.save()

                target_user.profile.phone = cleaned.get('phone', '')
                target_user.profile.save()
            messages.success(request, f"Administrator '{cleaned['full_name']}' updated successfully.")
            return redirect('admin_user_list')
        messages.error(request, _first_form_error(form))

    return render(
        request,
        'admin/admin_user_list.html',
        _build_admin_user_context(request, form=form, form_mode='edit', editing_user=target_user),
    )


@admin_required
@require_POST
def admin_user_delete_view(request, user_id):
    target_user = get_object_or_404(_admin_admins_queryset(), pk=user_id)
    if target_user.pk == request.user.pk:
        messages.error(request, "You cannot delete your own currently logged-in administrator account.")
        return redirect('admin_user_list')
    display_name = target_user.get_full_name() or target_user.username
    target_user.delete()
    messages.success(request, f"Administrator '{display_name}' deleted permanently.")
    return redirect('admin_user_list')
