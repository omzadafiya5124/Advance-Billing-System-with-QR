from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import UserProfile, OTPVerification, Customer, Product, Invoice, InvoiceItem


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = 'Profile'


class UserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff', 'get_role')

    def get_role(self, instance):
        if hasattr(instance, 'profile'):
            return instance.profile.get_role_display()
        return '-'
    get_role.short_description = 'Role'


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ('identifier', 'portal', 'purpose', 'is_verified', 'attempt_count', 'created_at', 'expires_at', 'used_at')
    list_filter = ('portal', 'purpose', 'is_verified')
    search_fields = ('identifier',)
    readonly_fields = ('otp_code', 'created_at')


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'city', 'distributor', 'is_active', 'created_at')
    list_filter = ('is_active', 'city', 'state', 'created_at')
    search_fields = ('name', 'email', 'phone', 'company_name', 'gst_number', 'address')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'sku', 'price', 'stock', 'gst_rate', 'distributor', 'is_active')
    list_filter = ('category', 'is_active', 'gst_rate')
    search_fields = ('name', 'category', 'sku', 'hsn_code')
    readonly_fields = ('created_at', 'updated_at')


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    readonly_fields = ('gst_amount', 'line_total')


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'customer', 'distributor', 'status', 'grand_total', 'issued_at')
    list_filter = ('status', 'issued_at')
    search_fields = ('invoice_number', 'customer__name', 'customer__email')
    readonly_fields = ('issued_at', 'updated_at')
    inlines = (InvoiceItemInline,)


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
admin.site.register(UserProfile)
