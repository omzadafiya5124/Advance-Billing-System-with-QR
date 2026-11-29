from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    """
    Profile model extending Django's built-in User model with role separation.
    Minimum structure required for Admin vs Distributor roles.
    """
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin'
        DISTRIBUTOR = 'DISTRIBUTOR', 'Distributor'

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.DISTRIBUTOR,
        help_text="Designates the access role (Admin or Distributor)"
    )
    phone = models.CharField(
        max_length=20,
        blank=True,
        default='',
        help_text="Contact phone number"
    )
    company_name = models.CharField(
        max_length=150,
        blank=True,
        default='',
        help_text="Business or company name"
    )
    address = models.TextField(
        blank=True,
        default='',
        help_text="Distributor business address"
    )
    gst_number = models.CharField(
        max_length=30,
        blank=True,
        default='',
        help_text="Optional GST / Tax ID"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    """
    Ensure every User has an associated UserProfile.
    Staff/superusers default to ADMIN; standard users default to DISTRIBUTOR.
    """
    if created:
        role = UserProfile.Role.ADMIN if (instance.is_staff or instance.is_superuser) else UserProfile.Role.DISTRIBUTOR
        UserProfile.objects.create(user=instance, role=role)
    else:
        if hasattr(instance, 'profile'):
            instance.profile.save()
        else:
            role = UserProfile.Role.ADMIN if (instance.is_staff or instance.is_superuser) else UserProfile.Role.DISTRIBUTOR
            UserProfile.objects.create(user=instance, role=role)


class OTPVerification(models.Model):
    """
    Temporary database storage for OTP codes.
    Supports password recovery and verification for both Admin and Distributor portals
    without duplicating authentication logic.
    """
    class Purpose(models.TextChoices):
        PASSWORD_RESET = 'PASSWORD_RESET', 'Password Reset'
        DISTRIBUTOR_REGISTRATION = 'DISTRIBUTOR_REGISTRATION', 'Distributor Registration'
        GENERAL_VERIFICATION = 'GENERAL_VERIFICATION', 'General Verification'

    class Portal(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin Portal'
        DISTRIBUTOR = 'DISTRIBUTOR', 'Distributor Portal'

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='otp_verifications',
        help_text="Associated user account (if identifier matches existing account)"
    )
    identifier = models.CharField(
        max_length=255,
        db_index=True,
        help_text="Email address or username identifier requesting the OTP"
    )
    otp_code = models.CharField(
        max_length=10,
        help_text="Secure randomly generated 6-digit numeric verification code"
    )
    purpose = models.CharField(
        max_length=50,
        choices=Purpose.choices,
        default=Purpose.PASSWORD_RESET,
        help_text="Purpose for OTP generation"
    )
    portal = models.CharField(
        max_length=20,
        choices=Portal.choices,
        default=Portal.DISTRIBUTOR,
        help_text="Associated portal initiating recovery (Admin or Distributor)"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the OTP was generated"
    )
    expires_at = models.DateTimeField(
        help_text="Timestamp when the OTP expires"
    )
    is_verified = models.BooleanField(
        default=False,
        help_text="Whether this OTP has been successfully validated"
    )
    attempt_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of unsuccessful verification attempts"
    )
    max_attempts = models.PositiveIntegerField(
        default=5,
        help_text="Maximum allowed attempts before code is invalidated"
    )
    used_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when OTP was consumed (e.g. password changed)"
    )

    class Meta:
        verbose_name = 'OTP Verification'
        verbose_name_plural = 'OTP Verifications'
        ordering = ['-created_at']

    def __str__(self):
        status = "Verified" if self.is_verified else ("Used" if self.used_at else ("Expired" if self.is_expired() else "Active"))
        return f"{self.identifier} ({self.portal} - {self.otp_code}) [{status}]"

    def is_expired(self):
        """Returns True if current time has surpassed the expiration timestamp."""
        from django.utils import timezone
        return timezone.now() > self.expires_at

    def is_usable(self):
        """Returns True if the OTP is active, unexpired, unconsumed, and attempts within limit."""
        return (
            not self.is_verified and
            self.used_at is None and
            not self.is_expired() and
            self.attempt_count < self.max_attempts
        )


class Customer(models.Model):
    """
    Customer record managed by a Distributor for billing and QR invoicing.
    Stores core contact details (name, email, phone, address) and optional billing metadata.
    """
    distributor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='customers',
        null=True,
        blank=True,
        help_text="Distributor account managing this customer"
    )
    name = models.CharField(
        max_length=150,
        help_text="Customer full name"
    )
    email = models.EmailField(
        max_length=254,
        db_index=True,
        help_text="Customer email address"
    )
    phone = models.CharField(
        max_length=20,
        db_index=True,
        help_text="Customer contact phone number"
    )
    address = models.TextField(
        help_text="Customer street or billing address"
    )
    company_name = models.CharField(
        max_length=150,
        blank=True,
        default='',
        help_text="Optional business or shop name"
    )
    city = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="City"
    )
    state = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="State or province"
    )
    postal_code = models.CharField(
        max_length=20,
        blank=True,
        default='',
        help_text="Postal / ZIP code"
    )
    gst_number = models.CharField(
        max_length=30,
        blank=True,
        default='',
        help_text="Optional GST / Tax ID for billing"
    )
    notes = models.TextField(
        blank=True,
        default='',
        help_text="Optional notes"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Customer'
        verbose_name_plural = 'Customers'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.email})"

    def full_address(self):
        """Return formatted single-line address including optional city/state/postal code."""
        parts = [self.address.strip()]
        for part in (self.city, self.state, self.postal_code):
            if part and part.strip():
                parts.append(part.strip())
        return ', '.join(parts)


class Product(models.Model):
    """
    Product catalog item managed by a Distributor for billing and invoicing.
    Stores pricing, inventory stock, GST rate, category, and optional SKU/HSN metadata.
    """
    distributor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='products',
        null=True,
        blank=True,
        help_text="Distributor account owning this product"
    )
    name = models.CharField(
        max_length=150,
        db_index=True,
        help_text="Product name"
    )
    sku = models.CharField(
        max_length=50,
        blank=True,
        default='',
        db_index=True,
        help_text="Optional Stock Keeping Unit code"
    )
    category = models.CharField(
        max_length=100,
        db_index=True,
        help_text="Product category"
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Unit selling price before GST"
    )
    stock = models.PositiveIntegerField(
        default=0,
        help_text="Available inventory stock quantity"
    )
    gst_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('18.00'),
        help_text="GST tax percentage (e.g. 0, 5, 12, 18, 28)"
    )
    unit = models.CharField(
        max_length=30,
        blank=True,
        default='pcs',
        help_text="Measurement unit (e.g. pcs, kg, box, ltr)"
    )
    hsn_code = models.CharField(
        max_length=20,
        blank=True,
        default='',
        help_text="Optional HSN / SAC code"
    )
    description = models.TextField(
        blank=True,
        default='',
        help_text="Optional product description"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Product'
        verbose_name_plural = 'Products'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.category})"

    def gst_amount_per_unit(self):
        """Calculate GST amount per unit rounded to 2 decimal places."""
        return ((self.price * self.gst_rate) / Decimal('100')).quantize(Decimal('0.01'))

    def price_with_gst(self):
        """Return unit price inclusive of GST."""
        return (self.price + self.gst_amount_per_unit()).quantize(Decimal('0.01'))


class Invoice(models.Model):
    """
    Billing invoice linked to a Distributor and an existing Customer.
    Aggregates line-item subtotals, GST totals, and grand total for QR billing.
    """
    class Status(models.TextChoices):
        UNPAID = 'UNPAID', 'Unpaid'
        PAID = 'PAID', 'Paid'
        PARTIAL = 'PARTIAL', 'Partially Paid'
        CANCELLED = 'CANCELLED', 'Cancelled'

    distributor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='invoices',
        help_text="Distributor issuing this invoice"
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name='invoices',
        help_text="Customer billed on this invoice"
    )
    invoice_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        help_text="Unique invoice reference number"
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UNPAID
    )
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    total_discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    total_gst = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    grand_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    qr_code_data = models.TextField(
        blank=True,
        default='',
        help_text="Payload encoded into the billing QR code"
    )
    notes = models.TextField(blank=True, default='')
    issued_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Invoice'
        verbose_name_plural = 'Invoices'
        ordering = ['-issued_at']

    def __str__(self):
        return f"{self.invoice_number} - {self.customer.name}"

    def product_summary(self):
        """Return concise summary of products and quantities on this invoice."""
        items = list(self.items.all())
        if not items:
            return "No items"
        parts = [f"{(it.product_name or it.product.name)} x {it.quantity}" for it in items[:3]]
        if len(items) > 3:
            parts.append(f"+{len(items) - 3} more")
        return ", ".join(parts)

    def recalculate_totals(self, save=True):
        """Recompute subtotal, total_discount, total_gst, and grand_total from related InvoiceItems."""
        items = self.items.all()
        subtotal = Decimal('0.00')
        total_discount = Decimal('0.00')
        total_gst = Decimal('0.00')
        for item in items:
            subtotal += (item.unit_price or Decimal('0.00')) * Decimal(item.quantity)
            total_discount += item.discount_amount or Decimal('0.00')
            total_gst += item.gst_amount or Decimal('0.00')
        self.subtotal = subtotal.quantize(Decimal('0.01'))
        self.total_discount = total_discount.quantize(Decimal('0.01'))
        self.total_gst = total_gst.quantize(Decimal('0.01'))
        self.grand_total = max(
            Decimal('0.00'),
            (self.subtotal - self.total_discount + self.total_gst)
        ).quantize(Decimal('0.01'))
        if save:
            self.save(update_fields=['subtotal', 'total_discount', 'total_gst', 'grand_total', 'updated_at'])


class InvoiceItem(models.Model):
    """
    Individual product line item belonging to an Invoice and referencing an existing Product.
    """
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='items',
        help_text="Parent invoice"
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='invoice_items',
        help_text="Referenced product from catalog"
    )
    product_name = models.CharField(
        max_length=150,
        blank=True,
        default='',
        help_text="Product name snapshot at billing time"
    )
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True
    )
    gst_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00')
    )
    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    gst_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    line_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )

    class Meta:
        verbose_name = 'Invoice Item'
        verbose_name_plural = 'Invoice Items'

    def __str__(self):
        return f"{self.product_name or self.product.name} x {self.quantity}"

    def save(self, *args, **kwargs):
        if self.product_id:
            if not self.product_name:
                self.product_name = self.product.name
            if self.unit_price is None:
                self.unit_price = self.product.price
            if self.gst_rate is None:
                self.gst_rate = self.product.gst_rate

        base_amount = (self.unit_price or Decimal('0.00')) * Decimal(self.quantity)
        disc_pct = min(Decimal('100.00'), max(Decimal('0.00'), self.discount_percent or Decimal('0.00')))
        self.discount_percent = disc_pct
        self.discount_amount = ((base_amount * disc_pct) / Decimal('100')).quantize(Decimal('0.01'))
        taxable_amount = max(Decimal('0.00'), base_amount - self.discount_amount)
        rate = self.gst_rate or Decimal('0.00')
        self.gst_amount = ((taxable_amount * rate) / Decimal('100')).quantize(Decimal('0.01'))
        self.line_total = (taxable_amount + self.gst_amount).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)
