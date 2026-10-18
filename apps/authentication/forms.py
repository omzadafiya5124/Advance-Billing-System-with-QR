"""
Authentication and Registration Forms for Advance Billing System with QR.
Includes custom clean methods and field-level validation rules.
"""

import re
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import UserProfile, OTPVerification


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
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email',
            'id': 'reg_email',
        })
    )
    phone = forms.CharField(
        label="Phone Number",
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your phone number (e.g. +91 9876543210)',
            'autocomplete': 'tel',
            'id': 'reg_phone',
        })
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Create a secure password',
            'autocomplete': 'new-password',
            'id': 'reg_password',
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
        # Email format is validated by EmailField
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise ValidationError("Phone number is required.")
        # Remove formatting characters like space, dash, parenthesis
        cleaned_digits = re.sub(r'[\s\-\(\)\+]', '', phone)
        if not cleaned_digits.isdigit() or len(cleaned_digits) < 7 or len(cleaned_digits) > 15:
            raise ValidationError("Please enter a valid phone number (7 to 15 digits).")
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
