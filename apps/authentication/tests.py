from decimal import Decimal
from django.test import TestCase, Client
from django.test import override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from django.core import mail
from apps.authentication.models import UserProfile, Customer, Product, Invoice, InvoiceItem


class AuthenticationTests(TestCase):
    """
    Comprehensive tests for Company Day 1 tasks:
    - Task 1: Django configurations & SQLite3
    - Task 2: Login UI routes & template separation
    - Task 3: Backend authentication, role separation, and logout logic
    """

    def setUp(self):
        self.client = Client()

        # Admin user
        self.admin_user = User.objects.create_user(
            username='admin_user',
            email='admin@enterprise.com',
            password='AdminPassword123!',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

        # Distributor user
        self.distributor_user = User.objects.create_user(
            username='dist_user',
            email='dist@partner.com',
            password='DistributorPassword123!',
            is_staff=False
        )
        self.distributor_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.distributor_user.profile.save()

        # Inactive user
        self.inactive_user = User.objects.create_user(
            username='inactive_dist',
            email='inactive@partner.com',
            password='Password123!',
            is_active=False
        )

    # =========================================================================
    # TASK 1 & TASK 2: ROUTE & UI SEPARATION TESTS
    # =========================================================================

    def test_admin_login_page_renders_cleanly(self):
        """Verify Admin login page opens with correct template and HTTP 200."""
        response = self.client.get(reverse('admin_login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'admin/login.html')
        self.assertContains(response, 'Admin Sign In')
        self.assertContains(response, 'Advance Billing System with QR')
        self.assertContains(response, 'username_or_email')
        self.assertContains(response, 'password')
        self.assertContains(response, 'data-toggle="password"')

    def test_distributor_login_page_renders_cleanly(self):
        """Verify Distributor login page opens with separate template and HTTP 200."""
        response = self.client.get(reverse('distributor_login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'distributor/login.html')
        self.assertContains(response, 'Distributor Sign In')
        self.assertContains(response, 'Advance Billing System with QR')
        self.assertContains(response, 'username_or_email')
        self.assertContains(response, 'password')
        self.assertContains(response, 'data-toggle="password"')

    def test_route_separation_different_urls_and_templates(self):
        """Verify Admin and Distributor URLs are strictly distinct and use non-mixed templates."""
        admin_url = reverse('admin_login')
        dist_url = reverse('distributor_login')
        self.assertNotEqual(admin_url, dist_url)
        self.assertEqual(admin_url, '/admin/login/')
        self.assertEqual(dist_url, '/distributor/login/')

    # =========================================================================
    # TASK 3: BACKEND AUTHENTICATION TESTS
    # =========================================================================

    def test_valid_admin_login_redirects_to_admin_area(self):
        """Valid admin login must redirect to /admin/ and grant access."""
        response = self.client.post(reverse('admin_login'), {
            'username_or_email': 'admin_user',
            'password': 'AdminPassword123!'
        }, follow=True)
        self.assertRedirects(response, reverse('admin_dashboard'))
        self.assertTemplateUsed(response, 'admin/dashboard.html')
        self.assertContains(response, 'Admin Dashboard')
        self.assertTrue(response.context['user'].is_authenticated)

    def test_valid_admin_login_using_email(self):
        """Admin can authenticate using email address."""
        response = self.client.post(reverse('admin_login'), {
            'username_or_email': 'admin@enterprise.com',
            'password': 'AdminPassword123!'
        }, follow=True)
        self.assertRedirects(response, reverse('admin_dashboard'))
        self.assertTrue(response.context['user'].is_authenticated)

    def test_invalid_admin_password(self):
        """Invalid admin password shows error message and does not log in."""
        response = self.client.post(reverse('admin_login'), {
            'username_or_email': 'admin_user',
            'password': 'WrongPasswordXYZ'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username/email or password.')
        # User should not be authenticated
        self.assertFalse('_auth_user_id' in self.client.session)

    def test_nonexistent_user_login(self):
        """Nonexistent username/email shows error message."""
        response = self.client.post(reverse('admin_login'), {
            'username_or_email': 'nonexistent_user',
            'password': 'AnyPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username/email or password.')

    def test_valid_distributor_login_redirects_to_distributor_area(self):
        """Valid distributor login must redirect to /distributor/ and grant access."""
        response = self.client.post(reverse('distributor_login'), {
            'username_or_email': 'dist_user',
            'password': 'DistributorPassword123!'
        }, follow=True)
        self.assertRedirects(response, reverse('distributor_dashboard'))
        self.assertTemplateUsed(response, 'distributor/dashboard.html')
        self.assertContains(response, 'Distributor Dashboard')
        self.assertTrue(response.context['user'].is_authenticated)

    def test_valid_distributor_login_using_email(self):
        """Distributor can authenticate using email address."""
        response = self.client.post(reverse('distributor_login'), {
            'username_or_email': 'dist@partner.com',
            'password': 'DistributorPassword123!'
        }, follow=True)
        self.assertRedirects(response, reverse('distributor_dashboard'))
        self.assertTrue(response.context['user'].is_authenticated)

    def test_invalid_distributor_password(self):
        """Invalid distributor password shows error message."""
        response = self.client.post(reverse('distributor_login'), {
            'username_or_email': 'dist_user',
            'password': 'WrongPassword123'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username/email or password.')
        self.assertFalse('_auth_user_id' in self.client.session)

    # =========================================================================
    # ROLE SEPARATION & UNAUTHORIZED ACCESS TESTS
    # =========================================================================

    def test_unauthorized_access_to_admin_area(self):
        """Unauthenticated user accessing /admin/ is redirected to /admin/login/."""
        response = self.client.get(reverse('admin_dashboard'), follow=True)
        self.assertRedirects(response, reverse('admin_login'))
        self.assertContains(response, 'Please log in to access the Admin area.')

    def test_unauthorized_access_to_distributor_area(self):
        """Unauthenticated user accessing /distributor/ is redirected to /distributor/login/."""
        response = self.client.get(reverse('distributor_dashboard'), follow=True)
        self.assertRedirects(response, reverse('distributor_login'))
        self.assertContains(response, 'Please log in to access the Distributor area.')

    def test_admin_cannot_login_or_access_distributor_area(self):
        """
        ROLE SEPARATION:
        Admin credentials must be rejected at Distributor login,
        and Admin cannot access the Distributor dashboard.
        """
        # Attempt to login as Admin on Distributor login page
        response = self.client.post(reverse('distributor_login'), {
            'username_or_email': 'admin_user',
            'password': 'AdminPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Access denied. This account does not possess Distributor privileges.')
        self.assertFalse('_auth_user_id' in self.client.session)

        # Login as Admin and try accessing /distributor/
        self.client.force_login(self.admin_user)
        response_dash = self.client.get(reverse('distributor_dashboard'), follow=True)
        self.assertRedirects(response_dash, reverse('distributor_login'))
        self.assertContains(response_dash, 'Access denied. You do not have distributor privileges.')

    def test_distributor_cannot_login_or_access_admin_area(self):
        """
        ROLE SEPARATION:
        Distributor credentials must be rejected at Admin login,
        and Distributor cannot access the Admin dashboard.
        """
        # Attempt to login as Distributor on Admin login page
        response = self.client.post(reverse('admin_login'), {
            'username_or_email': 'dist_user',
            'password': 'DistributorPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Access denied. This account does not possess Administrator privileges.')
        self.assertFalse('_auth_user_id' in self.client.session)

        # Login as Distributor and try accessing /admin/
        self.client.force_login(self.distributor_user)
        response_dash = self.client.get(reverse('admin_dashboard'), follow=True)
        self.assertRedirects(response_dash, reverse('admin_login'))
        self.assertContains(response_dash, 'Access denied. You do not have administrator privileges.')

    def test_inactive_user_cannot_login(self):
        """Inactive user account cannot authenticate."""
        response = self.client.post(reverse('distributor_login'), {
            'username_or_email': 'inactive_dist',
            'password': 'Password123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This account is inactive.')

    # =========================================================================
    # LOGOUT & CACHE PREVENTION TESTS
    # =========================================================================

    def test_admin_logout_clears_session_and_redirects(self):
        """Admin logout clears session and redirects to /admin/login/."""
        self.client.force_login(self.admin_user)
        self.assertTrue('_auth_user_id' in self.client.session)

        response = self.client.get(reverse('admin_logout'), follow=True)
        self.assertRedirects(response, reverse('admin_login'))
        self.assertFalse('_auth_user_id' in self.client.session)
        self.assertContains(response, 'You have been logged out from the Admin portal.')

    def test_distributor_logout_clears_session_and_redirects(self):
        """Distributor logout clears session and redirects to /distributor/login/."""
        self.client.force_login(self.distributor_user)
        self.assertTrue('_auth_user_id' in self.client.session)

        response = self.client.get(reverse('distributor_logout'), follow=True)
        self.assertRedirects(response, reverse('distributor_login'))
        self.assertFalse('_auth_user_id' in self.client.session)
        self.assertContains(response, 'You have been logged out from the Distributor portal.')

    def test_protected_page_cannot_be_accessed_after_logout(self):
        """
        After logout, protected area rejects subsequent requests and
        delivers no-cache headers.
        """
        # 1. Login
        self.client.force_login(self.admin_user)
        dash_response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(dash_response.status_code, 200)
        # Verify no-cache header
        self.assertIn('no-cache', dash_response.headers.get('Cache-Control', ''))

        # 2. Logout
        self.client.get(reverse('admin_logout'))

        # 3. Access protected dashboard again
        after_logout_response = self.client.get(reverse('admin_dashboard'), follow=True)
        self.assertRedirects(after_logout_response, reverse('admin_login'))
        self.assertContains(after_logout_response, 'Please log in to access the Admin area.')


class Day2Task1ForgotPasswordTests(TestCase):
    """
    Task 1 Tests:
    - Forgot Password UI rendering
    - Account identifier input
    - OTP verification UI state
    - Reset password UI state
    - Validation message areas
    - Back to Login links
    """

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='dist_partner',
            email='dist@partner.com',
            password='InitialPassword123!'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.admin_user = User.objects.create_user(
            username='admin_boss',
            email='admin@enterprise.com',
            password='AdminPassword123!',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

    def test_forgot_password_page_renders(self):
        """Forgot Password page renders successfully with identifier input and back link."""
        response = self.client.get(reverse('forgot_password'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'authentication/forgot_password.html')
        self.assertContains(response, 'Forgot Password')
        self.assertContains(response, 'Send Verification OTP')
        self.assertContains(response, 'Back to Login')

    def test_admin_and_distributor_forgot_password_routes(self):
        """Admin and Distributor forgot password routes render with distinct portal context."""
        admin_res = self.client.get(reverse('admin_forgot_password'))
        self.assertEqual(admin_res.status_code, 200)
        self.assertContains(admin_res, 'Admin Portal')

        dist_res = self.client.get(reverse('distributor_forgot_password'))
        self.assertEqual(dist_res.status_code, 200)
        self.assertContains(dist_res, 'Distributor Portal')

    def test_forgot_password_fails_for_unknown_user(self):
        """Submitting non-existent identifier returns user-friendly error message."""
        response = self.client.post(reverse('forgot_password'), {
            'identifier': 'unknown@nowhere.com'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No account found matching this email or username.')

    def test_forgot_password_enforces_role_portal_separation(self):
        """Distributor cannot reset via Admin recovery, Admin cannot reset via Distributor recovery."""
        # Attempt to reset distributor account on admin recovery route
        res1 = self.client.post(reverse('admin_forgot_password'), {
            'identifier': 'dist@partner.com'
        })
        self.assertContains(res1, 'This account does not have Admin privileges.')

        # Attempt to reset admin account on distributor recovery route
        res2 = self.client.post(reverse('distributor_forgot_password'), {
            'identifier': 'admin@enterprise.com'
        })
        self.assertContains(res2, 'This account possesses Admin privileges.')

    def test_forgot_password_initiates_otp_and_redirects_to_verify_otp(self):
        """Valid identifier generates OTP and redirects to the OTP verification page."""
        response = self.client.post(reverse('distributor_forgot_password'), {
            'identifier': 'dist@partner.com'
        }, follow=True)
        self.assertRedirects(response, reverse('verify_otp'))
        self.assertTemplateUsed(response, 'authentication/verify_otp.html')
        self.assertContains(response, 'Enter Verification Code')
        self.assertContains(response, 'dist@partner.com')
        self.assertContains(response, 'Resend OTP')

    def test_verify_otp_page_requires_prior_session(self):
        """Direct access to verify-otp without email in session redirects back to forgot-password."""
        response = self.client.get(reverse('verify_otp'), follow=True)
        self.assertRedirects(response, reverse('forgot_password'))
        self.assertContains(response, 'Please enter your email or username to request a verification OTP first.')

    def test_reset_password_page_requires_verified_otp(self):
        """Direct access to reset-password without verified OTP redirects back."""
        response = self.client.get(reverse('reset_password'), follow=True)
        self.assertRedirects(response, reverse('forgot_password'))


class Day2Task2OTPMechanismTests(TestCase):
    """
    Task 2 Tests:
    - Random 6-digit OTP generation (not hardcoded, not predictable)
    - Temporary DB storage
    - Expiration mechanism
    - Validation mechanism (matching code, attempt counting, invalidation)
    - Resend cooldown enforcement
    - Secure password update via verified OTP
    """

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='otp_test_user',
            email='otp_test@company.com',
            password='OldSecurePassword123!'
        )
        self.user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.user.profile.save()

    def test_otp_code_is_random_numeric_6_digits(self):
        """OTP generation produces 6 numeric digits and changes across calls (never hardcoded)."""
        from apps.authentication.services import OTPService
        code1 = OTPService.generate_numeric_otp(6)
        code2 = OTPService.generate_numeric_otp(6)

        self.assertEqual(len(code1), 6)
        self.assertTrue(code1.isdigit())
        self.assertEqual(len(code2), 6)
        self.assertTrue(code2.isdigit())
        # Not a predictable constant
        self.assertNotIn(code1, ['123456', '111111', '000000'])

    def test_otp_temporary_db_storage(self):
        """OTP generation creates a temporary OTPVerification DB record with expiration."""
        from apps.authentication.services import OTPService
        from apps.authentication.models import OTPVerification

        success, msg, otp_rec = OTPService.create_and_send_otp(
            identifier='otp_test@company.com',
            portal=OTPVerification.Portal.DISTRIBUTOR
        )
        self.assertTrue(success)
        self.assertIsNotNone(otp_rec)
        self.assertEqual(otp_rec.identifier, 'otp_test@company.com')
        self.assertFalse(otp_rec.is_verified)
        self.assertIsNone(otp_rec.used_at)
        self.assertEqual(otp_rec.attempt_count, 0)
        self.assertFalse(otp_rec.is_expired())

    def test_otp_validation_successful(self):
        """Correct OTP validation marks the record as verified."""
        from apps.authentication.services import OTPService

        success, msg, otp_rec = OTPService.create_and_send_otp(
            identifier='otp_test@company.com',
            portal='DISTRIBUTOR'
        )
        stored_code = otp_rec.otp_code

        val_success, val_msg, verified_rec = OTPService.verify_otp(
            identifier='otp_test@company.com',
            submitted_otp=stored_code
        )
        self.assertTrue(val_success)
        self.assertTrue(verified_rec.is_verified)

    def test_otp_validation_fails_with_invalid_code(self):
        """Incorrect OTP returns error and increments attempt count."""
        from apps.authentication.services import OTPService
        from apps.authentication.models import OTPVerification

        OTPService.create_and_send_otp(identifier='otp_test@company.com')
        val_success, val_msg, verified_rec = OTPService.verify_otp(
            identifier='otp_test@company.com',
            submitted_otp='999999'
        )
        self.assertFalse(val_success)
        self.assertIn('Invalid verification code', val_msg)

        otp_rec = OTPVerification.objects.filter(identifier='otp_test@company.com').first()
        self.assertEqual(otp_rec.attempt_count, 1)

    def test_otp_validation_fails_when_expired(self):
        """Expired OTP is rejected with the required expiration message."""
        from apps.authentication.services import OTPService
        from apps.authentication.models import OTPVerification
        from django.utils import timezone
        from datetime import timedelta

        success, msg, otp_rec = OTPService.create_and_send_otp(identifier='otp_test@company.com')
        # Manually expire the record
        otp_rec.expires_at = timezone.now() - timedelta(minutes=1)
        otp_rec.save()

        val_success, val_msg, _ = OTPService.verify_otp(
            identifier='otp_test@company.com',
            submitted_otp=otp_rec.otp_code
        )
        self.assertFalse(val_success)
        self.assertEqual(val_msg, "OTP has expired. Please request a new OTP.")

    def test_resend_cooldown_enforcement(self):
        """Resend OTP within cooldown window is rejected with seconds remaining message."""
        from apps.authentication.services import OTPService

        # First request succeeds
        s1, m1, _ = OTPService.create_and_send_otp(identifier='otp_test@company.com')
        self.assertTrue(s1)

        # Immediate second request must trigger cooldown
        s2, m2, _ = OTPService.create_and_send_otp(identifier='otp_test@company.com')
        self.assertFalse(s2)
        self.assertIn('Please wait', m2)
        self.assertIn('seconds before requesting a new OTP', m2)

    def test_password_reset_with_verified_otp(self):
        """Password is successfully updated and OTP is marked consumed."""
        from apps.authentication.services import OTPService
        from apps.authentication.models import OTPVerification

        OTPService.create_and_send_otp(identifier='otp_test@company.com')
        rec = OTPVerification.objects.filter(identifier='otp_test@company.com').first()
        OTPService.verify_otp('otp_test@company.com', rec.otp_code)

        reset_success, reset_msg = OTPService.consume_verified_otp_for_password_reset(
            identifier='otp_test@company.com',
            new_password='BrandNewSecurePassword456!'
        )
        self.assertTrue(reset_success)

        # Confirm user can now authenticate with new password
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('BrandNewSecurePassword456!'))

    def test_all_otps_sent_by_email(self):
        """Verify that every OTP generated in the system is dispatched via email with HTML and text templates."""
        from django.core import mail
        from apps.authentication.services import OTPService
        from apps.authentication.models import OTPVerification

        mail.outbox.clear()

        # 1. Password reset OTP
        success, msg, rec = OTPService.create_and_send_otp(
            identifier='otp_test@company.com',
            portal=OTPVerification.Portal.DISTRIBUTOR,
            purpose=OTPVerification.Purpose.PASSWORD_RESET
        )
        self.assertTrue(success)
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertIn('otp_test@company.com', sent_email.to)
        self.assertIn(rec.otp_code, sent_email.body)
        self.assertTrue(any(alt[1] == 'text/html' for alt in sent_email.alternatives))

        # 2. Identifier by username still dispatches to user's registered email
        mail.outbox.clear()
        admin_boss = User.objects.create_user(username='admin_boss_2', email='boss2@enterprise.com', password='Pass123!')
        success2, msg2, rec2 = OTPService.create_and_send_otp(
            identifier='admin_boss_2',
            portal=OTPVerification.Portal.ADMIN,
            purpose=OTPVerification.Purpose.PASSWORD_RESET,
            user=admin_boss
        )
        self.assertTrue(success2)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('boss2@enterprise.com', mail.outbox[0].to)
        self.assertIn(rec2.otp_code, mail.outbox[0].body)


class Day2Task3DistributorRegistrationTests(TestCase):
    """
    Task 3 Tests:
    - Distributor Registration Frontend Form rendering
    - Field validations (Full Name, Email, Phone, Password)
    - Visibility toggle elements
    - Link to Distributor Login
    """

    def setUp(self):
        self.client = Client()

    def test_distributor_registration_page_renders_cleanly(self):
        """Distributor registration page loads with HTTP 200, required fields, and branding."""
        response = self.client.get(reverse('distributor_register'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'authentication/distributor_register.html')
        self.assertContains(response, 'Distributor Registration')
        self.assertContains(response, 'Full Name')
        self.assertContains(response, 'Email Address')
        self.assertContains(response, 'Phone Number')
        self.assertContains(response, 'Password')
        self.assertContains(response, 'Create Distributor Account')
        self.assertContains(response, 'Login')

    def test_registration_validation_empty_name(self):
        """Submitting empty full name shows validation error."""
        response = self.client.post(reverse('distributor_register'), {
            'full_name': '',
            'email': 'new@distributor.com',
            'phone': '9876543210',
            'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Full name is required.')

    def test_registration_validation_invalid_email(self):
        """Submitting invalid email shows email format validation error."""
        response = self.client.post(reverse('distributor_register'), {
            'full_name': 'Valid Name',
            'email': 'not-an-email',
            'phone': '9876543210',
            'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid email address.')

    def test_registration_validation_numeric_or_symbol_in_name(self):
        """Full name containing numbers or special characters must be rejected."""
        for bad_name in ('John123', '123456', 'John@Doe'):
            response = self.client.post(reverse('distributor_register'), {
                'full_name': bad_name,
                'email': 'new@distributor.com',
                'phone': '9876543210',
                'password': 'StrongPassword123!'
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'Full name must contain only alphabetic characters')

    def test_registration_validation_invalid_phone(self):
        """Submitting non-numeric, formatted, or non-10-digit phone number shows error."""
        for bad_phone in ('123', '123456789', '12345678901', '98765abc10', '+91 9876543210', '98765-43210'):
            response = self.client.post(reverse('distributor_register'), {
                'full_name': 'Valid Name',
                'email': 'new@distributor.com',
                'phone': bad_phone,
                'password': 'StrongPassword123!'
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'Please enter a valid phone number')

    def test_registration_validation_short_password(self):
        """Submitting short password (< 8 chars) shows length validation error."""
        response = self.client.post(reverse('distributor_register'), {
            'full_name': 'Valid Name',
            'email': 'new@distributor.com',
            'phone': '9876543210',
            'password': 'short'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Password must be at least 8 characters long.')

    def test_valid_registration_creates_account_and_redirects_to_login(self):
        """Valid registration creates a distributor account and redirects to login."""
        response = self.client.post(reverse('distributor_register'), {
            'full_name': 'Enterprise Partner Inc',
            'email': 'partner@enterprise-dist.com',
            'phone': '9876543210',
            'password': 'ComplexPassword2026!'
        }, follow=True)

        self.assertRedirects(response, reverse('distributor_login'))
        self.assertContains(response, 'created successfully')

        # Confirm user was created with DISTRIBUTOR role
        user = User.objects.filter(email='partner@enterprise-dist.com').first()
        self.assertIsNotNone(user)
        self.assertEqual(user.profile.role, UserProfile.Role.DISTRIBUTOR)

        # Confirm registration verification OTP was dispatched to email
        from django.core import mail
        self.assertTrue(len(mail.outbox) >= 1)
        self.assertIn('partner@enterprise-dist.com', mail.outbox[-1].to)


class Day2EnvironmentConfigurationTests(TestCase):
    """
    Tests ensuring all sensitive data and server configurations are loaded
    via environment variables and .env file.
    """

    def test_settings_loaded_from_environment(self):
        """Verify sensitive settings are retrieved from environment / .env."""
        from django.conf import settings
        self.assertTrue(bool(settings.SECRET_KEY))
        self.assertIsNotNone(settings.DEBUG)
        self.assertTrue(isinstance(settings.ALLOWED_HOSTS, list))
        self.assertTrue(len(settings.ALLOWED_HOSTS) > 0)
        self.assertEqual(settings.OTP_EXPIRY_MINUTES, 5)
        self.assertEqual(settings.OTP_RESEND_COOLDOWN_SECONDS, 45)
        self.assertEqual(settings.OTP_MAX_ATTEMPTS, 5)
        self.assertTrue(bool(settings.EMAIL_BACKEND))
        self.assertTrue(bool(settings.DEFAULT_FROM_EMAIL))


class DistributorProfileTests(TestCase):
    """
    Tests for the Distributor Profile page showing name, email, phone, role, etc.
    """

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='profile_dist@partner.com',
            email='profile_dist@partner.com',
            password='DistributorPassword123!',
            first_name='Aarav Traders'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.phone = '+91 9876543210'
        self.dist_user.profile.save()

        self.admin_user = User.objects.create_user(
            username='admin_profile_test',
            email='admin_profile@enterprise.com',
            password='AdminPassword123!',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

    def test_profile_requires_login(self):
        """Unauthenticated access to distributor profile redirects to distributor login."""
        response = self.client.get(reverse('distributor_profile'), follow=True)
        self.assertRedirects(response, reverse('distributor_login'))

    def test_admin_cannot_access_distributor_profile(self):
        """Admin user is blocked from accessing the distributor profile page."""
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('distributor_profile'), follow=True)
        self.assertRedirects(response, reverse('distributor_login'))
        self.assertContains(response, 'Access denied. You do not have distributor privileges.')

    def test_distributor_profile_displays_user_details(self):
        """Distributor profile renders name, email, phone, role, and account details."""
        self.client.force_login(self.dist_user)
        response = self.client.get(reverse('distributor_profile'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'distributor/profile.html')
        self.assertContains(response, 'Distributor Profile')
        self.assertContains(response, 'Aarav Traders')
        self.assertContains(response, 'profile_dist@partner.com')
        self.assertContains(response, '+91 9876543210')
        self.assertContains(response, 'Distributor')


class CustomerModuleTests(TestCase):
    """
    Tests for Customer model, Add Customer form validations, success alert, and directory listing.
    """

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='dist_cust@partner.com',
            email='dist_cust@partner.com',
            password='DistributorPassword123!',
            first_name='Partner One'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.other_dist = User.objects.create_user(
            username='dist_other@partner.com',
            email='dist_other@partner.com',
            password='DistributorPassword123!',
            first_name='Partner Two'
        )
        self.other_dist.profile.role = UserProfile.Role.DISTRIBUTOR
        self.other_dist.profile.save()

        self.admin_user = User.objects.create_user(
            username='admin_cust',
            email='admin_cust@enterprise.com',
            password='AdminPassword123!',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

    def test_customer_model_creation_and_full_address(self):
        """Customer model stores name, email, phone, address, and optional billing fields."""
        customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Rohan Mehta',
            email='rohan@example.com',
            phone='9876543210',
            company_name='Mehta Mart',
            address='12 MG Road',
            city='Ahmedabad',
            state='Gujarat',
            postal_code='380001',
            gst_number='24ABCDE1234F1Z5'
        )
        self.assertEqual(str(customer), 'Rohan Mehta (rohan@example.com)')
        self.assertEqual(customer.full_address(), '12 MG Road, Ahmedabad, Gujarat, 380001')

    def test_add_customer_requires_distributor_login(self):
        """Anonymous and Admin users cannot access add customer page."""
        anon_res = self.client.get(reverse('customer_add'), follow=True)
        self.assertRedirects(anon_res, reverse('distributor_login'))

        self.client.force_login(self.admin_user)
        admin_res = self.client.get(reverse('customer_add'), follow=True)
        self.assertRedirects(admin_res, reverse('distributor_login'))

    def test_add_customer_page_renders(self):
        """Authenticated distributor can view Add New Customer form."""
        self.client.force_login(self.dist_user)
        response = self.client.get(reverse('customer_add'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'distributor/customer_list.html')
        self.assertContains(response, 'Add New Customer')
        self.assertContains(response, 'Customer Name')
        self.assertContains(response, 'Email Address')
        self.assertContains(response, 'Phone Number')
        self.assertContains(response, 'Street / Billing Address')

    def test_add_customer_validation_errors(self):
        """Invalid inputs trigger clear field validation errors."""
        self.client.force_login(self.dist_user)

        res_name = self.client.post(reverse('customer_add'), {
            'name': '',
            'email': 'valid@customer.com',
            'phone': '9876543210',
            'address': '123 Main Street',
        })
        self.assertEqual(res_name.status_code, 200)
        self.assertContains(res_name, 'Customer name is required.')

        res_email = self.client.post(reverse('customer_add'), {
            'name': 'Valid Customer',
            'email': 'bad-email',
            'phone': '9876543210',
            'address': '123 Main Street',
        })
        self.assertContains(res_email, 'Enter a valid email address.')

        res_phone = self.client.post(reverse('customer_add'), {
            'name': 'Valid Customer',
            'email': 'valid@customer.com',
            'phone': '123',
            'address': '123 Main Street',
        })
        self.assertContains(res_phone, 'Please enter a valid phone number')

        res_addr = self.client.post(reverse('customer_add'), {
            'name': 'Valid Customer',
            'email': 'valid@customer.com',
            'phone': '9876543210',
            'address': '12',
        })
        self.assertContains(res_addr, 'Please enter a complete address')

    def test_add_customer_success_creates_record_and_shows_alert(self):
        """Valid submission stores Customer in DB and displays success alert."""
        self.client.force_login(self.dist_user)
        response = self.client.post(reverse('customer_add'), {
            'name': 'Kiran Patel',
            'email': 'Kiran.Patel@Shop.com',
            'phone': '+91 9876543210',
            'company_name': 'Patel Electronics',
            'address': '45 Ring Road, Navrangpura',
            'city': 'Ahmedabad',
            'state': 'Gujarat',
            'postal_code': '380009',
            'gst_number': '24abcde1234f1z5',
            'notes': 'Preferred morning delivery'
        }, follow=True)

        self.assertRedirects(response, reverse('customer_add'))
        self.assertContains(response, "Customer &#x27;Kiran Patel&#x27; has been added successfully!")

        customer = Customer.objects.filter(distributor=self.dist_user, email='kiran.patel@shop.com').first()
        self.assertIsNotNone(customer)
        self.assertEqual(customer.name, 'Kiran Patel')
        self.assertEqual(customer.gst_number, '24ABCDE1234F1Z5')

    def test_duplicate_customer_email_rejected_for_same_distributor(self):
        """Duplicate email for same distributor is rejected while another distributor can reuse it."""
        Customer.objects.create(
            distributor=self.dist_user,
            name='Existing Customer',
            email='dup@customer.com',
            phone='9876543210',
            address='101 Market Yard'
        )
        self.client.force_login(self.dist_user)
        res_dup = self.client.post(reverse('customer_add'), {
            'name': 'Another Name',
            'email': 'dup@customer.com',
            'phone': '9123456789',
            'address': '202 Station Road'
        })
        self.assertEqual(res_dup.status_code, 200)
        self.assertContains(res_dup, 'A customer with this email address already exists.')

        self.client.force_login(self.other_dist)
        res_other = self.client.post(reverse('customer_add'), {
            'name': 'Other Dist Customer',
            'email': 'dup@customer.com',
            'phone': '9123456789',
            'address': '202 Station Road'
        }, follow=True)
        self.assertRedirects(res_other, reverse('customer_add'))
        self.assertEqual(Customer.objects.filter(email='dup@customer.com').count(), 2)

    def test_customer_list_scoped_and_searchable(self):
        """Customer list only shows logged-in distributor's customers and supports search."""
        Customer.objects.create(
            distributor=self.dist_user,
            name='Alpha Traders',
            email='alpha@traders.com',
            phone='9998887776',
            address='10 Trade Center',
            city='Surat'
        )
        Customer.objects.create(
            distributor=self.other_dist,
            name='Hidden Customer',
            email='hidden@other.com',
            phone='8887776665',
            address='99 Secret Lane'
        )

        self.client.force_login(self.dist_user)
        res = self.client.get(reverse('customer_list'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'distributor/customer_list.html')
        self.assertContains(res, 'Alpha Traders')
        self.assertNotContains(res, 'Hidden Customer')

        res_search = self.client.get(reverse('customer_list'), {'q': 'Surat'})
        self.assertContains(res_search, 'Alpha Traders')


class DistributorProfileUpdateTests(TestCase):
    """Tests for updating distributor profile fields with validation and DB persistence."""

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='edit_prof@partner.com',
            email='edit_prof@partner.com',
            password='DistributorPassword123!',
            first_name='Initial Partner'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.phone = '9876543210'
        self.dist_user.profile.save()

        self.other_user = User.objects.create_user(
            username='taken@partner.com',
            email='taken@partner.com',
            password='DistributorPassword123!',
            first_name='Taken User'
        )

    def test_profile_edit_page_renders_prefilled(self):
        self.client.force_login(self.dist_user)
        res = self.client.get(reverse('distributor_profile_edit'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'distributor/profile.html')
        self.assertContains(res, 'Initial Partner')
        self.assertContains(res, 'edit_prof@partner.com')

    def test_profile_edit_validation_and_save(self):
        self.client.force_login(self.dist_user)

        # Duplicate email rejected
        res_dup = self.client.post(reverse('distributor_profile_edit'), {
            'full_name': 'Updated Partner',
            'email': 'taken@partner.com',
            'phone': '9123456789',
        })
        self.assertEqual(res_dup.status_code, 200)
        self.assertContains(res_dup, 'Another account is already using this email address.')

        # Valid update persists to DB
        res_ok = self.client.post(reverse('distributor_profile_edit'), {
            'full_name': 'Updated Partner',
            'email': 'updated_prof@partner.com',
            'phone': '+91 9123456789',
            'company_name': 'Partner Logistics',
            'address': '101 Commercial Hub',
            'gst_number': '24abcde1234f1z5',
        }, follow=True)
        self.assertRedirects(res_ok, reverse('distributor_profile'))
        self.assertContains(res_ok, 'Your distributor profile has been updated successfully!')

        self.dist_user.refresh_from_db()
        self.dist_user.profile.refresh_from_db()
        self.assertEqual(self.dist_user.first_name, 'Updated Partner')
        self.assertEqual(self.dist_user.email, 'updated_prof@partner.com')
        self.assertEqual(self.dist_user.profile.phone, '+91 9123456789')
        self.assertEqual(self.dist_user.profile.company_name, 'Partner Logistics')
        self.assertEqual(self.dist_user.profile.gst_number, '24ABCDE1234F1Z5')


class CustomerEditAndDeleteTests(TestCase):
    """Tests for updating and deleting customers with ownership checks and modal deletion."""

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='cust_crud@partner.com',
            email='cust_crud@partner.com',
            password='DistributorPassword123!'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.other_dist = User.objects.create_user(
            username='cust_other@partner.com',
            email='cust_other@partner.com',
            password='DistributorPassword123!'
        )
        self.other_dist.profile.role = UserProfile.Role.DISTRIBUTOR
        self.other_dist.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Original Client',
            email='client@shop.com',
            phone='9876543210',
            address='12 Market Street',
            city='Rajkot'
        )

    def test_customer_edit_prefilled_and_updates_db(self):
        self.client.force_login(self.dist_user)
        res_get = self.client.get(reverse('customer_edit', args=[self.customer.id]))
        self.assertEqual(res_get.status_code, 200)
        self.assertTemplateUsed(res_get, 'distributor/customer_list.html')
        self.assertContains(res_get, 'Original Client')

        res_post = self.client.post(reverse('customer_edit', args=[self.customer.id]), {
            'name': 'Updated Client',
            'email': 'client@shop.com',
            'phone': '9988776655',
            'address': '88 Station Road',
            'city': 'Vadodara',
        }, follow=True)
        self.assertRedirects(res_post, reverse('customer_list'))
        self.assertContains(res_post, 'has been updated successfully!')

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.name, 'Updated Client')
        self.assertEqual(self.customer.city, 'Vadodara')

    def test_other_distributor_cannot_edit_or_delete_customer(self):
        self.client.force_login(self.other_dist)
        res_edit = self.client.get(reverse('customer_edit', args=[self.customer.id]))
        self.assertEqual(res_edit.status_code, 404)

        res_del = self.client.post(reverse('customer_delete', args=[self.customer.id]))
        self.assertEqual(res_del.status_code, 404)
        self.assertTrue(Customer.objects.filter(pk=self.customer.id).exists())

    def test_customer_delete_removes_record_and_shows_message(self):
        self.client.force_login(self.dist_user)
        res = self.client.post(reverse('customer_delete', args=[self.customer.id]), follow=True)
        self.assertRedirects(res, reverse('customer_list'))
        self.assertContains(res, 'has been deleted successfully.')
        self.assertFalse(Customer.objects.filter(pk=self.customer.id).exists())


class ProductAndInvoiceTests(TestCase):
    """Tests for Product CRUD, search, pagination, validations, and Invoice/InvoiceItem FKs."""

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='prod_dist@partner.com',
            email='prod_dist@partner.com',
            password='DistributorPassword123!'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Billing Buyer',
            email='buyer@store.com',
            phone='9876543210',
            address='55 Central Plaza'
        )

    def test_add_product_validations(self):
        self.client.force_login(self.dist_user)
        res_page = self.client.get(reverse('product_add'))
        self.assertEqual(res_page.status_code, 200)
        self.assertTemplateUsed(res_page, 'distributor/product_list.html')

        # Price <= 0 rejected
        res_price = self.client.post(reverse('product_add'), {
            'name': 'LED Bulb',
            'category': 'Electronics',
            'price': '0',
            'stock': '10',
            'gst_rate': '18',
        })
        self.assertContains(res_price, 'Price must be greater than 0.')

        # Negative stock rejected
        res_stock = self.client.post(reverse('product_add'), {
            'name': 'LED Bulb',
            'category': 'Electronics',
            'price': '120',
            'stock': '-5',
            'gst_rate': '18',
        })
        self.assertContains(res_stock, 'Stock cannot be negative.')

        # Valid product creation
        res_ok = self.client.post(reverse('product_add'), {
            'name': 'LED Bulb 9W',
            'category': 'Electronics',
            'sku': 'led-09',
            'price': '100.00',
            'stock': '25',
            'gst_rate': '18.00',
            'unit': 'pcs',
        }, follow=True)
        self.assertRedirects(res_ok, reverse('product_add'))
        self.assertContains(res_ok, 'has been added successfully!')

        product = Product.objects.get(distributor=self.dist_user, sku='LED-09')
        self.assertEqual(product.price_with_gst(), Decimal('118.00'))

    def test_product_list_search_and_pagination(self):
        for i in range(1, 12):
            Product.objects.create(
                distributor=self.dist_user,
                name=f'Item {i:02d}',
                category='Electronics' if i % 2 == 0 else 'Hardware',
                price=Decimal('50.00') + i,
                stock=10 + i,
                gst_rate=Decimal('18.00'),
            )

        self.client.force_login(self.dist_user)
        res_p1 = self.client.get(reverse('product_list'))
        self.assertEqual(res_p1.status_code, 200)
        self.assertTemplateUsed(res_p1, 'distributor/product_list.html')
        self.assertEqual(len(res_p1.context['products']), 8)
        self.assertTrue(res_p1.context['page_obj'].has_next())

        res_p2 = self.client.get(reverse('product_list'), {'page': 2})
        self.assertEqual(len(res_p2.context['products']), 3)

        res_search = self.client.get(reverse('product_list'), {'q': 'Item 05'})
        self.assertContains(res_search, 'Item 05')
        self.assertNotContains(res_search, 'Item 01')

    def test_product_edit_and_delete(self):
        product = Product.objects.create(
            distributor=self.dist_user,
            name='Thermal Paper Roll',
            category='Supplies',
            price=Decimal('40.00'),
            stock=50,
            gst_rate=Decimal('12.00'),
        )
        self.client.force_login(self.dist_user)

        res_get = self.client.get(reverse('product_edit', args=[product.id]))
        self.assertEqual(res_get.status_code, 200)
        self.assertTemplateUsed(res_get, 'distributor/product_list.html')
        self.assertContains(res_get, 'Thermal Paper Roll')

        res_post = self.client.post(reverse('product_edit', args=[product.id]), {
            'name': 'Thermal Paper Roll 80mm',
            'category': 'Supplies',
            'price': '45.00',
            'stock': '60',
            'gst_rate': '12.00',
            'unit': 'roll',
        }, follow=True)
        self.assertRedirects(res_post, reverse('product_list'))
        self.assertContains(res_post, 'has been updated successfully!')

        product.refresh_from_db()
        self.assertEqual(product.name, 'Thermal Paper Roll 80mm')
        self.assertEqual(product.stock, 60)

        res_del = self.client.post(reverse('product_delete', args=[product.id]), follow=True)
        self.assertRedirects(res_del, reverse('product_list'))
        self.assertContains(res_del, 'has been deleted successfully.')
        self.assertFalse(Product.objects.filter(pk=product.id).exists())

    def test_invoice_and_invoice_item_relations_and_totals(self):
        """Invoice and InvoiceItem link Customer and Product via FKs and compute totals accurately."""
        product = Product.objects.create(
            distributor=self.dist_user,
            name='QR Scanner',
            category='Hardware',
            price=Decimal('1000.00'),
            stock=10,
            gst_rate=Decimal('18.00'),
        )
        invoice = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-2026-0001',
        )
        item = InvoiceItem.objects.create(
            invoice=invoice,
            product=product,
            quantity=2,
        )
        invoice.recalculate_totals()

        self.assertEqual(item.product_name, 'QR Scanner')
        self.assertEqual(item.gst_amount, Decimal('360.00'))
        self.assertEqual(item.line_total, Decimal('2360.00'))
        self.assertEqual(invoice.subtotal, Decimal('2000.00'))
        self.assertEqual(invoice.total_gst, Decimal('360.00'))
        self.assertEqual(invoice.grand_total, Decimal('2360.00'))
        self.assertEqual(invoice.customer, self.customer)
        self.assertIn(item, product.invoice_items.all())

        # ProtectedError prevents deleting referenced customer/product via views
        self.client.force_login(self.dist_user)
        res_del_prod = self.client.post(reverse('product_delete', args=[product.id]), follow=True)
        self.assertContains(res_del_prod, 'linked to existing invoices')
        self.assertTrue(Product.objects.filter(pk=product.id).exists())

        res_del_cust = self.client.post(reverse('customer_delete', args=[self.customer.id]), follow=True)
        self.assertContains(res_del_cust, 'invoices are linked to this customer')
        self.assertTrue(Customer.objects.filter(pk=self.customer.id).exists())

    def test_distributor_dashboard_renders_rich_overview(self):
        """Distributor dashboard displays sidebar nav, product overview, stock status, recent customers, and invoices."""
        p_in = Product.objects.create(
            distributor=self.dist_user,
            name='Thermal Printer',
            category='Hardware',
            price=Decimal('2500.00'),
            stock=15,
            gst_rate=Decimal('18.00'),
        )
        Product.objects.create(
            distributor=self.dist_user,
            name='Barcode Label',
            category='Supplies',
            price=Decimal('150.00'),
            stock=3,
            gst_rate=Decimal('12.00'),
        )
        inv = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-DASH-01',
        )
        InvoiceItem.objects.create(invoice=inv, product=p_in, quantity=1)
        inv.recalculate_totals()

        self.client.force_login(self.dist_user)
        res = self.client.get(reverse('distributor_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'distributor/dashboard.html')
        self.assertTemplateUsed(res, 'distributor/base.html')
        self.assertContains(res, 'Product Catalog Overview')
        self.assertContains(res, 'Catalog &amp; Customer Status')
        self.assertContains(res, 'Recent Customers')
        self.assertContains(res, 'Thermal Printer')
        self.assertContains(res, 'Billing Buyer')
        self.assertContains(res, 'INV-DASH-01')
        self.assertContains(res, '7-Day Billing &amp; Collection Trend')
        self.assertContains(res, 'Recent Activity &amp; Alerts')
        self.assertContains(res, 'Stock Alert: Barcode Label')
        self.assertContains(res, 'Sales Revenue by Product Category')
        self.assertContains(res, 'pie-donut-svg')
        self.assertEqual(res.context['pie_total_sales'], Decimal('2950.00'))
        self.assertEqual(len(res.context['category_pie_slices']), 1)
        self.assertEqual(res.context['category_pie_slices'][0]['label'], 'Hardware')
        self.assertNotContains(res, 'Quick Actions')

        # Cancelled invoice in another category must be excluded from the pie chart
        p_sup = Product.objects.get(name='Barcode Label')
        inv_canc = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-DASH-CANC',
            status=Invoice.Status.CANCELLED,
        )
        InvoiceItem.objects.create(invoice=inv_canc, product=p_sup, quantity=2)
        inv_canc.recalculate_totals()
        res_after = self.client.get(reverse('distributor_dashboard'))
        self.assertEqual(res_after.context['pie_total_sales'], Decimal('2950.00'))
        self.assertEqual(len(res_after.context['category_pie_slices']), 1)


class AdminRegistrationTests(TestCase):
    """Tests for front-end Admin registration form, validation, and DB creation."""

    def setUp(self):
        self.client = Client()

    def test_admin_register_page_renders(self):
        res = self.client.get(reverse('admin_register'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'admin/register.html')
        self.assertContains(res, 'Admin Registration')
        self.assertContains(res, 'Create Admin Account')

    def test_admin_register_validation_and_creation(self):
        # Mismatched passwords rejected
        res_bad = self.client.post(reverse('admin_register'), {
            'full_name': 'Super Admin',
            'email': 'newadmin@enterprise.com',
            'phone': '9876543210',
            'password': 'AdminPassword123!',
            'confirm_password': 'DifferentPassword123!',
        })
        self.assertEqual(res_bad.status_code, 200)
        self.assertContains(res_bad, 'Passwords do not match.')

        # Valid registration creates staff Admin user and redirects to admin login
        res_ok = self.client.post(reverse('admin_register'), {
            'full_name': 'Super Admin',
            'email': 'newadmin@enterprise.com',
            'phone': '+91 9876543210',
            'password': 'AdminPassword123!',
            'confirm_password': 'AdminPassword123!',
        }, follow=True)
        self.assertRedirects(res_ok, reverse('admin_login'))
        self.assertContains(res_ok, 'created successfully')

        user = User.objects.get(email='newadmin@enterprise.com')
        self.assertTrue(user.is_staff)
        self.assertEqual(user.profile.role, UserProfile.Role.ADMIN)
        self.assertEqual(user.profile.phone, '+91 9876543210')


class InvoiceBillingQRPDFTests(TestCase):
    """
    Tests for dynamic multi-product invoice creation, GST & discount calculation,
    DB persistence, QR code generation, invoice list pagination, and PDF export.
    """

    def setUp(self):
        self.client = Client()
        self.dist_user = User.objects.create_user(
            username='inv_dist@partner.com',
            email='inv_dist@partner.com',
            password='DistributorPassword123!',
            first_name='Invoice Partner'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.company_name = 'Apex QR Billing Pvt Ltd'
        self.dist_user.profile.phone = '+91 9876543210'
        self.dist_user.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Neha Sharma',
            email='neha@retail.com',
            phone='9876501234',
            address='22 SG Highway',
            city='Ahmedabad'
        )
        self.prod1 = Product.objects.create(
            distributor=self.dist_user,
            name='QR POS Terminal',
            category='Hardware',
            sku='POS-100',
            price=Decimal('1000.00'),
            stock=10,
            gst_rate=Decimal('18.00'),
        )
        self.prod2 = Product.objects.create(
            distributor=self.dist_user,
            name='Thermal Paper Pack',
            category='Supplies',
            sku='TPR-200',
            price=Decimal('200.00'),
            stock=20,
            gst_rate=Decimal('12.00'),
        )

    def test_invoice_create_renders_dynamic_dropdowns_and_catalog_json(self):
        self.client.force_login(self.dist_user)
        res = self.client.get(reverse('invoice_create'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'distributor/invoice_list.html')
        self.assertContains(res, 'Neha Sharma')
        self.assertContains(res, 'QR POS Terminal')
        self.assertContains(res, 'Thermal Paper Pack')
        self.assertContains(res, 'invoice-products-data')

    def test_create_multi_product_invoice_with_discount_gst_qr_and_toast(self):
        self.client.force_login(self.dist_user)
        res = self.client.post(reverse('invoice_create'), {
            'customer': self.customer.id,
            'status': Invoice.Status.PAID,
            'notes': 'Paid via UPI QR',
            'items-TOTAL_FORMS': '2',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-product': self.prod1.id,
            'items-0-quantity': '2',
            'items-0-gst_rate': '18.00',
            'items-0-discount_percent': '10.00',
            'items-1-product': self.prod2.id,
            'items-1-quantity': '3',
            'items-1-gst_rate': '12.00',
            'items-1-discount_percent': '0.00',
        }, follow=True)

        self.assertRedirects(res, reverse('invoice_list'))
        self.assertContains(res, 'created successfully for Neha Sharma!')

        invoice = Invoice.objects.get(distributor=self.dist_user, customer=self.customer)
        self.assertEqual(invoice.items.count(), 2)
        # Item 1: 2 * 1000 = 2000; 10% disc = 200; taxable = 1800; GST 18% = 324 -> 2124
        # Item 2: 3 * 200 = 600; 0% disc = 0; taxable = 600; GST 12% = 72 -> 672
        self.assertEqual(invoice.subtotal, Decimal('2600.00'))
        self.assertEqual(invoice.total_discount, Decimal('200.00'))
        self.assertEqual(invoice.total_gst, Decimal('396.00'))
        self.assertEqual(invoice.grand_total, Decimal('2796.00'))
        self.assertIn(invoice.invoice_number, invoice.qr_code_data)
        self.assertIn('Neha Sharma', invoice.qr_code_data)

        # Stock decremented accurately
        self.prod1.refresh_from_db()
        self.prod2.refresh_from_db()
        self.assertEqual(self.prod1.stock, 8)
        self.assertEqual(self.prod2.stock, 17)

    def test_invoice_stock_validation_prevents_over_ordering(self):
        self.client.force_login(self.dist_user)
        res = self.client.post(reverse('invoice_create'), {
            'customer': self.customer.id,
            'status': Invoice.Status.UNPAID,
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-product': self.prod1.id,
            'items-0-quantity': '99',
            'items-0-gst_rate': '18.00',
            'items-0-discount_percent': '0.00',
        })
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'available in stock')
        self.assertEqual(Invoice.objects.filter(distributor=self.dist_user).count(), 0)

    def test_invoice_list_pagination_and_pdf_export_with_qr(self):
        from apps.authentication.services import InvoiceQRService

        for i in range(1, 11):
            inv = Invoice.objects.create(
                distributor=self.dist_user,
                customer=self.customer,
                invoice_number=f'INV-TEST-{i:03d}',
                status=Invoice.Status.PAID if i % 2 == 0 else Invoice.Status.UNPAID,
            )
            InvoiceItem.objects.create(invoice=inv, product=self.prod1, quantity=1)
            inv.recalculate_totals()
            inv.qr_code_data = InvoiceQRService.build_invoice_qr_payload(inv)
            inv.save(update_fields=['qr_code_data'])

        self.client.force_login(self.dist_user)
        res_p1 = self.client.get(reverse('invoice_list'))
        self.assertEqual(res_p1.status_code, 200)
        self.assertEqual(len(res_p1.context['invoices']), 8)
        self.assertTrue(res_p1.context['page_obj'].has_next())
        self.assertContains(res_p1, 'data:image/png;base64,')

        res_p2 = self.client.get(reverse('invoice_list'), {'page': 2})
        self.assertEqual(len(res_p2.context['invoices']), 2)

        # PDF Export returns valid PDF bytes
        first_inv = Invoice.objects.filter(distributor=self.dist_user).first()
        res_pdf = self.client.get(reverse('invoice_pdf', args=[first_inv.id]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF-'))

        # Invoice detail view shows Download Invoice as PDF button and QR image
        res_detail = self.client.get(reverse('invoice_detail', args=[first_inv.id]))
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, 'Download Invoice as PDF')
        self.assertContains(res_detail, reverse('invoice_pdf', args=[first_inv.id]))
        self.assertContains(res_detail, 'data:image/png;base64,')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_invoice_can_be_emailed_to_customer_with_pdf_attachment(self):
        invoice = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-EMAIL-001',
            status=Invoice.Status.UNPAID,
        )
        InvoiceItem.objects.create(invoice=invoice, product=self.prod1, quantity=1)
        invoice.recalculate_totals()

        self.client.force_login(self.dist_user)
        response = self.client.post(reverse('invoice_email_share', args=[invoice.id]), follow=True)

        self.assertRedirects(response, reverse('invoice_detail', args=[invoice.id]))
        self.assertContains(response, f"was emailed to {self.customer.email}")
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, [self.customer.email])
        self.assertEqual(sent_email.subject, f"Invoice {invoice.invoice_number}")
        self.assertEqual(sent_email.attachments[0][0], f"Invoice_{invoice.invoice_number}.pdf")
        self.assertEqual(sent_email.attachments[0][2], 'application/pdf')
        self.assertTrue(sent_email.attachments[0][1].startswith(b'%PDF-'))

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_invoice_email_share_rejects_customer_without_email(self):
        customer_without_email = Customer.objects.create(
            distributor=self.dist_user,
            name='No Email Customer',
            email='',
            phone='9876501111',
            address='Ahmedabad',
        )
        invoice = Invoice.objects.create(
            distributor=self.dist_user,
            customer=customer_without_email,
            invoice_number='INV-EMAIL-002',
            status=Invoice.Status.UNPAID,
        )

        self.client.force_login(self.dist_user)
        response = self.client.post(reverse('invoice_email_share', args=[invoice.id]), follow=True)

        self.assertContains(response, 'customer has no email address')
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_invoice_create_automatically_emails_pdf_to_customer(self):
        mail.outbox.clear()
        self.client.force_login(self.dist_user)
        res = self.client.post(reverse('invoice_create'), {
            'customer': self.customer.id,
            'status': Invoice.Status.UNPAID,
            'notes': 'Auto email test',
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-product': self.prod1.id,
            'items-0-quantity': '1',
            'items-0-gst_rate': '18.00',
            'items-0-discount_percent': '0.00',
        }, follow=True)

        self.assertRedirects(res, reverse('invoice_list'))
        invoice = Invoice.objects.get(distributor=self.dist_user, customer=self.customer)
        self.assertContains(res, f"Invoice PDF emailed to {self.customer.email}")
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, [self.customer.email])
        self.assertEqual(sent_email.subject, f"Invoice {invoice.invoice_number}")
        self.assertEqual(sent_email.attachments[0][0], f"Invoice_{invoice.invoice_number}.pdf")
        self.assertEqual(sent_email.attachments[0][2], 'application/pdf')
        self.assertTrue(sent_email.attachments[0][1].startswith(b'%PDF-'))

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_invoice_create_succeeds_with_warning_when_customer_has_no_email(self):
        mail.outbox.clear()
        customer_without_email = Customer.objects.create(
            distributor=self.dist_user,
            name='No Email Buyer',
            email='',
            phone='9876502222',
            address='Surat',
        )
        self.client.force_login(self.dist_user)
        res = self.client.post(reverse('invoice_create'), {
            'customer': customer_without_email.id,
            'status': Invoice.Status.UNPAID,
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-product': self.prod1.id,
            'items-0-quantity': '1',
            'items-0-gst_rate': '18.00',
            'items-0-discount_percent': '0.00',
        }, follow=True)

        self.assertRedirects(res, reverse('invoice_list'))
        self.assertTrue(Invoice.objects.filter(distributor=self.dist_user, customer=customer_without_email).exists())
        self.assertContains(res, 'created successfully for No Email Buyer!')
        self.assertContains(res, 'customer has no email address')
        self.assertEqual(len(mail.outbox), 0)

    def test_invoice_create_succeeds_with_warning_when_email_send_fails(self):
        from unittest.mock import patch

        self.client.force_login(self.dist_user)
        with patch('apps.authentication.services.EmailMultiAlternatives.send', side_effect=OSError('SMTP down')):
            res = self.client.post(reverse('invoice_create'), {
                'customer': self.customer.id,
                'status': Invoice.Status.UNPAID,
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '0',
                'items-MIN_NUM_FORMS': '1',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-product': self.prod1.id,
                'items-0-quantity': '1',
                'items-0-gst_rate': '18.00',
                'items-0-discount_percent': '0.00',
            }, follow=True)

        self.assertRedirects(res, reverse('invoice_list'))
        self.assertTrue(Invoice.objects.filter(distributor=self.dist_user, customer=self.customer).exists())
        self.assertContains(res, 'created successfully for Neha Sharma!')
        self.assertContains(res, 'Could not email invoice')


class AdminReportsAndAPITests(TestCase):
    """Tests for Admin Dashboard Reports section, CSV export, and JSON registration APIs."""

    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username='reports_admin@enterprise.com',
            email='reports_admin@enterprise.com',
            password='AdminPassword123!',
            first_name='Admin Reports',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

        self.dist_user = User.objects.create_user(
            username='reports_dist@partner.com',
            email='reports_dist@partner.com',
            password='DistributorPassword123!',
            first_name='Reports Distributor'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Report Client',
            email='repclient@shop.com',
            phone='9876543210',
            address='44 Business Park'
        )
        self.product = Product.objects.create(
            distributor=self.dist_user,
            name='Low Stock Scanner',
            category='Hardware',
            price=Decimal('500.00'),
            stock=3,
            gst_rate=Decimal('18.00')
        )
        self.invoice = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-REP-001',
            status=Invoice.Status.PAID
        )
        InvoiceItem.objects.create(invoice=self.invoice, product=self.product, quantity=2)
        self.invoice.recalculate_totals()

    def test_admin_dashboard_reports_section_and_csv_export(self):
        self.client.force_login(self.admin_user)
        res = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Reports: Distributor Activity &amp; Revenue')
        self.assertContains(res, 'Payment &amp; Stock Report')
        self.assertContains(res, 'Billing &amp; Invoices Date-Range Report')
        self.assertContains(res, 'INV-REP-001')
        self.assertContains(res, 'Low Stock Scanner')

        res_csv = self.client.get(reverse('admin_reports_csv'))
        self.assertEqual(res_csv.status_code, 200)
        self.assertEqual(res_csv['Content-Type'], 'text/csv')
        self.assertIn('INV-REP-001', res_csv.content.decode('utf-8'))

    def test_api_admin_register_success_and_validation(self):
        import json
        # Invalid payload returns 400 with field errors
        res_bad = self.client.post(
            reverse('api_admin_register'),
            data=json.dumps({'full_name': '', 'email': 'bad', 'phone': '12', 'password': '123'}),
            content_type='application/json'
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertFalse(res_bad.json()['success'])

        # Valid JSON creates Admin account and returns 201
        res_ok = self.client.post(
            reverse('api_admin_register'),
            data=json.dumps({
                'full_name': 'API Admin',
                'email': 'apiadmin@enterprise.com',
                'phone': '+91 9876543210',
                'password': 'StrongAdminPassword2026!',
            }),
            content_type='application/json'
        )
        self.assertEqual(res_ok.status_code, 201)
        data = res_ok.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['role'], 'ADMIN')
        created_user = User.objects.get(email='apiadmin@enterprise.com')
        self.assertTrue(created_user.is_staff)

    def test_api_distributor_customer_register_auth_and_creation(self):
        import json
        payload = {
            'name': 'API Customer',
            'email': 'apicust@store.com',
            'phone': '+91 9988776655',
            'address': '77 Tech Park Road',
            'city': 'Pune',
        }

        # Unauthenticated returns 401
        res_unauth = self.client.post(
            reverse('api_distributor_customer_register'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res_unauth.status_code, 401)

        # Admin user returns 403
        self.client.force_login(self.admin_user)
        res_admin = self.client.post(
            reverse('api_distributor_customer_register'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res_admin.status_code, 403)

        # Authenticated Distributor creates customer and returns 201
        self.client.force_login(self.dist_user)
        res_ok = self.client.post(
            reverse('api_distributor_customer_register'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res_ok.status_code, 201)
        data = res_ok.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['customer']['email'], 'apicust@store.com')
        self.assertTrue(Customer.objects.filter(distributor=self.dist_user, email='apicust@store.com').exists())


class QRDecoderAndDateRangeReportTests(TestCase):
    """
    Tests for OpenCV QR code image decoding, invalid/empty QR handling,
    date-range report form validation, invoice counts/amount collected, and xhtml2pdf export.
    """

    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username='qr_rep_admin@enterprise.com',
            email='qr_rep_admin@enterprise.com',
            password='AdminPassword123!',
            is_staff=True
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

        self.dist_user = User.objects.create_user(
            username='qr_rep_dist@partner.com',
            email='qr_rep_dist@partner.com',
            password='DistributorPassword123!',
            first_name='QR Distributor'
        )
        self.dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist_user.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist_user,
            name='Meera Shah',
            email='meera@client.com',
            phone='9876543210',
            address='15 CG Road'
        )
        self.product = Product.objects.create(
            distributor=self.dist_user,
            name='QR Printer Pro',
            category='Hardware',
            price=Decimal('1000.00'),
            stock=10,
            gst_rate=Decimal('18.00')
        )
        self.invoice = Invoice.objects.create(
            distributor=self.dist_user,
            customer=self.customer,
            invoice_number='INV-QR-DEC-001',
            status=Invoice.Status.PAID
        )
        InvoiceItem.objects.create(invoice=self.invoice, product=self.product, quantity=1)
        self.invoice.recalculate_totals()

        from apps.authentication.services import InvoiceQRService
        self.invoice.qr_code_data = InvoiceQRService.build_invoice_qr_payload(self.invoice)
        self.invoice.save(update_fields=['qr_code_data'])

    def _make_qr_png_file(self, payload_text, filename='invoice_qr.png'):
        import io
        import qrcode
        from django.core.files.uploadedfile import SimpleUploadedFile

        qr = qrcode.QRCode(box_size=8, border=4)
        qr.add_data(payload_text)
        qr.make(fit=True)
        img = qr.make_image(fill_color='#1F1F1F', back_color='#FFFFFF').convert('RGB')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_qr_decoder_valid_invoice_qr_image(self):
        self.client.force_login(self.dist_user)
        qr_file = self._make_qr_png_file(self.invoice.qr_code_data)
        res = self.client.post(reverse('qr_decoder'), {'qr_image': qr_file})
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'distributor/qr_scanner.html')
        self.assertContains(res, 'QR code decoded successfully')
        self.assertContains(res, 'INV-QR-DEC-001')
        self.assertContains(res, 'Meera Shah')
        self.assertContains(res, '1180.00')

    def test_qr_decoder_handles_empty_invalid_and_non_invoice_uploads(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.dist_user)

        # 1. Missing file
        res_missing = self.client.post(reverse('qr_decoder'), {})
        self.assertContains(res_missing, 'Please select a QR code image file to upload.')

        # 2. Blank image with no QR code
        blank_buf = io.BytesIO()
        Image.new('RGB', (120, 120), color='white').save(blank_buf, format='PNG')
        blank_file = SimpleUploadedFile('blank.png', blank_buf.getvalue(), content_type='image/png')
        res_blank = self.client.post(reverse('qr_decoder'), {'qr_image': blank_file})
        self.assertContains(res_blank, 'No readable QR code found')

        # 3. Corrupted non-image bytes
        bad_file = SimpleUploadedFile('bad.png', b'not-an-image', content_type='image/png')
        res_bad = self.client.post(reverse('qr_decoder'), {'qr_image': bad_file})
        self.assertContains(res_bad, 'Invalid image format')

        # 4. QR code with non-invoice plain text
        non_inv_qr = self._make_qr_png_file('HELLO-WORLD-PLAIN-TEXT')
        res_plain = self.client.post(reverse('qr_decoder'), {'qr_image': non_inv_qr})
        self.assertContains(res_plain, 'does not contain valid invoice JSON data')

    def test_date_range_report_validation_and_totals(self):
        from django.utils import timezone
        today = timezone.localdate()

        self.client.force_login(self.dist_user)

        # Empty date rejected
        res_empty = self.client.get(reverse('distributor_reports'), {
            'start_date': '',
            'end_date': today.strftime('%Y-%m-%d'),
            'generate_report': '1',
        })
        self.assertContains(res_empty, 'Please select a start date.')

        # Inverted date range rejected
        res_inv = self.client.get(reverse('distributor_reports'), {
            'start_date': (today + timezone.timedelta(days=2)).strftime('%Y-%m-%d'),
            'end_date': today.strftime('%Y-%m-%d'),
            'generate_report': '1',
        })
        self.assertContains(res_inv, 'End date must be on or after start date.')

        # Valid date range shows exact count & amount collected
        res_ok = self.client.get(reverse('distributor_reports'), {
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': today.strftime('%Y-%m-%d'),
            'generate_report': '1',
        })
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.context['range_invoice_count'], 1)
        self.assertEqual(res_ok.context['range_amount_collected'], Decimal('1180.00'))

        # Distributor & Admin PDF export return valid PDF bytes
        res_dist_pdf = self.client.get(reverse('distributor_reports_pdf'), {
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': today.strftime('%Y-%m-%d'),
            'generate_report': '1',
        })
        self.assertEqual(res_dist_pdf.status_code, 200)
        self.assertEqual(res_dist_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_dist_pdf.content.startswith(b'%PDF-'))

        self.client.force_login(self.admin_user)
        res_admin_pdf = self.client.get(reverse('admin_reports_pdf'), {
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': today.strftime('%Y-%m-%d'),
            'generate_report': '1',
        })
        self.assertEqual(res_admin_pdf.status_code, 200)
        self.assertEqual(res_admin_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_admin_pdf.content.startswith(b'%PDF-'))


class AdminControlPanelCRUDTests(TestCase):
    """
    Tests for Admin sidebar layout and full data access (view, add, edit, delete)
    across Distributors, Customers, Products, Invoices, and Admin Accounts.
    """

    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username='panel_admin@enterprise.com',
            email='panel_admin@enterprise.com',
            password='AdminPassword123!',
            first_name='Panel Admin',
            is_staff=True,
        )
        self.admin_user.profile.role = UserProfile.Role.ADMIN
        self.admin_user.profile.save()

        self.dist1 = User.objects.create_user(
            username='dist1@partner.com',
            email='dist1@partner.com',
            password='DistributorPassword123!',
            first_name='Alpha Traders',
        )
        self.dist1.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist1.profile.phone = '9876543210'
        self.dist1.profile.save()

        self.dist2 = User.objects.create_user(
            username='dist2@partner.com',
            email='dist2@partner.com',
            password='DistributorPassword123!',
            first_name='Beta Supplies',
        )
        self.dist2.profile.role = UserProfile.Role.DISTRIBUTOR
        self.dist2.profile.phone = '9876500000'
        self.dist2.profile.save()

        self.customer = Customer.objects.create(
            distributor=self.dist1,
            name='Kiran Patel',
            email='kiran@buyer.com',
            phone='9876511111',
            address='101 Ring Road',
        )
        self.product = Product.objects.create(
            distributor=self.dist1,
            name='Smart QR Stand',
            category='Hardware',
            price=Decimal('500.00'),
            stock=10,
            gst_rate=Decimal('18.00'),
        )
        self.invoice = Invoice.objects.create(
            distributor=self.dist1,
            customer=self.customer,
            invoice_number='INV-ADM-001',
            status=Invoice.Status.UNPAID,
        )
        InvoiceItem.objects.create(invoice=self.invoice, product=self.product, quantity=2)
        self.invoice.recalculate_totals()

    def test_admin_sidebar_renders_and_blocks_distributor_access(self):
        self.client.force_login(self.admin_user)
        res = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'admin/base.html')
        self.assertContains(res, 'app-sidebar')
        self.assertContains(res, reverse('admin_distributor_list'))
        self.assertContains(res, reverse('admin_customer_list'))
        self.assertContains(res, reverse('admin_product_list'))
        self.assertContains(res, reverse('admin_invoice_list'))
        self.assertContains(res, reverse('admin_user_list'))
        self.assertNotContains(res, '/django-admin/')
        self.assertNotContains(res, 'Django Admin')

        res_dist_list = self.client.get(reverse('admin_distributor_list'))
        self.assertEqual(res_dist_list.status_code, 200)
        self.assertNotContains(res_dist_list, 'Invoices / Revenue')
        self.assertNotContains(res_dist_list, '1180.00')

        # Admin does not sell directly: seller-style Total Billed Revenue card removed,
        # replaced by distributor catalog, pricing, and multi-graph analytics
        self.assertNotContains(res, 'Total Billed Revenue')
        self.assertNotContains(res, 'Export Reports CSV')
        self.assertNotContains(res, 'Download CSV')
        self.assertContains(res, 'Download Report PDF')
        self.assertContains(res, 'Distributors Network')
        self.assertContains(res, 'Distributor Products')
        self.assertContains(res, 'Distributor Revenue vs Product Stock Value')
        self.assertContains(res, 'Product Price &amp; Stock by Category')
        self.assertContains(res, '7-Day Distributor Invoice Trend')
        # Exact 2 decimal places on avg price (500.00), catalog value (5000.00), and invoice revenue (1180.00)
        self.assertContains(res, '500.00')
        self.assertContains(res, '5000.00')
        self.assertContains(res, '1180.00')

        # Distributor cannot access admin management pages
        self.client.force_login(self.dist1)
        for url_name in ('admin_distributor_list', 'admin_customer_list', 'admin_product_list', 'admin_invoice_list', 'admin_user_list'):
            denied = self.client.get(reverse(url_name), follow=True)
            self.assertRedirects(denied, reverse('admin_login'))

    def test_admin_distributor_crud_and_safe_delete(self):
        self.client.force_login(self.admin_user)

        # Add distributor
        res_add = self.client.post(reverse('admin_distributor_add'), {
            'full_name': 'Gamma Distributors',
            'email': 'gamma@partner.com',
            'phone': '9123456789',
            'company_name': 'Gamma Corp',
            'gst_number': '24GAMMA1234A1Z5',
            'address': 'SG Highway, Ahmedabad',
            'password': 'StrongPassword123!',
            'is_active': 'on',
        }, follow=True)
        self.assertRedirects(res_add, reverse('admin_distributor_list'))
        new_dist = User.objects.get(email='gamma@partner.com')
        self.assertEqual(new_dist.profile.role, UserProfile.Role.DISTRIBUTOR)
        self.assertEqual(new_dist.profile.company_name, 'Gamma Corp')

        # Edit distributor
        res_edit = self.client.post(reverse('admin_distributor_edit', args=[new_dist.id]), {
            'full_name': 'Gamma Updated',
            'email': 'gamma@partner.com',
            'phone': '9123456780',
            'company_name': 'Gamma Enterprises',
            'gst_number': '',
            'address': 'Vadodara',
            'password': '',
            'is_active': 'on',
        }, follow=True)
        self.assertRedirects(res_edit, reverse('admin_distributor_list'))
        new_dist.refresh_from_db()
        self.assertEqual(new_dist.first_name, 'Gamma Updated')
        self.assertEqual(new_dist.profile.phone, '9123456780')

        # Safe delete blocks distributor with linked invoices
        res_del_blocked = self.client.post(reverse('admin_distributor_delete', args=[self.dist1.id]), follow=True)
        self.assertContains(res_del_blocked, 'invoices are linked')
        self.assertTrue(User.objects.filter(pk=self.dist1.id).exists())

        # Deleting distributor without invoices succeeds
        res_del_ok = self.client.post(reverse('admin_distributor_delete', args=[new_dist.id]), follow=True)
        self.assertRedirects(res_del_ok, reverse('admin_distributor_list'))
        self.assertFalse(User.objects.filter(pk=new_dist.id).exists())

    def test_admin_customer_and_product_crud(self):
        self.client.force_login(self.admin_user)

        # Customer add + edit + safe delete
        res_cust_add = self.client.post(reverse('admin_customer_add'), {
            'distributor': self.dist2.id,
            'name': 'Priya Desai',
            'email': 'priya@shop.com',
            'phone': '9898989898',
            'company_name': 'Desai Mart',
            'address': '14 CG Road',
            'city': 'Ahmedabad',
            'is_active': 'on',
        }, follow=True)
        self.assertRedirects(res_cust_add, reverse('admin_customer_list'))
        cust = Customer.objects.get(email='priya@shop.com')

        self.client.post(reverse('admin_customer_edit', args=[cust.id]), {
            'distributor': self.dist1.id,
            'name': 'Priya Shah',
            'email': 'priya@shop.com',
            'phone': '9898989898',
            'address': '15 CG Road',
            'is_active': 'on',
        }, follow=True)
        cust.refresh_from_db()
        self.assertEqual(cust.name, 'Priya Shah')
        self.assertEqual(cust.distributor_id, self.dist1.id)

        # Linked customer cannot be deleted; unlinked can
        res_cust_block = self.client.post(reverse('admin_customer_delete', args=[self.customer.id]), follow=True)
        self.assertContains(res_cust_block, 'invoices are linked')
        self.client.post(reverse('admin_customer_delete', args=[cust.id]), follow=True)
        self.assertFalse(Customer.objects.filter(pk=cust.id).exists())

        # Product add + edit + safe delete
        res_prod_add = self.client.post(reverse('admin_product_add'), {
            'distributor': self.dist2.id,
            'name': 'Admin Added Reader',
            'category': 'Hardware',
            'sku': 'ADM-900',
            'price': '750.00',
            'stock': '25',
            'gst_rate': '18.00',
            'unit': 'pcs',
            'is_active': 'on',
        }, follow=True)
        self.assertRedirects(res_prod_add, reverse('admin_product_list'))
        prod = Product.objects.get(sku='ADM-900')

        self.client.post(reverse('admin_product_edit', args=[prod.id]), {
            'distributor': self.dist2.id,
            'name': 'Admin Updated Reader',
            'category': 'Hardware',
            'sku': 'ADM-900',
            'price': '800.00',
            'stock': '30',
            'gst_rate': '18.00',
            'unit': 'pcs',
            'is_active': 'on',
        }, follow=True)
        prod.refresh_from_db()
        self.assertEqual(prod.name, 'Admin Updated Reader')
        self.assertEqual(prod.stock, 30)

        res_prod_block = self.client.post(reverse('admin_product_delete', args=[self.product.id]), follow=True)
        self.assertContains(res_prod_block, 'linked to existing invoices')
        self.client.post(reverse('admin_product_delete', args=[prod.id]), follow=True)
        self.assertFalse(Product.objects.filter(pk=prod.id).exists())

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_admin_invoice_edit_pdf_email_and_delete_restores_stock(self):
        self.client.force_login(self.admin_user)

        # View detail
        res_detail = self.client.get(reverse('admin_invoice_detail', args=[self.invoice.id]))
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, 'INV-ADM-001')

        # Edit status -> PAID and sync QR payload
        res_edit = self.client.post(reverse('admin_invoice_edit', args=[self.invoice.id]), {
            'status': Invoice.Status.PAID,
            'notes': 'Verified by Admin',
        }, follow=True)
        self.assertRedirects(res_edit, reverse('admin_invoice_detail', args=[self.invoice.id]))
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, Invoice.Status.PAID)
        self.assertIn('"status":"PAID"', self.invoice.qr_code_data)

        # PDF export
        res_pdf = self.client.get(reverse('admin_invoice_pdf', args=[self.invoice.id]))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF-'))

        # Email PDF
        mail.outbox.clear()
        res_email = self.client.post(reverse('admin_invoice_email', args=[self.invoice.id]), follow=True)
        self.assertRedirects(res_email, reverse('admin_invoice_detail', args=[self.invoice.id]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.customer.email])

        # Delete invoice restores stock (10 -> 12)
        res_del = self.client.post(reverse('admin_invoice_delete', args=[self.invoice.id]), follow=True)
        self.assertRedirects(res_del, reverse('admin_invoice_list'))
        self.assertFalse(Invoice.objects.filter(pk=self.invoice.id).exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 12)

    def test_admin_user_management_and_self_protection(self):
        self.client.force_login(self.admin_user)

        # Cannot delete self
        res_self_del = self.client.post(reverse('admin_user_delete', args=[self.admin_user.id]), follow=True)
        self.assertContains(res_self_del, 'cannot delete your own')
        self.assertTrue(User.objects.filter(pk=self.admin_user.id).exists())

        # Create another admin, edit, then delete
        self.client.post(reverse('admin_user_add'), {
            'full_name': 'Second Admin',
            'email': 'admin2@enterprise.com',
            'phone': '9000011111',
            'password': 'AdminPassword123!',
            'is_active': 'on',
        }, follow=True)
        admin2 = User.objects.get(email='admin2@enterprise.com')
        self.assertEqual(admin2.profile.role, UserProfile.Role.ADMIN)

        self.client.post(reverse('admin_user_edit', args=[admin2.id]), {
            'full_name': 'Second Admin Updated',
            'email': 'admin2@enterprise.com',
            'phone': '9000022222',
            'password': '',
            'is_active': 'on',
        }, follow=True)
        admin2.refresh_from_db()
        self.assertEqual(admin2.first_name, 'Second Admin Updated')

        self.client.post(reverse('admin_user_delete', args=[admin2.id]), follow=True)
        self.assertFalse(User.objects.filter(pk=admin2.id).exists())

    def test_cancelled_invoice_deducted_from_revenue_graphs_and_admin_pdf(self):
        # Create a second PAID invoice so we verify partial cancellation math cleanly
        paid_inv = Invoice.objects.create(
            distributor=self.dist1,
            customer=self.customer,
            invoice_number='INV-ADM-002',
            status=Invoice.Status.PAID,
        )
        InvoiceItem.objects.create(invoice=paid_inv, product=self.product, quantity=1)
        paid_inv.recalculate_totals()  # 590.00

        self.client.force_login(self.admin_user)
        # Before cancelling INV-ADM-001 (1180.00): net active revenue = 1770.00
        res_before = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res_before.context['total_revenue'], Decimal('1770.00'))
        self.assertEqual(res_before.context['weekly_revenue'], Decimal('1770.00'))
        self.assertEqual(res_before.context['cancelled_revenue'], Decimal('0.00'))

        # Cancel INV-ADM-001 -> deducts 1180.00 from total/graph/distributor revenue & restores 2 stock (10 -> 12)
        self.client.post(reverse('admin_invoice_edit', args=[self.invoice.id]), {
            'status': Invoice.Status.CANCELLED,
            'notes': 'Order cancelled by customer',
        }, follow=True)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 12)

        res_after = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res_after.context['total_revenue'], Decimal('590.00'))
        self.assertEqual(res_after.context['paid_revenue'], Decimal('590.00'))
        self.assertEqual(res_after.context['unpaid_revenue'], Decimal('0.00'))
        self.assertEqual(res_after.context['cancelled_revenue'], Decimal('1180.00'))
        self.assertEqual(res_after.context['weekly_revenue'], Decimal('590.00'))
        self.assertEqual(res_after.context['range_total_billed'], Decimal('590.00'))
        self.assertEqual(res_after.context['range_cancelled_amount'], Decimal('1180.00'))

        dist1_row = next(d for d in res_after.context['distributor_reports'] if d.id == self.dist1.id)
        self.assertEqual(dist1_row.billed_revenue, Decimal('590.00'))
        self.assertEqual(dist1_row.cancelled_revenue, Decimal('1180.00'))

        # Distributor dashboard also excludes cancelled invoice from total_revenue
        self.client.force_login(self.dist1)
        res_dist = self.client.get(reverse('distributor_dashboard'))
        self.assertEqual(res_dist.context['total_revenue'], Decimal('590.00'))
        self.assertEqual(res_dist.context['weekly_revenue'], Decimal('590.00'))

        # Admin PDF report renders with tailored Admin template and valid PDF bytes
        self.client.force_login(self.admin_user)
        res_pdf = self.client.get(reverse('admin_reports_pdf'))
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF-'))
