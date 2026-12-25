import os
from django.core.management.base import BaseCommand
from authentication.models import User


class Command(BaseCommand):
    help = 'Ensures default super admin account exists safely without seeding candidate user accounts.'

    def handle(self, *args, **kwargs):
        admin_username = os.getenv('INITIAL_ADMIN_USERNAME', 'admin1')
        admin_password = os.getenv('INITIAL_ADMIN_PASSWORD', 'admin@123')
        admin_email = os.getenv('INITIAL_ADMIN_EMAIL', 'admin@placementarena.in')

        if not User.objects.filter(username=admin_username).exists():
            admin = User.objects.create(
                username=admin_username,
                email=admin_email,
                role='super_admin',
                user_type='standalone',
                status='confirmed',
                display_name='Super Admin',
                is_staff=True,
                is_superuser=True,
            )
            admin.set_password(admin_password)
            admin.save()
            self.stdout.write(f'Created default super admin account: {admin_username}')

        self.stdout.write('Initial admin check complete. No candidate accounts seeded.')
