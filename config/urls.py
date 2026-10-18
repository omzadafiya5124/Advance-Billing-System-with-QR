"""
URL configuration for Advance Billing System with QR project.
"""
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    # Built-in Django Admin interface
    path('django-admin/', admin.site.urls),

    # Application Authentication & Routing
    path('', include('apps.authentication.urls')),
]
