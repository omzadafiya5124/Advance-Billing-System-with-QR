"""
Authentication and Registration Forms for Advance Billing System with QR.
Includes custom clean methods and field-level validation rules.
"""

from decimal import Decimal
import re
from django import forms
from django.forms import BaseFormSet, formset_factory
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from .models import UserProfile, OTPVerification, Customer, Product, Invoice


def _validate_phone_value(phone):
    phone = (phone or '').strip()
    if not phone:
        raise ValidationError("Phone number is required.")
    digits_only = re.sub(r'[\s\-\(\)\+]', '', phone)
    if not digits_only.isdigit() or len(digits_only) < 7 or len(digits_only) > 15:
        raise ValidationError("Please enter a valid phone number (7 to 15 digits).")
    return phone


def _validate_gst_value(gst):
    gst = (gst or '').strip().upper()
    if gst and not re.match(r'^[A-Z0-9]{5,20}$', gst):
        raise ValidationError("GST / Tax ID must be 5 to 20 alphanumeric characters.")
    return gst


class ForgotPasswordRequestForm(forms.Form):
    """
    Initial step form asking for the user's registered email or username.
    """
    identifier = forms.CharField(
        label="Email Address or Username",
        max_length=254,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your registered email address',
            'autocomplete': 'email',
            'autofocus': True,
        })
    )

    def clean_identifier(self):
        identifier = self.cleaned_data.get('identifier', '').strip()
        if not identifier:
            raise ValidationError("Please provide your registered email address or username.")
        return identifier


class OTPVerificationForm(forms.Form):
    """
    Step 2 verification form for the 6-digit numeric OTP.
    """
    otp_code = forms.CharField(
        label="Verification Code",
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-input otp-single-hidden',
            'placeholder': '6-digit OTP',
            'pattern': '[0-9]{6}',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
        })
    )

    def clean_otp_code(self):
        code = self.cleaned_data.get('otp_code', '').strip()
        if not code:
            raise ValidationError("Please enter the 6-digit verification code.")
        if not code.isdigit() or len(code) != 6:
            raise ValidationError("Verification code must be exactly 6 numeric digits.")
        return code


class ResetPasswordForm(forms.Form):
    """
    Step 3 form to set a new password following successful OTP verification.
    """
    new_password = forms.CharField(
        label="New Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter new password (min. 8 characters)',
            'autocomplete': 'new-password',
            'id': 'new_password',
        })
    )
    confirm_password = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Re-enter your new password',
            'autocomplete': 'new-password',
            'id': 'confirm_password',
        })
    )

    def clean_new_password(self):
        password = self.cleaned_data.get('new_password')
        if len(password) < 8:
            raise ValidationError("Password must contain at least 8 characters.")
        # Apply Django's built-in password validation rules
        validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('new_password')
        p2 = cleaned_data.get('confirm_password')

        if p1 and p2 and p1 != p2:
            self.add_error('confirm_password', "Passwords do not match. Please re-enter.")
        return cleaned_data


class DistributorRegistrationForm(forms.Form):
    """
    Task 3: Distributor Registration Form.
    Fields: Full Name, Email, Phone Number, Password.
    Includes custom field validation and formatting.
    """
    full_name = forms.CharField(
        label="Full Name",
        max_length=150,
        error_messages={'required': "Full name is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your full name',
            'autocomplete': 'name',
            'id': 'reg_full_name',
        })
    )
    email = forms.EmailField(
        label="Email Address",
        max_length=254,
        error_messages={
            'required': "Email address is required.",
            'invalid': "Enter a valid email address.",
        },
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email',
            'id': 'reg_email',
        })
    )
    phone = forms.CharField(
        label="Phone Number",
        max_length=10,
        error_messages={
            'required': "Phone number is required.",
            'max_length': "Please enter a valid phone number (exactly 10 numeric digits, no letters or symbols).",
        },
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter 10-digit mobile number',
            'autocomplete': 'tel',
            'inputmode': 'numeric',
            'maxlength': '10',
            'pattern': '[0-9]{10}',
            'id': 'reg_phone',
        })
    )
    password = forms.CharField(
        label="Password",
        error_messages={'required': "Password is required."},
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Create a secure password',
            'autocomplete': 'new-password',
            'id': 'reg_password',
        })
    )

    def clean_full_name(self):
        name = re.sub(r'\s+', ' ', self.cleaned_data.get('full_name', '').strip())
        if not name:
            raise ValidationError("Full name is required.")
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters long.")
        if not re.fullmatch(r'[A-Za-z\s]+', name):
            raise ValidationError("Full name must contain only alphabetic characters (numbers and special characters are not allowed).")
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        # Email format is validated by EmailField
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise ValidationError("Phone number is required.")
        if not re.fullmatch(r'\d{10}', phone):
            raise ValidationError("Please enter a valid phone number (exactly 10 numeric digits, no letters or symbols).")
        return phone

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not password:
            raise ValidationError("Password is required.")
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        # Django password validation
        validate_password(password)
        return password


class CustomerForm(forms.ModelForm):
    """
    Form to add a new Customer with strict field-level validations.
    Required fields: name, email, phone, address.
    Optional billing fields: company_name, city, state, postal_code, gst_number, notes.
    """

    class Meta:
        model = Customer
        fields = [
            'name',
            'email',
            'phone',
            'company_name',
            'address',
            'city',
            'state',
            'postal_code',
            'gst_number',
            'notes',
        ]
        error_messages = {
            'name': {'required': "Customer name is required."},
            'email': {
                'required': "Email address is required.",
                'invalid': "Enter a valid email address.",
            },
            'phone': {'required': "Phone number is required."},
            'address': {'required': "Address is required."},
        }
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Enter customer full name',
                'id': 'cust_name',
                'autocomplete': 'name',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-input',
                'placeholder': 'customer@example.com',
                'id': 'cust_email',
                'autocomplete': 'email',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'e.g. +91 9876543210',
                'id': 'cust_phone',
                'autocomplete': 'tel',
            }),
            'company_name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Optional business or shop name',
                'id': 'cust_company_name',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-input form-textarea no-icon',
                'placeholder': 'House/Shop No., Street, Area, Landmark',
                'id': 'cust_address',
                'rows': 3,
            }),
            'city': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'City',
                'id': 'cust_city',
            }),
            'state': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'State / Province',
                'id': 'cust_state',
            }),
            'postal_code': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'Postal / ZIP code',
                'id': 'cust_postal_code',
            }),
            'gst_number': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'Optional GST / Tax ID',
                'id': 'cust_gst_number',
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-input form-textarea no-icon',
                'placeholder': 'Optional billing or delivery notes',
                'id': 'cust_notes',
                'rows': 2,
            }),
        }

    def __init__(self, *args, distributor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.distributor = distributor
        self.fields['name'].required = True
        self.fields['email'].required = True
        self.fields['phone'].required = True
        self.fields['address'].required = True

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise ValidationError("Customer name is required.")
        if len(name) < 2:
            raise ValidationError("Customer name must be at least 2 characters long.")
        if not re.search(r'[a-zA-Z]', name):
            raise ValidationError("Customer name must contain letters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        qs = Customer.objects.filter(email__iexact=email)
        if self.distributor is not None:
            qs = qs.filter(distributor=self.distributor)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A customer with this email address already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise ValidationError("Phone number is required.")
        digits_only = re.sub(r'[\s\-\(\)\+]', '', phone)
        if not digits_only.isdigit() or len(digits_only) < 7 or len(digits_only) > 15:
            raise ValidationError("Please enter a valid phone number.")
        return phone

    def clean_address(self):
        address = self.cleaned_data.get('address', '').strip()
        if not address:
            raise ValidationError("Address is required.")
        if len(address) < 5:
            raise ValidationError("Please enter a complete address (at least 5 characters).")
        return address

    def clean_postal_code(self):
        postal_code = self.cleaned_data.get('postal_code', '').strip()
        if postal_code and not re.match(r'^[A-Za-z0-9\s\-]{4,10}$', postal_code):
            raise ValidationError("Please enter a valid postal/ZIP code (4 to 10 characters).")
        return postal_code

    def clean_gst_number(self):
        return _validate_gst_value(self.cleaned_data.get('gst_number', ''))


class DistributorProfileUpdateForm(forms.Form):
    """
    Form for updating Distributor profile fields with strict validation.
    """
    full_name = forms.CharField(
        label="Full Name",
        max_length=150,
        error_messages={'required': "Full name is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your full name',
            'id': 'prof_full_name',
        })
    )
    email = forms.EmailField(
        label="Email Address",
        max_length=254,
        error_messages={
            'required': "Email address is required.",
            'invalid': "Enter a valid email address.",
        },
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your email address',
            'id': 'prof_email',
        })
    )
    phone = forms.CharField(
        label="Phone Number",
        max_length=20,
        error_messages={'required': "Phone number is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'e.g. +91 9876543210',
            'id': 'prof_phone',
        })
    )
    company_name = forms.CharField(
        label="Business / Company Name",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Optional business or agency name',
            'id': 'prof_company_name',
        })
    )
    address = forms.CharField(
        label="Business Address",
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-input form-textarea no-icon',
            'placeholder': 'Optional office or billing address',
            'id': 'prof_address',
            'rows': 3,
        })
    )
    gst_number = forms.CharField(
        label="GST / Tax ID",
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Optional GST / Tax ID',
            'id': 'prof_gst_number',
        })
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_full_name(self):
        name = self.cleaned_data.get('full_name', '').strip()
        if not name:
            raise ValidationError("Full name is required.")
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters long.")
        if not re.search(r'[a-zA-Z]', name):
            raise ValidationError("Full name must contain letters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        qs = User.objects.filter(email__iexact=email)
        if self.user is not None:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise ValidationError("Another account is already using this email address.")
        return email

    def clean_phone(self):
        return _validate_phone_value(self.cleaned_data.get('phone', ''))

    def clean_company_name(self):
        return self.cleaned_data.get('company_name', '').strip()

    def clean_address(self):
        return self.cleaned_data.get('address', '').strip()

    def clean_gst_number(self):
        return _validate_gst_value(self.cleaned_data.get('gst_number', ''))


class ProductForm(forms.ModelForm):
    """
    Form to add or update a Product with numeric and business rule validations.
    Validates: price > 0, stock >= 0, 0 <= gst_rate <= 100, and optional SKU uniqueness.
    """

    class Meta:
        model = Product
        fields = [
            'name',
            'category',
            'sku',
            'price',
            'stock',
            'gst_rate',
            'unit',
            'hsn_code',
            'description',
        ]
        error_messages = {
            'name': {'required': "Product name is required."},
            'category': {'required': "Product category is required."},
            'price': {
                'required': "Price is required.",
                'invalid': "Enter a valid numeric price.",
            },
            'stock': {
                'required': "Stock quantity is required.",
                'invalid': "Enter a valid whole number for stock.",
                'min_value': "Stock cannot be negative.",
            },
            'gst_rate': {
                'required': "GST rate is required.",
                'invalid': "Enter a valid GST percentage.",
            },
        }
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Enter product name',
                'id': 'prod_name',
            }),
            'category': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'e.g. Electronics, Beverages, Stationery',
                'id': 'prod_category',
            }),
            'sku': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'Optional SKU code (e.g. PRD-101)',
                'id': 'prod_sku',
            }),
            'price': forms.NumberInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': '0.00',
                'step': '0.01',
                'min': '0.01',
                'id': 'prod_price',
            }),
            'stock': forms.NumberInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': '0',
                'min': '0',
                'step': '1',
                'id': 'prod_stock',
            }),
            'gst_rate': forms.NumberInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': '18.00',
                'step': '0.01',
                'min': '0',
                'max': '100',
                'id': 'prod_gst_rate',
            }),
            'unit': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'pcs, box, kg, ltr',
                'id': 'prod_unit',
            }),
            'hsn_code': forms.TextInput(attrs={
                'class': 'form-input no-icon',
                'placeholder': 'Optional HSN / SAC code',
                'id': 'prod_hsn_code',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-input form-textarea no-icon',
                'placeholder': 'Optional product specification or notes',
                'id': 'prod_description',
                'rows': 3,
            }),
        }

    def __init__(self, *args, distributor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.distributor = distributor
        self.fields['name'].required = True
        self.fields['category'].required = True
        self.fields['price'].required = True
        self.fields['stock'].required = True
        self.fields['gst_rate'].required = True

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise ValidationError("Product name is required.")
        if len(name) < 2:
            raise ValidationError("Product name must be at least 2 characters long.")
        if not re.search(r'[a-zA-Z0-9]', name):
            raise ValidationError("Product name must contain letters or numbers.")
        return name

    def clean_category(self):
        category = self.cleaned_data.get('category', '').strip()
        if not category:
            raise ValidationError("Product category is required.")
        if len(category) < 2:
            raise ValidationError("Category must be at least 2 characters long.")
        return category

    def clean_sku(self):
        sku = self.cleaned_data.get('sku', '').strip().upper()
        if sku:
            qs = Product.objects.filter(sku__iexact=sku)
            if self.distributor is not None:
                qs = qs.filter(distributor=self.distributor)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError("A product with this SKU code already exists.")
        return sku

    def clean_price(self):
        price = self.cleaned_data.get('price')
        if price is None:
            raise ValidationError("Price is required.")
        if price <= Decimal('0'):
            raise ValidationError("Price must be greater than 0.")
        return price

    def clean_stock(self):
        stock = self.cleaned_data.get('stock')
        if stock is None:
            raise ValidationError("Stock quantity is required.")
        if stock < 0:
            raise ValidationError("Stock cannot be negative.")
        return stock

    def clean_gst_rate(self):
        gst_rate = self.cleaned_data.get('gst_rate')
        if gst_rate is None:
            raise ValidationError("GST rate is required.")
        if gst_rate < Decimal('0') or gst_rate > Decimal('100'):
            raise ValidationError("GST rate must be between 0% and 100%.")
        return gst_rate

    def clean_unit(self):
        return self.cleaned_data.get('unit', '').strip() or 'pcs'

    def clean_hsn_code(self):
        hsn = self.cleaned_data.get('hsn_code', '').strip().upper()
        if hsn and not re.match(r'^[A-Z0-9]{2,20}$', hsn):
            raise ValidationError("HSN / SAC code must be 2 to 20 alphanumeric characters.")
        return hsn


class AdminRegistrationForm(forms.Form):
    """
    Front-end registration form for Admin accounts with field-level validation.
    """
    full_name = forms.CharField(
        label="Full Name",
        max_length=150,
        error_messages={'required': "Full name is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter administrator full name',
            'id': 'admin_full_name',
        })
    )
    email = forms.EmailField(
        label="Admin Email Address",
        max_length=254,
        error_messages={
            'required': "Email address is required.",
            'invalid': "Enter a valid email address.",
        },
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'admin@enterprise.com',
            'id': 'admin_email',
        })
    )
    phone = forms.CharField(
        label="Phone Number",
        max_length=20,
        error_messages={'required': "Phone number is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': '+91 9876543210',
            'id': 'admin_phone',
        })
    )
    password = forms.CharField(
        label="Password",
        error_messages={'required': "Password is required."},
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Create a strong password (min. 8 chars)',
            'id': 'admin_password',
        })
    )
    confirm_password = forms.CharField(
        label="Confirm Password",
        error_messages={'required': "Please confirm your password."},
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Re-enter your password',
            'id': 'admin_confirm_password',
        })
    )

    def clean_full_name(self):
        name = self.cleaned_data.get('full_name', '').strip()
        if not name:
            raise ValidationError("Full name is required.")
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters long.")
        if not re.search(r'[a-zA-Z]', name):
            raise ValidationError("Full name must contain letters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_phone(self):
        return _validate_phone_value(self.cleaned_data.get('phone', ''))

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not password:
            raise ValidationError("Password is required.")
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('password')
        p2 = cleaned_data.get('confirm_password')
        if p1 and p2 and p1 != p2:
            self.add_error('confirm_password', "Passwords do not match.")
        return cleaned_data


class InvoiceCreateForm(forms.Form):
    """
    Invoice header form fetching Customer options dynamically from the database.
    """
    customer = forms.ModelChoiceField(
        label="Select Customer",
        queryset=Customer.objects.none(),
        empty_label="-- Select Customer --",
        error_messages={'required': "Please select a customer."},
        widget=forms.Select(attrs={
            'class': 'form-input no-icon',
            'id': 'inv_customer',
        })
    )
    status = forms.ChoiceField(
        label="Payment Status",
        choices=Invoice.Status.choices,
        initial=Invoice.Status.UNPAID,
        widget=forms.Select(attrs={
            'class': 'form-input no-icon',
            'id': 'inv_status',
        })
    )
    notes = forms.CharField(
        label="Invoice Notes",
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Optional payment terms or delivery notes',
            'id': 'inv_notes',
        })
    )

    def __init__(self, *args, distributor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if distributor is not None:
            self.fields['customer'].queryset = Customer.objects.filter(
                distributor=distributor,
                is_active=True
            ).order_by('name')


class InvoiceItemLineForm(forms.Form):
    """
    Single dynamic product line item form fetching Product options dynamically from DB.
    """
    product = forms.ModelChoiceField(
        label="Product",
        queryset=Product.objects.none(),
        empty_label="-- Select Product --",
        error_messages={'required': "Select a product."},
        widget=forms.Select(attrs={
            'class': 'form-input no-icon inv-product-select',
        })
    )
    quantity = forms.IntegerField(
        label="Qty",
        min_value=1,
        initial=1,
        error_messages={
            'required': "Quantity is required.",
            'min_value': "Quantity must be at least 1.",
        },
        widget=forms.NumberInput(attrs={
            'class': 'form-input no-icon inv-qty-input',
            'min': '1',
            'step': '1',
        })
    )
    gst_rate = forms.DecimalField(
        label="GST %",
        min_value=Decimal('0.00'),
        max_value=Decimal('100.00'),
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-input no-icon inv-gst-input',
            'min': '0',
            'max': '100',
            'step': '0.01',
        })
    )
    discount_percent = forms.DecimalField(
        label="Discount %",
        min_value=Decimal('0.00'),
        max_value=Decimal('100.00'),
        decimal_places=2,
        initial=Decimal('0.00'),
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-input no-icon inv-discount-input',
            'min': '0',
            'max': '100',
            'step': '0.01',
        })
    )

    def __init__(self, *args, distributor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if distributor is not None:
            self.fields['product'].queryset = Product.objects.filter(
                distributor=distributor,
                is_active=True
            ).order_by('name')

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('DELETE'):
            return cleaned
        product = cleaned.get('product')
        quantity = cleaned.get('quantity')
        if product and quantity is not None and quantity > product.stock:
            self.add_error(
                'quantity',
                f"Only {product.stock} {product.unit} available in stock for {product.name}."
            )
        if product and cleaned.get('gst_rate') is None:
            cleaned['gst_rate'] = product.gst_rate
        if cleaned.get('discount_percent') is None:
            cleaned['discount_percent'] = Decimal('0.00')
        return cleaned


class BaseInvoiceItemFormSet(BaseFormSet):
    """Validates aggregate stock across multiple line items in the same invoice."""

    def clean(self):
        if any(self.errors):
            return
        active_rows = 0
        product_totals = {}
        product_objs = {}

        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get('DELETE'):
                continue
            product = form.cleaned_data.get('product')
            quantity = form.cleaned_data.get('quantity') or 0
            if product:
                active_rows += 1
                product_totals[product.pk] = product_totals.get(product.pk, 0) + quantity
                product_objs[product.pk] = product

        if active_rows == 0:
            raise ValidationError("Please add at least one product to the invoice.")

        for pk, total_qty in product_totals.items():
            prod = product_objs[pk]
            if total_qty > prod.stock:
                raise ValidationError(
                    f"Combined quantity ({total_qty}) for '{prod.name}' exceeds available stock ({prod.stock} {prod.unit})."
                )


InvoiceItemFormSet = formset_factory(
    InvoiceItemLineForm,
    formset=BaseInvoiceItemFormSet,
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)


class QRUploadForm(forms.Form):
    """Form for uploading a QR code image to decode invoice information."""
    qr_image = forms.FileField(
        label="Upload QR Code Image",
        error_messages={'required': "Please select a QR code image file to upload."},
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-input no-icon',
            'accept': 'image/*',
            'id': 'id_qr_image',
        })
    )


class DateRangeReportForm(forms.Form):
    """
    Form for filtering invoices by date range with validation against
    empty dates and inverted date ranges (start_date > end_date).
    """
    start_date = forms.DateField(
        label="Start Date",
        required=True,
        error_messages={
            'required': "Please select a start date.",
            'invalid': "Enter a valid start date.",
        },
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-input no-icon',
            'id': 'report_start_date',
        })
    )
    end_date = forms.DateField(
        label="End Date",
        required=True,
        error_messages={
            'required': "Please select an end date.",
            'invalid': "Enter a valid end date.",
        },
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-input no-icon',
            'id': 'report_end_date',
        })
    )
    status = forms.ChoiceField(
        label="Status",
        required=False,
        choices=[('', 'All Statuses')] + list(Invoice.Status.choices),
        widget=forms.Select(attrs={
            'class': 'form-input no-icon',
            'id': 'report_status',
        })
    )

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        if start_date and end_date and start_date > end_date:
            raise ValidationError("Invalid date range: End date must be on or after start date.")
        return cleaned


class _BaseAdminAccountForm(forms.Form):
    """Shared validation for Admin management of Distributor and Admin accounts."""
    full_name = forms.CharField(
        label="Full Name",
        max_length=150,
        error_messages={'required': "Full name is required."},
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Enter full name',
        })
    )
    email = forms.EmailField(
        label="Email Address",
        max_length=254,
        error_messages={
            'required': "Email address is required.",
            'invalid': "Enter a valid email address.",
        },
        widget=forms.EmailInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'user@example.com',
        })
    )
    phone = forms.CharField(
        label="Phone Number",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': '10-digit phone number',
        })
    )
    is_active = forms.BooleanField(
        label="Active Account",
        required=False,
        initial=True,
    )
    password = forms.CharField(
        label="Password",
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Minimum 8 characters (leave blank to keep unchanged)',
            'autocomplete': 'new-password',
        })
    )

    def __init__(self, *args, user_instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_instance = user_instance
        if user_instance is None:
            self.fields['password'].required = True
            self.fields['password'].widget.attrs['placeholder'] = 'Create password (min 8 characters)'

    def clean_full_name(self):
        name = re.sub(r'\s+', ' ', self.cleaned_data.get('full_name', '').strip())
        if not name:
            raise ValidationError("Full name is required.")
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters long.")
        if not re.fullmatch(r'[A-Za-z\s]+', name):
            raise ValidationError("Full name must contain only alphabetic characters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        qs = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email))
        if self.user_instance is not None:
            qs = qs.exclude(pk=self.user_instance.pk)
        if qs.exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            return ''
        if not re.fullmatch(r'\d{10}', phone):
            raise ValidationError("Please enter a valid 10-digit numeric phone number.")
        return phone

    def clean_password(self):
        password = self.cleaned_data.get('password') or ''
        if not password:
            if self.user_instance is None:
                raise ValidationError("Password is required when creating an account.")
            return ''
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        validate_password(password)
        return password


class AdminDistributorForm(_BaseAdminAccountForm):
    """Admin form to create or edit any Distributor user & business profile."""
    company_name = forms.CharField(
        label="Business / Company Name",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Optional business or agency name',
        })
    )
    address = forms.CharField(
        label="Business Address",
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-input form-textarea no-icon',
            'placeholder': 'Optional business address',
            'rows': 2,
        })
    )
    gst_number = forms.CharField(
        label="GST / Tax ID",
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input no-icon',
            'placeholder': 'Optional GST / Tax ID',
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = True
        self.fields['phone'].error_messages = {'required': "Phone number is required."}

    def clean_gst_number(self):
        return _validate_gst_value(self.cleaned_data.get('gst_number', ''))


class AdminUserManageForm(_BaseAdminAccountForm):
    """Admin form to create or edit Administrator accounts."""
    pass


class AdminCustomerForm(CustomerForm):
    """Admin form to create or edit any Customer across any Distributor."""
    distributor = forms.ModelChoiceField(
        label="Assigned Distributor",
        queryset=User.objects.filter(profile__role=UserProfile.Role.DISTRIBUTOR).order_by('first_name', 'username'),
        empty_label="-- Select Distributor --",
        error_messages={'required': "Please assign a distributor."},
        widget=forms.Select(attrs={'class': 'form-input no-icon', 'id': 'admin_cust_distributor'}),
    )

    class Meta(CustomerForm.Meta):
        fields = ['distributor'] + list(CustomerForm.Meta.fields) + ['is_active']

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        distributor = self.cleaned_data.get('distributor') or self.distributor
        qs = Customer.objects.filter(email__iexact=email)
        if distributor is not None:
            qs = qs.filter(distributor=distributor)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A customer with this email address already exists for this distributor.")
        return email


class AdminProductForm(ProductForm):
    """Admin form to create or edit any Product across any Distributor."""
    distributor = forms.ModelChoiceField(
        label="Owning Distributor",
        queryset=User.objects.filter(profile__role=UserProfile.Role.DISTRIBUTOR).order_by('first_name', 'username'),
        empty_label="-- Select Distributor --",
        error_messages={'required': "Please select an owning distributor."},
        widget=forms.Select(attrs={'class': 'form-input no-icon', 'id': 'admin_prod_distributor'}),
    )

    class Meta(ProductForm.Meta):
        fields = ['distributor'] + list(ProductForm.Meta.fields) + ['is_active']

    def clean_sku(self):
        sku = self.cleaned_data.get('sku', '').strip().upper()
        if sku:
            distributor = self.cleaned_data.get('distributor') or self.distributor
            qs = Product.objects.filter(sku__iexact=sku)
            if distributor is not None:
                qs = qs.filter(distributor=distributor)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError("A product with this SKU code already exists for this distributor.")
        return sku


class AdminInvoiceUpdateForm(forms.ModelForm):
    """Admin form to update invoice payment status and notes."""
    class Meta:
        model = Invoice
        fields = ['status', 'notes']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-input no-icon', 'id': 'admin_inv_status'}),
            'notes': forms.Textarea(attrs={
                'class': 'form-input form-textarea no-icon',
                'rows': 3,
                'placeholder': 'Optional administrative or payment notes',
                'id': 'admin_inv_notes',
            }),
        }
