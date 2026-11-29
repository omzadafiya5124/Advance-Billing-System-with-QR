from .models import Customer, Product, Invoice


def distributor_shell_context(request):
    """
    Provides live sidebar counts and user display initials for authenticated
    Distributor workspace pages without duplicating queries across views.
    """
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}

    full_name = (user.get_full_name() or user.username or 'D').strip()
    parts = [p for p in full_name.split() if p]
    if len(parts) >= 2:
        initials = (parts[0][0] + parts[1][0]).upper()
    else:
        initials = full_name[:2].upper()

    return {
        'nav_display_name': full_name,
        'nav_initials': initials,
        'nav_customer_count': Customer.objects.filter(distributor=user).count(),
        'nav_product_count': Product.objects.filter(distributor=user).count(),
        'nav_invoice_count': Invoice.objects.filter(distributor=user).count(),
    }
