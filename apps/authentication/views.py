from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.views.decorators.cache import never_cache
from django.http import JsonResponse
from django.urls import reverse
from .decorators import admin_required, distributor_required, is_admin_user, is_distributor_user
from .models import OTPVerification, UserProfile
from .services import OTPService
from .forms import ForgotPasswordRequestForm, OTPVerificationForm, ResetPasswordForm, DistributorRegistrationForm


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


@admin_required
def admin_dashboard_view(request):
    """
    Protected Admin Dashboard (Placeholder for Day 1).
    """
    context = {
        'user': request.user,
        'role': 'Administrator',
    }
    return render(request, 'admin/dashboard.html', context)


@never_cache
def admin_logout_view(request):
    """
    Logs out the admin user, clears the session, and redirects to /admin/login/.
    """
    logout(request)
    messages.info(request, "You have been logged out from the Admin portal.")
    return redirect('admin_login')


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
    Protected Distributor Dashboard (Placeholder for Day 1).
    """
    context = {
        'user': request.user,
        'role': 'Distributor',
    }
    return render(request, 'distributor/dashboard.html', context)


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
