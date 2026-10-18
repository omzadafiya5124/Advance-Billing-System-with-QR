# Generated for Advance Billing System with QR - Task 2 OTP Verification Model

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('authentication', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='OTPVerification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('identifier', models.CharField(db_index=True, help_text='Email address or username identifier requesting the OTP', max_length=255)),
                ('otp_code', models.CharField(help_text='Secure randomly generated 6-digit numeric verification code', max_length=10)),
                ('purpose', models.CharField(choices=[('PASSWORD_RESET', 'Password Reset'), ('DISTRIBUTOR_REGISTRATION', 'Distributor Registration'), ('GENERAL_VERIFICATION', 'General Verification')], default='PASSWORD_RESET', help_text='Purpose for OTP generation', max_length=50)),
                ('portal', models.CharField(choices=[('ADMIN', 'Admin Portal'), ('DISTRIBUTOR', 'Distributor Portal')], default='DISTRIBUTOR', help_text='Associated portal initiating recovery (Admin or Distributor)', max_length=20)),
                ('created_at', models.DateTimeField(auto_now_add=True, help_text='Timestamp when the OTP was generated')),
                ('expires_at', models.DateTimeField(help_text='Timestamp when the OTP expires')),
                ('is_verified', models.BooleanField(default=False, help_text='Whether this OTP has been successfully validated')),
                ('attempt_count', models.PositiveIntegerField(default=0, help_text='Number of unsuccessful verification attempts')),
                ('max_attempts', models.PositiveIntegerField(default=5, help_text='Maximum allowed attempts before code is invalidated')),
                ('used_at', models.DateTimeField(blank=True, help_text='Timestamp when OTP was consumed (e.g. password changed)', null=True)),
                ('user', models.ForeignKey(blank=True, help_text='Associated user account (if identifier matches existing account)', null=True, on_delete=django.db.models.deletion.CASCADE, related_name='otp_verifications', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'OTP Verification',
                'verbose_name_plural': 'OTP Verifications',
                'ordering': ['-created_at'],
            },
        ),
    ]
