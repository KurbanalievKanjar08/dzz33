import django_filters
from django.db.models import Q
from .models import Course, Enrollment


class CourseFilter(django_filters.FilterSet):
    level = django_filters.CharFilter(field_name='level')
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    search = django_filters.CharFilter(method='filter_search')
    
    class Meta:
        model = Course
        fields = ['level']
    
    def filter_search(self, queryset, name, value):
        return queryset.filter(
            Q(title__icontains=value) |
            Q(description__icontains=value)
        )


class EnrollmentFilter(django_filters.FilterSet):
    status = django_filters.CharFilter(field_name='status')
    
    class Meta:
        model = Enrollment
        fields = ['status']