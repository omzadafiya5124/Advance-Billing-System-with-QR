from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from apps.authentication.models import UserProfile


class Command(BaseCommand):
    help = "Initializes default test users for Admin and Distributor testing"

    def handle(self, *args, **options):
        # 1. Admin User
        admin_user, created_admin = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@billing.local',
                'is_staff': True,
                'is_superuser': True,
            }
        )
        admin_user.set_password('Admin@12345')
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.save()
        
        # Ensure role is set to ADMIN
        if hasattr(admin_user, 'profile'):
            admin_user.profile.role = UserProfile.Role.ADMIN
            admin_user.profile.save()

        status_admin = "Created" if created_admin else "Updated"
        self.stdout.write(self.style.SUCCESS(
            f"{status_admin} Admin User -> Username: admin (or admin@billing.local) | Password: Admin@12345"
        ))

        # 2. Distributor User
        dist_user, created_dist = User.objects.get_or_create(
            username='distributor',
            defaults={
                'email': 'distributor@billing.local',
                'is_staff': False,
                'is_superuser': False,
            }
        )
        dist_user.set_password('Distributor@12345')
        dist_user.is_staff = False
        dist_user.is_superuser = False
        dist_user.save()

        # Ensure role is set to DISTRIBUTOR
        if hasattr(dist_user, 'profile'):
            dist_user.profile.role = UserProfile.Role.DISTRIBUTOR
            dist_user.profile.save()

        status_dist = "Created" if created_dist else "Updated"
        self.stdout.write(self.style.SUCCESS(
            f"{status_dist} Distributor User -> Username: distributor (or distributor@billing.local) | Password: Distributor@12345"
        ))
