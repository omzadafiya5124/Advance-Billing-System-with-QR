from django.urls import path
from . import views

urlpatterns = [
    # Admin URLs
    path('admin/login/', views.admin_login_view, name='admin_login'),
    path('admin/logout/', views.admin_logout_view, name='admin_logout'),
    path('admin/forgot-password/', views.forgot_password_view, {'portal': 'admin'}, name='admin_forgot_password'),
    path('admin/', views.admin_dashboard_view, name='admin_dashboard'),

    # Distributor URLs
    path('distributor/login/', views.distributor_login_view, name='distributor_login'),
    path('distributor/logout/', views.distributor_logout_view, name='distributor_logout'),
    path('distributor/register/', views.distributor_register_view, name='distributor_register'),
    path('distributor/forgot-password/', views.forgot_password_view, {'portal': 'distributor'}, name='distributor_forgot_password'),
    path('distributor/', views.distributor_dashboard_view, name='distributor_dashboard'),

    # Password Recovery & OTP Shared Workflow
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('verify-otp/', views.verify_otp_view, name='verify_otp'),
    path('resend-otp/', views.resend_otp_view, name='resend_otp'),
    path('reset-password/', views.reset_password_view, name='reset_password'),

    # Portal root selector
    path('', views.portal_home_view, name='portal_home'),
]
