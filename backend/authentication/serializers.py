import uuid
from django.contrib.auth import authenticate
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Institution, User


class InstitutionSerializer(serializers.ModelSerializer):
    student_count = serializers.SerializerMethodField()
    pending_count = serializers.SerializerMethodField()

    class Meta:
        model = Institution
        fields = ['id', 'name', 'college_id', 'departments', 'is_active', 'created_at', 'student_count', 'pending_count']

    def get_student_count(self, obj):
        return obj.users.filter(role='candidate', status='confirmed').count()

    def get_pending_count(self, obj):
        return obj.users.filter(role='candidate', status='pending').count()


class UserSerializer(serializers.ModelSerializer):
    created_at = serializers.DateTimeField(read_only=True)
    college_id = serializers.SerializerMethodField()
    institution_name = serializers.SerializerMethodField()
    total_exams_taken = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'display_name', 'role', 'user_type',
            'gender', 'email', 'status', 'is_email_verified', 'department',
            'college_id', 'institution_name', 'total_exams_taken', 'created_at',
        ]

    def get_college_id(self, obj):
        return obj.institution.college_id if obj.institution else None

    def get_institution_name(self, obj):
        return obj.institution.name if obj.institution else None

    def get_total_exams_taken(self, obj):
        return obj.examattempt_set.filter(status='completed').count()


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        username = data.get('username')
        password = data.get('password')

        if not (username and password):
            raise serializers.ValidationError('Must include "username" and "password".')

        # Enforce case-sensitive username match
        user_obj = User.objects.filter(username=username).first()
        if not user_obj:
            raise serializers.ValidationError('Invalid credentials')

        user = authenticate(request=self.context.get('request'), username=username, password=password)
        if not user:
            raise serializers.ValidationError('Invalid credentials')

        if user.status == 'pending':
            if user.role == 'inst_admin':
                raise serializers.ValidationError('Your institution registration is pending Super Admin approval.')
            if not user.is_email_verified and user.role == 'candidate':
                raise serializers.ValidationError('Please verify your email address with the 6-digit OTP first.')
            raise serializers.ValidationError('Your registration request is pending admin confirmation (valid for 24h).')

        if user.institution and not user.institution.is_active:
            raise serializers.ValidationError('Your institution account is currently inactive. Contact support.')

        session_key = uuid.uuid4().hex
        user.session_key = session_key
        user.save(update_fields=['session_key'])

        refresh = RefreshToken.for_user(user)

        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'session_key': session_key,
            'user': UserSerializer(user).data
        }
