from rest_framework import viewsets, status, generics, permissions, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, NotFound
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.core.cache import cache
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.models import User

from .models import Course, Enrollment
from .serializers import (
    CourseSerializer, 
    EnrollmentSerializer, 
    UserSerializer, 
    UserRegisterSerializer
)
from .filters import CourseFilter, EnrollmentFilter

class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.owner == request.user or request.user.is_staff


class IsEnrollmentOwnerOrCourseOwner(permissions.BasePermission):

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if obj.student == request.user:
            return True
        if obj.course.owner == request.user:
            return True
        return request.user.is_staff

class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.all()
    serializer_class = CourseSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter, filters.SearchFilter]
    filterset_class = CourseFilter
    ordering_fields = ['created_at', 'title', 'level']
    ordering = ['-created_at']
    search_fields = ['title', 'description']
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    
    def get_queryset(self):
        queryset = Course.objects.all().select_related('owner')
        queryset = queryset.annotate(enrollments_count=Count('enrollments'))
        
        if self.action == 'list':
            queryset = self.filter_queryset(queryset)
        
        return queryset
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
    
    @method_decorator(cache_page(60))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)
    
    @action(detail=False, methods=['get'])
    def popular(self, request):
        popular_courses = Course.objects.annotate(
            enrollments_count=Count('enrollments')
        ).order_by('-enrollments_count')[:5]
        
        serializer = self.get_serializer(popular_courses, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        course = self.get_object()
        enrollments_count = course.enrollments.count()
        
        data = {
            'id': course.id,
            'title': course.title,
            'level': course.level,
            'enrollments_count': enrollments_count,
        }
        return Response(data)
    
    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.enrollments_count = instance.enrollments.count()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)


class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_class = EnrollmentFilter
    permission_classes = [permissions.IsAuthenticated, IsEnrollmentOwnerOrCourseOwner]
    
    def get_queryset(self):
        course_id = self.kwargs.get('course_id')
        if not course_id:
            raise ValidationError({"detail": "Course ID is required"})
        
        return Enrollment.objects.filter(
            course_id=course_id
        ).select_related('student', 'course', 'course__owner')
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['request'] = self.request
        return context
    
    def perform_create(self, serializer):
        course_id = self.kwargs.get('course_id')
        
        try:
            course = Course.objects.get(id=course_id)
        except Course.DoesNotExist:
            raise NotFound({"detail": "Course not found"})
        
        if course.owner == self.request.user:
            raise ValidationError({
                "detail": "You cannot enroll in your own course."
            })
        
        if Enrollment.objects.filter(course=course, student=self.request.user).exists():
            raise ValidationError({
                "detail": "You are already enrolled in this course."
            })
        
        serializer.save(course=course, student=self.request.user)
    
    @action(detail=True, methods=['patch'])
    def update_status(self, request, course_id=None, pk=None):
        enrollment = self.get_object()
        
        if (enrollment.student != request.user and 
            enrollment.course.owner != request.user and 
            not request.user.is_staff):
            return Response(
                {"detail": "You do not have permission to update this enrollment."},
                status=status.HTTP_403_FORBIDDEN
            )
        
        status_value = request.data.get('status')
        if not status_value:
            return Response(
                {"status": ["This field is required."]},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        valid_statuses = [choice[0] for choice in Enrollment.STATUS_CHOICES]
        if status_value not in valid_statuses:
            return Response(
                {"status": [f"Must be one of: {', '.join(valid_statuses)}"]},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        enrollment.status = status_value
        enrollment.save()
        
        serializer = self.get_serializer(enrollment)
        return Response(serializer.data)
    
class CourseStatsView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        total_courses = Course.objects.count()
        
        level_stats = Course.objects.values('level').annotate(
            count=Count('id')
        ).order_by('-count')
        
        active_enrollments = Enrollment.objects.filter(
            status='active'
        ).count()
        
        week_ago = timezone.now() - timedelta(days=7)
        recent_courses = Course.objects.filter(
            created_at__gte=week_ago
        ).count()
        
        avg_enrollments = Course.objects.annotate(
            enroll_count=Count('enrollments')
        ).aggregate(avg=Count('enrollments') / Count('id'))
        
        return Response({
            'total_courses': total_courses,
            'level_distribution': list(level_stats),
            'active_enrollments': active_enrollments,
            'recent_courses_last_7_days': recent_courses,
            'average_enrollments_per_course': round(avg_enrollments['avg'] or 0, 2),
            'timestamp': timezone.now().isoformat(),
        })


class EnrollmentStatsView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        status_stats = Enrollment.objects.values('status').annotate(
            count=Count('id')
        ).order_by('-count')
        
        popular_courses = Course.objects.annotate(
            enrollment_count=Count('enrollments')
        ).order_by('-enrollment_count')[:5].values(
            'id', 'title', 'level', 'enrollment_count'
        )
        
        recent_enrollments = Enrollment.objects.select_related(
            'student', 'course'
        ).order_by('-created_at')[:10].values(
            'id',
            'student__username',
            'course__title',
            'course__level',
            'status',
            'created_at'
        )
        
        week_ago = timezone.now() - timedelta(days=7)
        enrollments_by_day = Enrollment.objects.filter(
            created_at__gte=week_ago
        ).extra(
            {'date': "date(created_at)"}
        ).values('date').annotate(
            count=Count('id')
        ).order_by('date')
        
        return Response({
            'status_distribution': list(status_stats),
            'top_5_popular_courses': list(popular_courses),
            'recent_enrollments': list(recent_enrollments),
            'enrollments_by_day_last_7_days': list(enrollments_by_day),
            'total_enrollments': Enrollment.objects.count(),
            'timestamp': timezone.now().isoformat(),
        })


class UserRegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = [permissions.AllowAny]
    serializer_class = UserRegisterSerializer
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        
        from rest_framework.authtoken.models import Token
        token, created = Token.objects.get_or_create(user=user)
        
        headers = self.get_success_headers(serializer.data)
        return Response({
            'user': UserSerializer(user).data,
            'token': token.key,
            'message': 'User registered successfully'
        }, status=status.HTTP_201_CREATED, headers=headers)


class CurrentUserView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_object(self):
        return self.request.user
    
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        
        if 'password' in request.data:
            instance.set_password(request.data['password'])
            instance.save()
        
        self.perform_update(serializer)
        
        return Response(serializer.data)


class UserCoursesView(generics.ListAPIView):
    serializer_class = CourseSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = CourseFilter
    ordering_fields = ['created_at', 'title']
    
    def get_queryset(self):
        user = self.request.user
        course_type = self.request.query_params.get('type', 'owned')
        
        if course_type == 'owned':
            queryset = Course.objects.filter(owner=user)
        elif course_type == 'enrolled':
            course_ids = Enrollment.objects.filter(
                student=user
            ).values_list('course_id', flat=True)
            queryset = Course.objects.filter(id__in=course_ids)
        else:
            owned_courses = Course.objects.filter(owner=user)
            enrolled_course_ids = Enrollment.objects.filter(
                student=user
            ).values_list('course_id', flat=True)
            enrolled_courses = Course.objects.filter(id__in=enrolled_course_ids)
            queryset = (owned_courses | enrolled_courses).distinct()
        
        return queryset.select_related('owner').annotate(
            enrollments_count=Count('enrollments')
        )


class DemoDataView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        if not settings.DEBUG:
            return Response(
                {'error': 'Этот эндпоинт работает только в DEBUG режиме'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from django.contrib.auth.models import User
        import random
        
        demo_users = []
        for i in range(5):
            user, created = User.objects.get_or_create(
                username=f'demo_user_{i}',
                defaults={
                    'email': f'demo{i}@example.com',
                    'password': 'demo123'
                }
            )
            if created:
                user.set_password('demo123')
                user.save()
            demo_users.append(user)
        
        levels = ['beginner', 'intermediate', 'advanced', 'all']
        demo_courses = []
        
        for i in range(10):
            course = Course.objects.create(
                title=f'Демо курс {i+1}',
                description=f'Это описание {i+1}-го демо курса',
                level=random.choice(levels),
                owner=request.user if request.user.is_authenticated else demo_users[0]
            )
            demo_courses.append(course)
        
        statuses = ['active', 'completed', 'dropped']
        enrollments_created = 0
        
        for course in demo_courses:
            for user in demo_users[:3]:
                _, created = Enrollment.objects.get_or_create(
                    course=course,
                    student=user,
                    defaults={
                        'status': random.choice(statuses)
                    }
                )
                if created:
                    enrollments_created += 1
        
        return Response({
            'message': 'Демо-данные успешно созданы',
            'users_created': len(demo_users),
            'courses_created': len(demo_courses),
            'enrollments_created': enrollments_created,
        })

from django.http import JsonResponse
from rest_framework.views import exception_handler

def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    
    if response is not None:
        response.data = {
            'error': response.data.get('detail', 'An error occurred'),
            'detail': response.data,
            'status_code': response.status_code,
        }
    
    return response


def custom_404_handler(request, exception):
    return JsonResponse({
        'error': 'Not Found',
        'message': 'The requested resource was not found',
        'status_code': 404,
        'documentation_url': '/swagger/',
        'available_endpoints': {
            'courses': '/api/courses/',
            'authentication': '/api/auth/',
            'documentation': '/swagger/',
        }
    }, status=404)


def custom_500_handler(request):
    return JsonResponse({
        'error': 'Internal Server Error',
        'message': 'An internal server error occurred',
        'status_code': 500,
        'support_email': 'support@coursesapi.com',
        'timestamp': timezone.now().isoformat(),
    }, status=500)