from django.contrib import admin
from .models import Course, Enrollment

@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ['title', 'level', 'owner', 'created_at']
    list_filter = ['level', 'created_at']
    search_fields = ['title', 'description']
    readonly_fields = ['created_at']

@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student', 'course', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['student__username', 'course__title']
    readonly_fields = ['created_at']