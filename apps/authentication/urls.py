from django.urls import path
from . import views

urlpatterns = [
    # Admin URLs
    path('admin/login/', views.admin_login_view, name='admin_login'),
    path('admin/register/', views.admin_register_view, name='admin_register'),
    path('admin/logout/', views.admin_logout_view, name='admin_logout'),
    path('admin/forgot-password/', views.forgot_password_view, {'portal': 'admin'}, name='admin_forgot_password'),
    path('admin/reports/export-csv/', views.admin_reports_csv_view, name='admin_reports_csv'),
    path('admin/reports/pdf/', views.admin_reports_pdf_view, name='admin_reports_pdf'),
    path('admin/distributors/', views.admin_distributor_list_view, name='admin_distributor_list'),
    path('admin/distributors/add/', views.admin_distributor_add_view, name='admin_distributor_add'),
    path('admin/distributors/<int:user_id>/edit/', views.admin_distributor_edit_view, name='admin_distributor_edit'),
    path('admin/distributors/<int:user_id>/delete/', views.admin_distributor_delete_view, name='admin_distributor_delete'),
    path('admin/customers/', views.admin_customer_list_view, name='admin_customer_list'),
    path('admin/customers/add/', views.admin_customer_add_view, name='admin_customer_add'),
    path('admin/customers/<int:customer_id>/edit/', views.admin_customer_edit_view, name='admin_customer_edit'),
    path('admin/customers/<int:customer_id>/delete/', views.admin_customer_delete_view, name='admin_customer_delete'),
    path('admin/products/', views.admin_product_list_view, name='admin_product_list'),
    path('admin/products/add/', views.admin_product_add_view, name='admin_product_add'),
    path('admin/products/<int:product_id>/edit/', views.admin_product_edit_view, name='admin_product_edit'),
    path('admin/products/<int:product_id>/delete/', views.admin_product_delete_view, name='admin_product_delete'),
    path('admin/invoices/', views.admin_invoice_list_view, name='admin_invoice_list'),
    path('admin/invoices/<int:invoice_id>/', views.admin_invoice_detail_view, name='admin_invoice_detail'),
    path('admin/invoices/<int:invoice_id>/edit/', views.admin_invoice_edit_view, name='admin_invoice_edit'),
    path('admin/invoices/<int:invoice_id>/pdf/', views.admin_invoice_pdf_view, name='admin_invoice_pdf'),
    path('admin/invoices/<int:invoice_id>/email/', views.admin_invoice_email_view, name='admin_invoice_email'),
    path('admin/invoices/<int:invoice_id>/delete/', views.admin_invoice_delete_view, name='admin_invoice_delete'),
    path('admin/admins/', views.admin_user_list_view, name='admin_user_list'),
    path('admin/admins/add/', views.admin_user_add_view, name='admin_user_add'),
    path('admin/admins/<int:user_id>/edit/', views.admin_user_edit_view, name='admin_user_edit'),
    path('admin/admins/<int:user_id>/delete/', views.admin_user_delete_view, name='admin_user_delete'),
    path('admin/', views.admin_dashboard_view, name='admin_dashboard'),

    # Distributor URLs
    path('distributor/login/', views.distributor_login_view, name='distributor_login'),
    path('distributor/logout/', views.distributor_logout_view, name='distributor_logout'),
    path('distributor/register/', views.distributor_register_view, name='distributor_register'),
    path('distributor/forgot-password/', views.forgot_password_view, {'portal': 'distributor'}, name='distributor_forgot_password'),
    path('distributor/profile/', views.distributor_profile_view, name='distributor_profile'),
    path('distributor/profile/edit/', views.distributor_profile_edit_view, name='distributor_profile_edit'),
    path('distributor/customers/', views.customer_list_view, name='customer_list'),
    path('distributor/customers/add/', views.customer_add_view, name='customer_add'),
    path('distributor/customers/<int:customer_id>/edit/', views.customer_edit_view, name='customer_edit'),
    path('distributor/customers/<int:customer_id>/delete/', views.customer_delete_view, name='customer_delete'),
    path('distributor/products/', views.product_list_view, name='product_list'),
    path('distributor/products/add/', views.product_add_view, name='product_add'),
    path('distributor/products/<int:product_id>/edit/', views.product_edit_view, name='product_edit'),
    path('distributor/products/<int:product_id>/delete/', views.product_delete_view, name='product_delete'),
    path('distributor/invoices/', views.invoice_list_view, name='invoice_list'),
    path('distributor/invoices/create/', views.invoice_create_view, name='invoice_create'),
    path('distributor/invoices/<int:invoice_id>/', views.invoice_detail_view, name='invoice_detail'),
    path('distributor/invoices/<int:invoice_id>/pdf/', views.invoice_pdf_view, name='invoice_pdf'),
    path('distributor/invoices/<int:invoice_id>/email/', views.invoice_email_share_view, name='invoice_email_share'),
    path('distributor/qr-scanner/', views.qr_decoder_view, name='qr_decoder'),
    path('distributor/reports/', views.distributor_reports_view, name='distributor_reports'),
    path('distributor/reports/pdf/', views.distributor_reports_pdf_view, name='distributor_reports_pdf'),
    path('distributor/', views.distributor_dashboard_view, name='distributor_dashboard'),

    # REST / JSON API Endpoints
    path('api/admin/register/', views.api_admin_register_view, name='api_admin_register'),
    path('api/distributor/customers/register/', views.api_distributor_customer_register_view, name='api_distributor_customer_register'),

    # Password Recovery & OTP Shared Workflow
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('verify-otp/', views.verify_otp_view, name='verify_otp'),
    path('resend-otp/', views.resend_otp_view, name='resend_otp'),
    path('reset-password/', views.reset_password_view, name='reset_password'),

    # Portal root selector
    path('', views.portal_home_view, name='portal_home'),
]
