import csv
import io
import logging

from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import Application, ApplicationStatusHistory, Course
from .serializers import (
    ApplicationCreateSerializer,
    ApplicationDetailSerializer,
    ApplicationListSerializer,
    ApplicationLookupResponseSerializer,
    ApplicationLookupSerializer,
    ApplicationUpdateSerializer,
    CourseSerializer,
)
from .services.mail_service import (
    send_application_confirmation,
    send_due_contact_reminders,
)
from .services.sheets_service import (
    EXPORT_HEADERS,
    GoogleSheetsAPIError,
    GoogleSheetsConfigError,
    export_applications_to_sheets,
    format_application_export_row,
)

logger = logging.getLogger("applications")


@ensure_csrf_cookie
def landing_view(request):
    courses = Course.objects.filter(is_active=True).order_by("id")
    courses_data = [
        {
            "id": course.id,
            "title": course.title,
            "subtitle": course.subtitle,
            "description": course.description,
            "curriculum": course.curriculum or [],
            "thumbnail_url": course.thumbnail_url,
        }
        for course in courses
    ]
    context = {
        "courses": courses,
        "courses_data": courses_data,
        "today": timezone.localdate().isoformat(),
    }
    return render(request, "applications/landing.html", context)


@staff_member_required(login_url="/admin/login/")
@ensure_csrf_cookie
def manage_view(request):
    context = {
        "total_count": Application.objects.count(),
        "received_count": Application.objects.filter(status=Application.STATUS_RECEIVED).count(),
        "in_review_count": Application.objects.filter(status=Application.STATUS_IN_REVIEW).count(),
        "completed_count": Application.objects.filter(status=Application.STATUS_COMPLETED).count(),
    }
    return render(request, "applications/manage.html", context)


class HealthCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        responses={
            200: {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "example": "ok"},
                    "database": {"type": "string", "example": "connected"},
                },
            },
            503: {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "example": "error"},
                    "database": {"type": "string", "example": "disconnected"},
                },
            },
        }
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            return Response(
                {"status": "ok", "database": "connected"},
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            logger.error("Health check failed: %s", exc)
            return Response(
                {"status": "error", "database": "disconnected"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class CourseViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Course.objects.filter(is_active=True).order_by("id")
    serializer_class = CourseSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class ApplicationViewSet(viewsets.ModelViewSet):
    queryset = Application.objects.select_related("course").prefetch_related(
        "status_histories__changed_by"
    )
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in ("create", "lookup"):
            return [AllowAny()]
        return [IsAdminUser()]

    def get_throttles(self):
        if self.action in ("create", "lookup"):
            return [AnonRateThrottle()]
        return []

    def get_serializer_class(self):
        if self.action == "create":
            return ApplicationCreateSerializer
        if self.action == "retrieve":
            return ApplicationDetailSerializer
        if self.action == "partial_update":
            return ApplicationUpdateSerializer
        if self.action == "lookup":
            return ApplicationLookupSerializer
        return ApplicationListSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action in ("list", "export_csv", "export_sheets"):
            status_param = self.request.query_params.get("status", "").strip()
            search_param = self.request.query_params.get("search", "").strip()
            if status_param:
                queryset = queryset.filter(status=status_param)
            if search_param:
                queryset = queryset.filter(
                    Q(applicant_name__icontains=search_param)
                    | Q(email__icontains=search_param)
                    | Q(receipt_number__icontains=search_param)
                )
        return queryset

    @extend_schema(
        parameters=[
            OpenApiParameter(name="status", description="신청 상태 필터", required=False, type=str),
            OpenApiParameter(
                name="search",
                description="신청자명/이메일/접수번호 검색",
                required=False,
                type=str,
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            ApplicationStatusHistory.objects.create(
                application=instance,
                previous_status="",
                new_status=instance.status,
                changed_by=None,
                note="신규 신청 접수",
            )
        logger.info(
            "[APP_CREATED] receipt=%s course_id=%s email=%s",
            instance.receipt_number,
            instance.course_id,
            instance.email,
        )
        send_application_confirmation(instance)
        return instance

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            self.perform_create(serializer)
        except IntegrityError as exc:
            if "unique_active_application_per_course_email" in str(exc):
                return Response(
                    {"detail": "이미 해당 교육 과정에 신청된 이메일입니다."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()

        try:
            with transaction.atomic():
                locked_instance = Application.objects.select_for_update().get(pk=instance.pk)
                previous_status = locked_instance.status
                serializer = self.get_serializer(locked_instance, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                note = serializer.validated_data.pop("note", "")

                changed_fields = []
                for field, value in serializer.validated_data.items():
                    if getattr(locked_instance, field) != value:
                        setattr(locked_instance, field, value)
                        changed_fields.append(field)

                if changed_fields:
                    locked_instance.save(update_fields=changed_fields + ["updated_at"])

                if locked_instance.status != previous_status:
                    ApplicationStatusHistory.objects.create(
                        application=locked_instance,
                        previous_status=previous_status,
                        new_status=locked_instance.status,
                        changed_by=request.user,
                        note=note or "관리자 상태 변경",
                    )
                    logger.info(
                        "[STATUS_CHANGED] receipt=%s %s->%s by=%s",
                        locked_instance.receipt_number,
                        previous_status,
                        locked_instance.status,
                        request.user.username,
                    )
        except IntegrityError as exc:
            if "unique_active_application_per_course_email" in str(exc):
                return Response(
                    {"detail": "동일 과정에 이미 활성 신청이 존재합니다."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        updated_instance = self.get_queryset().get(pk=locked_instance.pk)
        return Response(
            ApplicationDetailSerializer(updated_instance).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=ApplicationLookupSerializer,
        responses={200: ApplicationLookupResponseSerializer},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="lookup",
        permission_classes=[AllowAny],
        throttle_classes=[AnonRateThrottle],
    )
    def lookup(self, request):
        serializer = ApplicationLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        receipt_number = serializer.validated_data["receipt_number"]
        email = serializer.validated_data["email"]

        application = (
            Application.objects.select_related("course")
            .filter(receipt_number__iexact=receipt_number, email=email)
            .first()
        )
        if application is None:
            return Response(
                {"detail": "일치하는 신청 내역을 찾을 수 없습니다."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            ApplicationLookupResponseSerializer(application).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=None,
        responses={
            200: {
                "type": "object",
                "properties": {
                    "sent_count": {"type": "integer", "example": 2},
                    "failed_count": {"type": "integer", "example": 0},
                },
            }
        },
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="send-reminders",
        permission_classes=[IsAdminUser],
    )
    def send_reminders(self, request):
        result = send_due_contact_reminders()
        return Response(result, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[
            OpenApiParameter(name="status", description="신청 상태 필터", required=False, type=str),
            OpenApiParameter(
                name="search",
                description="신청자명/이메일/접수번호 검색",
                required=False,
                type=str,
            ),
        ],
        responses={200: {"type": "string", "format": "binary"}},
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="export-csv",
        permission_classes=[IsAdminUser],
    )
    def export_csv(self, request):
        queryset = self.get_queryset()
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(EXPORT_HEADERS)
        for app in queryset:
            writer.writerow(format_application_export_row(app))

        today_str = timezone.localdate().strftime("%Y%m%d")
        csv_bytes = buffer.getvalue().encode("utf-8-sig")
        response = HttpResponse(csv_bytes, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="applications_{today_str}.csv"'
        return response

    @extend_schema(
        request=None,
        parameters=[
            OpenApiParameter(name="status", description="신청 상태 필터", required=False, type=str),
            OpenApiParameter(
                name="search",
                description="신청자명/이메일/접수번호 검색",
                required=False,
                type=str,
            ),
        ],
        responses={
            200: {
                "type": "object",
                "properties": {
                    "spreadsheet_url": {"type": "string"},
                    "exported_count": {"type": "integer"},
                    "message": {"type": "string"},
                },
            },
            400: {
                "type": "object",
                "properties": {"detail": {"type": "string"}},
            },
            502: {
                "type": "object",
                "properties": {"detail": {"type": "string"}},
            },
        },
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="export-sheets",
        permission_classes=[IsAdminUser],
    )
    def export_sheets(self, request):
        queryset = self.get_queryset()
        try:
            result = export_applications_to_sheets(queryset)
        except GoogleSheetsConfigError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except GoogleSheetsAPIError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {
                "spreadsheet_url": result["spreadsheet_url"],
                "exported_count": result["exported_count"],
                "message": f"Google Sheets로 {result['exported_count']}건을 내보냈습니다.",
            },
            status=status.HTTP_200_OK,
        )
