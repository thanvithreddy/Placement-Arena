from django.urls import path
from .views import (
    LoginView,
    SignUpView,
    VerifyOTPView,
    ResendOTPView,
    GoogleConfigView,
    GoogleAuthView,
    InstitutionRegisterView,
    InstitutionLookupView,
    LogoutView,
    MeView,
    TokenRefreshView,
    StreakView,
)

urlpatterns = [
    path('login/', LoginView.as_view(), name='login'),
    path('signup/', SignUpView.as_view(), name='signup'),
    path('verify-otp/', VerifyOTPView.as_view(), name='verify_otp'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend_otp'),
    path('google-config/', GoogleConfigView.as_view(), name='google_config'),
    path('google/', GoogleAuthView.as_view(), name='google_auth'),
    path('register-institution/', InstitutionRegisterView.as_view(), name='register_institution'),
    path('institution/<str:college_id>/', InstitutionLookupView.as_view(), name='institution_lookup'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', MeView.as_view(), name='me'),
    path('streak/', StreakView.as_view(), name='streak'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]
