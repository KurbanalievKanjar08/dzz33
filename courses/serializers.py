from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Course, Enrollment


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email']


class UserRegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)
    password2 = serializers.CharField(write_only=True, required=True)
    
    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'password2']
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "Passwords don't match"})
        return attrs
    
    def create(self, validated_data):
        user = User.objects.create(
            username=validated_data['username'],
            email=validated_data.get('email', '')
        )
        user.set_password(validated_data['password'])
        user.save()
        return user


class CourseSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    enrollments_count = serializers.IntegerField(read_only=True)
    
    class Meta:
        model = Course
        fields = ['id', 'title', 'description', 'level', 'owner', 
                 'created_at', 'enrollments_count']
        read_only_fields = ['owner', 'created_at', 'enrollments_count']


class EnrollmentSerializer(serializers.ModelSerializer):
    student = UserSerializer(read_only=True)
    course_title = serializers.CharField(source='course.title', read_only=True)
    
    class Meta:
        model = Enrollment
        fields = ['id', 'course', 'student', 'course_title', 
                 'status', 'created_at']
        read_only_fields = ['student', 'created_at', 'course_title']
    
    def validate(self, data):
        request = self.context.get('request')
        course = data.get('course') or (self.instance.course if self.instance else None)
        
        if request and course:
            if Enrollment.objects.filter(
                course=course,
                student=request.user
            ).exists() and not self.instance:
                raise serializers.ValidationError({
                    'detail': 'You are already enrolled in this course.'
                })
        
        return data