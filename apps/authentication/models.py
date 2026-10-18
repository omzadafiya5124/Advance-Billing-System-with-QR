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
