from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from django.views.decorators.cache import never_cache
from .models import UserProfile


def is_admin_user(user):
    """Check if the user is authenticated and possesses the Admin role."""
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    if hasattr(user, 'profile') and user.profile.role == UserProfile.Role.ADMIN:
        return True
    if user.is_staff and (not hasattr(user, 'profile') or user.profile.role == UserProfile.Role.ADMIN):
        return True
    return False


def is_distributor_user(user):
    """Check if the user is authenticated and possesses the Distributor role (and not an Admin)."""
    if not user.is_authenticated or not user.is_active:
        return False
    # Explicit role separation: Admin users are not treated as Distributors
    if user.is_superuser or user.is_staff:
        return False
    if hasattr(user, 'profile') and user.profile.role == UserProfile.Role.DISTRIBUTOR:
        return True
    return False


def admin_required(view_func):
    """
    Decorator for views that checks that the user is logged in and is an Admin.
    Also ensures page is never cached so back button after logout redirects to login.
    """
    @never_cache
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Please log in to access the Admin area.")
            return redirect('admin_login')
        if not is_admin_user(request.user):
            messages.error(request, "Access denied. You do not have administrator privileges.")
            return redirect('admin_login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def distributor_required(view_func):
    """
    Decorator for views that checks that the user is logged in and is a Distributor.
    Also ensures page is never cached so back button after logout redirects to login.
    """
    @never_cache
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Please log in to access the Distributor area.")
            return redirect('distributor_login')
        if not is_distributor_user(request.user):
            messages.error(request, "Access denied. You do not have distributor privileges.")
            return redirect('distributor_login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view
