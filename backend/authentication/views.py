from datetime import date
import re
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from .models import DailyStreak, Institution, User
from .serializers import InstitutionSerializer, LoginSerializer, UserSerializer


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        User.cleanup_expired_pending_users()
        serializer = LoginSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            return Response(serializer.validated_data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SignUpView(APIView):
    """
    Register a candidate (standalone or institutional).
    Requires: email (unique), username (case-sensitive), password, name/display_name, gender.
    If user_type == 'institutional', requires valid 6-digit college_id.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        User.cleanup_expired_pending_users()
        username = (request.data.get('username') or '').strip()
        password = (request.data.get('password') or '').strip()
        email = (request.data.get('email') or '').strip().lower()
        display_name = (request.data.get('name') or request.data.get('display_name') or '').strip()
        gender = (request.data.get('gender') or '').strip().lower()
        user_type = (request.data.get('user_type') or 'standalone').strip().lower()
        college_id = (request.data.get('college_id') or '').strip()
        department = (request.data.get('department') or '').strip()

        if not username or not password or not email or not display_name:
            return Response(
                {'error': 'Name, username, email, and password are all required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(password) < 6:
            return Response(
                {'error': 'Password must be at least 6 characters.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_email(email)
        except DjangoValidationError:
            return Response({'error': 'Please enter a valid email address.'}, status=status.HTTP_400_BAD_REQUEST)

        valid_genders = {g[0] for g in User.GENDER_CHOICES}
        if gender not in valid_genders:
            return Response(
                {'error': 'Please select a valid gender.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(username=username).exists():
            return Response(
                {'error': f'Username "{username}" is already taken (usernames are case-sensitive).'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(email__iexact=email).exists():
            return Response(
                {'error': 'An account with this email already exists.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        institution = None
        if user_type == 'institutional' or college_id:
            user_type = 'institutional'
            if not re.fullmatch(r'\d{6}', college_id):
                return Response(
                    {'error': 'A valid 6-digit College ID is required for institutional registration.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            institution = Institution.objects.filter(college_id=college_id, is_active=True).first()
            if not institution:
                return Response(
                    {'error': f'No active institution found with College ID "{college_id}".'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if institution.departments and department and department not in institution.departments:
                return Response(
                    {'error': f'Department "{department}" is not listed under {institution.name}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            user_type = 'standalone'
            department = ''

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            display_name=display_name,
            gender=gender,
            role='candidate',
            user_type=user_type,
            institution=institution,
            department=department,
            status='pending',
        )

        scope_note = (
            f'Your Institutional Admin ({institution.name}, ID: {institution.college_id}) or Super Admin'
            if institution else 'a Super Admin'
        )
        return Response({
            'message': f'Registration submitted! {scope_note} must confirm your account within 24 hours.',
            'user': UserSerializer(user).data,
            'registration_type': user_type,
            'college_id': institution.college_id if institution else None,
            'institution_name': institution.name if institution else None,
        }, status=status.HTTP_201_CREATED)


class InstitutionRegisterView(APIView):
    """
    POST /api/auth/register-institution/
    Registers a new Institution + its Institutional Admin account and generates a unique 6-digit college_id.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        inst_name = (request.data.get('institution_name') or '').strip()
        raw_depts = request.data.get('departments', [])
        admin_name = (request.data.get('admin_name') or '').strip()
        admin_username = (request.data.get('admin_username') or '').strip()
        admin_email = (request.data.get('admin_email') or '').strip().lower()
        admin_password = (request.data.get('admin_password') or '').strip()

        if isinstance(raw_depts, str):
            departments = [d.strip() for d in raw_depts.split(',') if d.strip()]
        elif isinstance(raw_depts, list):
            departments = [str(d).strip() for d in raw_depts if str(d).strip()]
        else:
            departments = []

        if not inst_name or not departments:
            return Response(
                {'error': 'Institution name and at least one department are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not admin_name or not admin_username or not admin_email or not admin_password:
            return Response(
                {'error': 'Institutional Admin name, username, email, and password are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(admin_password) < 6:
            return Response(
                {'error': 'Admin password must be at least 6 characters.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_email(admin_email)
        except DjangoValidationError:
            return Response({'error': 'Please enter a valid admin email address.'}, status=status.HTTP_400_BAD_REQUEST)

        if User.objects.filter(username=admin_username).exists():
            return Response(
                {'error': f'Username "{admin_username}" is already taken (case-sensitive).'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(email__iexact=admin_email).exists():
            return Response(
                {'error': 'An account with this admin email already exists.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            college_id = Institution.generate_unique_college_id()
            institution = Institution.objects.create(
                name=inst_name,
                college_id=college_id,
                departments=departments,
                is_active=True,
            )
            admin_user = User.objects.create_user(
                username=admin_username,
                password=admin_password,
                email=admin_email,
                display_name=admin_name,
                role='inst_admin',
                user_type='institutional',
                institution=institution,
                status='confirmed',
            )

        return Response({
            'message': f'Institution "{institution.name}" registered successfully! Share your 6-digit College ID ({college_id}) with students.',
            'college_id': college_id,
            'institution': InstitutionSerializer(institution).data,
            'admin': UserSerializer(admin_user).data,
        }, status=status.HTTP_201_CREATED)


class InstitutionLookupView(APIView):
    """GET /api/auth/institution/<college_id>/ — Public lookup for student signup form."""
    permission_classes = [AllowAny]

    def get(self, request, college_id):
        if not re.fullmatch(r'\d{6}', str(college_id)):
            return Response({'error': 'College ID must be 6 digits.'}, status=status.HTTP_400_BAD_REQUEST)
        inst = Institution.objects.filter(college_id=college_id, is_active=True).first()
        if not inst:
            return Response({'error': 'Institution not found or inactive.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            'name': inst.name,
            'college_id': inst.college_id,
            'departments': inst.departments,
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        return Response({'message': 'Logged out successfully'}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        provided_key = request.META.get('HTTP_X_SESSION_KEY')
        if request.user.session_key and provided_key and provided_key != request.user.session_key:
            return Response(
                {'error': 'duplicate_login', 'message': 'Duplicate login detected from another device/session.'},
                status=status.HTTP_409_CONFLICT,
            )

        serializer = UserSerializer(request.user)
        data = serializer.data
        streak_obj = DailyStreak.objects.filter(user=request.user).first()
        data['current_streak'] = streak_obj.current_streak if streak_obj else 0
        data['longest_streak'] = streak_obj.longest_streak if streak_obj else 0
        data['last_exam_date'] = str(streak_obj.last_exam_date) if streak_obj and streak_obj.last_exam_date else None
        return Response(data)


class StreakView(APIView):
    """GET /api/auth/streak/ — Returns the current user's daily exam streak."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        streak_obj, _ = DailyStreak.objects.get_or_create(user=request.user)
        today = date.today()
        return Response({
            'current_streak': streak_obj.current_streak,
            'longest_streak': streak_obj.longest_streak,
            'last_exam_date': str(streak_obj.last_exam_date) if streak_obj.last_exam_date else None,
            'is_active_today': streak_obj.last_exam_date == today,
        })


class AdminUserListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        User.cleanup_expired_pending_users()
        if request.user.is_super_admin():
            users = User.objects.select_related('institution').all().order_by('-created_at')
        else:
            users = User.objects.select_related('institution').filter(
                institution=request.user.institution,
                role='candidate',
            ).order_by('-created_at')
        return Response(UserSerializer(users, many=True).data)

    def post(self, request):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)

        username = (request.data.get('username') or '').strip()
        password = (request.data.get('password') or '').strip()
        display_name = (request.data.get('display_name') or '').strip() or username
        role = request.data.get('role', 'candidate')
        email = (request.data.get('email') or '').strip().lower()
        gender = (request.data.get('gender') or '').strip().lower()
        department = (request.data.get('department') or '').strip()
        college_id = (request.data.get('college_id') or '').strip()

        if not username or not password:
            return Response({'error': 'Username and password are required'}, status=status.HTTP_400_BAD_REQUEST)

        if User.objects.filter(username=username).exists():
            return Response({'error': f'User "{username}" already exists (case-sensitive).'}, status=status.HTTP_400_BAD_REQUEST)

        if email and User.objects.filter(email__iexact=email).exists():
            return Response({'error': 'Email already in use.'}, status=status.HTTP_400_BAD_REQUEST)

        institution = None
        user_type = 'standalone'
        if request.user.is_inst_admin():
            role = 'candidate'
            institution = request.user.institution
            user_type = 'institutional'
        elif college_id:
            institution = Institution.objects.filter(college_id=college_id).first()
            if not institution:
                return Response({'error': f'Institution with College ID "{college_id}" not found.'}, status=status.HTTP_404_NOT_FOUND)
            user_type = 'institutional'

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            display_name=display_name,
            gender=gender,
            role=role,
            user_type=user_type,
            institution=institution,
            department=department,
            status='confirmed',
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class AdminConfirmUserView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        try:
            user = User.objects.get(id=id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        if request.user.is_inst_admin() and user.institution_id != request.user.institution_id:
            return Response({'error': 'You can only confirm students from your own institution.'}, status=status.HTTP_403_FORBIDDEN)

        user.status = 'confirmed'
        user.save()
        return Response({'message': f'User "{user.username}" has been confirmed successfully.', 'user': UserSerializer(user).data})


class AdminUserDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, id):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)

        if request.user.id == id:
            return Response({'error': 'You cannot delete your own account while logged in'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(id=id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        if request.user.is_inst_admin():
            if user.institution_id != request.user.institution_id or user.role != 'candidate':
                return Response({'error': 'You can only manage students from your own institution.'}, status=status.HTTP_403_FORBIDDEN)

        user.delete()
        return Response({'message': f'User "{user.username}" deleted successfully'})


class AdminInstitutionListView(APIView):
    """Super Admin: list all institutions or create one. Inst Admin: view own institution."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_any_admin():
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        if request.user.is_super_admin():
            insts = Institution.objects.all().order_by('-created_at')
            return Response(InstitutionSerializer(insts, many=True).data)
        return Response(InstitutionSerializer([request.user.institution], many=True).data)


class AdminInstitutionDetailView(APIView):
    """Super Admin: toggle active or delete an institution."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, id):
        if not request.user.is_super_admin():
            return Response({'error': 'Super Admin access required'}, status=status.HTTP_403_FORBIDDEN)
        try:
            inst = Institution.objects.get(id=id)
        except Institution.DoesNotExist:
            return Response({'error': 'Institution not found'}, status=status.HTTP_404_NOT_FOUND)
        if 'is_active' in request.data:
            inst.is_active = bool(request.data['is_active'])
        if 'departments' in request.data and isinstance(request.data['departments'], list):
            inst.departments = request.data['departments']
        inst.save()
        return Response(InstitutionSerializer(inst).data)

    def delete(self, request, id):
        if not request.user.is_super_admin():
            return Response({'error': 'Super Admin access required'}, status=status.HTTP_403_FORBIDDEN)
        try:
            inst = Institution.objects.get(id=id)
            inst.delete()
            return Response({'message': 'Institution deleted successfully'})
        except Institution.DoesNotExist:
            return Response({'error': 'Institution not found'}, status=status.HTTP_404_NOT_FOUND)
