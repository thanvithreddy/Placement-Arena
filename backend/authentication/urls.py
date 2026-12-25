from django.urls import path
from .views import (
    LoginView,
    SignUpView,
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
    path('register-institution/', InstitutionRegisterView.as_view(), name='register_institution'),
    path('institution/<str:college_id>/', InstitutionLookupView.as_view(), name='institution_lookup'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', MeView.as_view(), name='me'),
    path('streak/', StreakView.as_view(), name='streak'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]
