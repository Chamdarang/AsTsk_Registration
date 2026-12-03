import logging

from django.contrib import admin, messages
from django.db import IntegrityError, transaction

from .models import Application, ApplicationStatusHistory, Course

logger = logging.getLogger("applications")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "subtitle")


class ApplicationStatusHistoryInline(admin.TabularInline):
    model = ApplicationStatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ("previous_status", "new_status", "changed_by", "note", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_number",
        "course",
        "applicant_name",
        "email",
        "preferred_contact_date",
        "status",
        "is_reminder_sent",
        "created_at",
    )
    list_filter = ("status", "is_reminder_sent", "course", "preferred_contact_date")
    search_fields = ("receipt_number", "applicant_name", "email")
    readonly_fields = ("receipt_number", "created_at", "updated_at", "reminder_sent_at")
    inlines = [ApplicationStatusHistoryInline]
    actions = ["mark_in_review", "mark_completed"]

    def save_model(self, request, obj, form, change):
        with transaction.atomic():
            previous_status = None
            if change and obj.pk:
                locked = Application.objects.select_for_update().filter(pk=obj.pk).first()
                if locked is not None:
                    previous_status = locked.status

            super().save_model(request, obj, form, change)
            if change and previous_status is not None and previous_status != obj.status:
                ApplicationStatusHistory.objects.create(
                    application=obj,
                    previous_status=previous_status,
                    new_status=obj.status,
                    changed_by=request.user,
                    note="Django Admin 수정",
                )
                logger.info(
                    "[STATUS_CHANGED] receipt=%s %s->%s by=%s (admin)",
                    obj.receipt_number,
                    previous_status,
                    obj.status,
                    request.user.username,
                )
            elif not change:
                ApplicationStatusHistory.objects.create(
                    application=obj,
                    previous_status="",
                    new_status=obj.status,
                    changed_by=request.user,
                    note="Django Admin 신규 등록",
                )

    def _bulk_change_status(self, request, queryset, target_status: str, label: str):
        updated_count = 0
        skipped_count = 0
        app_ids = list(queryset.values_list("pk", flat=True))
        for app_id in app_ids:
            try:
                with transaction.atomic():
                    app = Application.objects.select_for_update().get(pk=app_id)
                    if app.status == target_status:
                        continue
                    previous_status = app.status
                    app.status = target_status
                    app.save(update_fields=["status", "updated_at"])
                    ApplicationStatusHistory.objects.create(
                        application=app,
                        previous_status=previous_status,
                        new_status=target_status,
                        changed_by=request.user,
                        note=f"Django Admin 일괄 변경 ({label})",
                    )
                    logger.info(
                        "[STATUS_CHANGED] receipt=%s %s->%s by=%s (admin_bulk)",
                        app.receipt_number,
                        previous_status,
                        target_status,
                        request.user.username,
                    )
                    updated_count += 1
            except IntegrityError:
                skipped_count += 1

        if updated_count:
            self.message_user(
                request,
                f"{updated_count}건의 신청 상태를 '{label}'(으)로 변경했습니다.",
                level=messages.SUCCESS,
            )
        if skipped_count:
            self.message_user(
                request,
                f"{skipped_count}건은 동일 과정 활성 신청 중복으로 변경하지 못했습니다.",
                level=messages.WARNING,
            )

    @admin.action(description="확인중으로 변경")
    def mark_in_review(self, request, queryset):
        self._bulk_change_status(request, queryset, Application.STATUS_IN_REVIEW, "확인중")

    @admin.action(description="완료로 변경")
    def mark_completed(self, request, queryset):
        self._bulk_change_status(request, queryset, Application.STATUS_COMPLETED, "완료")


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("application", "previous_status", "new_status", "changed_by", "note", "created_at")
    list_filter = ("new_status",)
    search_fields = ("application__receipt_number", "note")
    readonly_fields = ("application", "previous_status", "new_status", "changed_by", "note", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
