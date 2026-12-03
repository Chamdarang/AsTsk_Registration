from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Application, ApplicationStatusHistory, Course


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = [
            "id",
            "title",
            "subtitle",
            "description",
            "curriculum",
            "thumbnail_url",
            "is_active",
            "created_at",
        ]


class ApplicationStatusHistorySerializer(serializers.ModelSerializer):
    previous_status_display = serializers.SerializerMethodField()
    new_status_display = serializers.CharField(source="get_new_status_display", read_only=True)
    changed_by_username = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationStatusHistory
        fields = [
            "id",
            "previous_status",
            "previous_status_display",
            "new_status",
            "new_status_display",
            "changed_by_username",
            "note",
            "created_at",
        ]

    def get_previous_status_display(self, obj: ApplicationStatusHistory) -> str:
        if not obj.previous_status:
            return ""
        return obj.get_previous_status_display()

    def get_changed_by_username(self, obj: ApplicationStatusHistory) -> str:
        if obj.changed_by is None:
            return "시스템"
        return obj.changed_by.username


class ApplicationCreateSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "receipt_number",
            "course",
            "course_title",
            "applicant_name",
            "email",
            "address",
            "preferred_contact_date",
            "status",
            "status_display",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "receipt_number",
            "course_title",
            "status",
            "status_display",
            "created_at",
        ]

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_preferred_contact_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("연락 가능 날짜는 오늘 이후로 선택해주세요.")
        return value

    def validate(self, attrs):
        course = attrs.get("course")
        email = attrs.get("email")
        if course is not None and email:
            exists = (
                Application.objects.filter(course=course, email=email)
                .exclude(status=Application.STATUS_CANCELED)
                .exists()
            )
            if exists:
                raise serializers.ValidationError("이미 해당 교육 과정에 신청된 이메일입니다.")
        return attrs


class ApplicationListSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "receipt_number",
            "course",
            "course_title",
            "applicant_name",
            "email",
            "address",
            "preferred_contact_date",
            "status",
            "status_display",
            "admin_memo",
            "is_reminder_sent",
            "reminder_sent_at",
            "created_at",
            "updated_at",
        ]


class ApplicationDetailSerializer(ApplicationListSerializer):
    status_histories = serializers.SerializerMethodField()

    class Meta(ApplicationListSerializer.Meta):
        fields = ApplicationListSerializer.Meta.fields + ["status_histories"]

    @extend_schema_field(ApplicationStatusHistorySerializer(many=True))
    def get_status_histories(self, obj: Application):
        histories = obj.status_histories.all().order_by("-created_at", "-id")
        return ApplicationStatusHistorySerializer(histories, many=True).data


class ApplicationUpdateSerializer(serializers.ModelSerializer):
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, write_only=True)

    class Meta:
        model = Application
        fields = [
            "applicant_name",
            "email",
            "address",
            "preferred_contact_date",
            "status",
            "admin_memo",
            "note",
        ]

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class ApplicationLookupSerializer(serializers.Serializer):
    receipt_number = serializers.CharField(max_length=20)
    email = serializers.EmailField()

    def validate_receipt_number(self, value: str) -> str:
        return value.strip().upper()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class ApplicationLookupResponseSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "receipt_number",
            "course_title",
            "applicant_name",
            "preferred_contact_date",
            "status",
            "status_display",
            "created_at",
        ]
