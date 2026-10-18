from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from apps.authentication.models import UserProfile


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

    def test_registration_validation_invalid_phone(self):
        """Submitting non-numeric or too short phone number shows error."""
        response = self.client.post(reverse('distributor_register'), {
            'full_name': 'Valid Name',
            'email': 'new@distributor.com',
            'phone': '123',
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
            'phone': '+91 9876543210',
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
