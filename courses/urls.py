from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    CourseViewSet, 
    EnrollmentViewSet,
    CourseStatsView,
    EnrollmentStatsView,
    UserRegisterView,
    CurrentUserView,
    UserCoursesView,
    DemoDataView
)

router = DefaultRouter()
router.register(r'courses', CourseViewSet, basename='course')
course_enrollment_patterns = [
    path('<int:course_id>/enrollments/', 
         EnrollmentViewSet.as_view({'get': 'list', 'post': 'create'}), 
         name='course-enrollments-list'),
    path('<int:course_id>/enrollments/<int:pk>/', 
         EnrollmentViewSet.as_view({
             'get': 'retrieve', 
             'put': 'update', 
             'patch': 'partial_update', 
             'delete': 'destroy'
         }), 
         name='course-enrollment-detail'),
]

urlpatterns = [
    path('', include(router.urls)),
    path('courses/', include(course_enrollment_patterns)),
    path('auth/register/', UserRegisterView.as_view(), name='register'),
    path('auth/token/', obtain_auth_token, name='api_token_auth'),
    path('auth/jwt/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/jwt/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/user/', CurrentUserView.as_view(), name='current-user'),
    path('user/courses/', UserCoursesView.as_view(), name='user-courses'),
    path('stats/courses/', CourseStatsView.as_view(), name='course-stats'),
    path('stats/enrollments/', EnrollmentStatsView.as_view(), name='enrollment-stats'),
    path('demo/create-data/', DemoDataView.as_view(), name='create-demo-data'),
]