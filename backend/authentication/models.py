import random
from datetime import timedelta
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone


class Institution(models.Model):
    """Represents a registered college/institution with a unique 6-digit college_id."""
    name = models.CharField(max_length=200)
    college_id = models.CharField(max_length=6, unique=True, db_index=True)
    departments = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def generate_unique_college_id(cls):
        """Generate a unique 6-digit numeric college_id (100000-999999)."""
        for _ in range(100):
            code = str(random.randint(100000, 999999))
            if not cls.objects.filter(college_id=code).exists():
                return code
        raise RuntimeError('Unable to generate unique 6-digit college ID.')

    def __str__(self):
        return f"{self.name} ({self.college_id})"


class User(AbstractUser):
    ROLE_CHOICES = [
        ('super_admin', 'Super Admin'),
        ('admin', 'Admin'),
        ('inst_admin', 'Institutional Admin'),
        ('candidate', 'Candidate'),
    ]
    STATUS_CHOICES = [('pending', 'Pending Approval'), ('confirmed', 'Confirmed')]
    USER_TYPE_CHOICES = [('standalone', 'Standalone'), ('institutional', 'Institutional')]
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
        ('prefer_not_to_say', 'Prefer not to say'),
    ]

    role = models.CharField(max_length=15, choices=ROLE_CHOICES, default='candidate')
    user_type = models.CharField(max_length=15, choices=USER_TYPE_CHOICES, default='standalone')
    gender = models.CharField(max_length=20, choices=GENDER_CHOICES, blank=True, default='')
    institution = models.ForeignKey(
        Institution,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='users',
    )
    department = models.CharField(max_length=100, blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed')
    is_email_verified = models.BooleanField(default=False)
    display_name = models.CharField(max_length=100, blank=True)
    session_key = models.CharField(max_length=100, blank=True, null=True)
    total_exams_taken = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def is_super_admin(self):
        return self.role in ('super_admin', 'admin') or self.is_superuser

    def is_inst_admin(self):
        return self.role == 'inst_admin' and self.institution_id is not None

    def is_admin_user(self):
        return self.is_super_admin()

    def is_any_admin(self):
        return self.is_super_admin() or self.is_inst_admin()

    @classmethod
    def cleanup_expired_pending_users(cls):
        """Automatically delete pending sign-up requests created > 24 hours ago."""
        cutoff = timezone.now() - timedelta(hours=24)
        cls.objects.filter(status='pending', created_at__lte=cutoff).delete()


class DailyStreak(models.Model):
    """Tracks the daily exam streak for each candidate."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='streak')
    current_streak = models.IntegerField(default=0)
    longest_streak = models.IntegerField(default=0)
    last_exam_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} — streak: {self.current_streak}"


class EmailOTP(models.Model):
    """Stores hashed 6-digit OTPs for email verification during registration."""
    email = models.EmailField(db_index=True)
    otp_hash = models.CharField(max_length=128)
    attempts = models.IntegerField(default=0)
    is_used = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"OTP for {self.email} (used={self.is_used})"
