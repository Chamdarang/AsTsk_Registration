from django.contrib import admin

from .models import Application, ApplicationStatusHistory, Course


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "subtitle")


class ApplicationStatusHistoryInline(admin.TabularInline):
    model = ApplicationStatusHistory
    extra = 0
    readonly_fields = ("previous_status", "new_status", "changed_by", "note", "created_at")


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


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("application", "previous_status", "new_status", "changed_by", "note", "created_at")
    list_filter = ("new_status",)
    search_fields = ("application__receipt_number", "note")
    readonly_fields = ("created_at",)
