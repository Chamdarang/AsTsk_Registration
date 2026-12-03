import secrets
import string

from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.utils import timezone


class Course(models.Model):
    title = models.CharField(max_length=120)
    subtitle = models.CharField(max_length=255)
    description = models.TextField()
    curriculum = models.JSONField(default=list)
    thumbnail_url = models.CharField(max_length=500, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.title


class Application(models.Model):
    STATUS_RECEIVED = "RECEIVED"
    STATUS_IN_REVIEW = "IN_REVIEW"
    STATUS_COMPLETED = "COMPLETED"
    STATUS_CANCELED = "CANCELED"

    STATUS_CHOICES = [
        (STATUS_RECEIVED, "접수"),
        (STATUS_IN_REVIEW, "확인중"),
        (STATUS_COMPLETED, "완료"),
        (STATUS_CANCELED, "취소"),
    ]

    receipt_number = models.CharField(max_length=20, unique=True, editable=False)
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    applicant_name = models.CharField(max_length=50)
    email = models.EmailField()
    address = models.CharField(max_length=255)
    preferred_contact_date = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_RECEIVED,
    )
    admin_memo = models.TextField(blank=True, default="")
    is_reminder_sent = models.BooleanField(default=False)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["preferred_contact_date", "is_reminder_sent"]),
            models.Index(fields=["status", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "email"],
                condition=~Q(status="CANCELED"),
                name="unique_active_application_per_course_email",
            ),
        ]

    @classmethod
    def generate_receipt_number(cls) -> str:
        date_str = timezone.localdate().strftime("%Y%m%d")
        alphabet = string.ascii_uppercase + string.digits
        while True:
            suffix = "".join(secrets.choice(alphabet) for _ in range(4))
            candidate = f"APP-{date_str}-{suffix}"
            if not cls.objects.filter(receipt_number=candidate).exists():
                return candidate

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        auto_generate = not self.receipt_number
        max_retries = 5 if auto_generate else 1

        for attempt in range(max_retries):
            if auto_generate:
                self.receipt_number = self.generate_receipt_number()
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError as exc:
                if (
                    auto_generate
                    and "receipt_number" in str(exc)
                    and attempt < max_retries - 1
                ):
                    self.receipt_number = ""
                    continue
                raise

    def __str__(self) -> str:
        return f"{self.receipt_number} - {self.applicant_name}"


class ApplicationStatusHistory(models.Model):
    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="status_histories",
    )
    previous_status = models.CharField(
        max_length=20,
        choices=Application.STATUS_CHOICES,
        blank=True,
        default="",
    )
    new_status = models.CharField(
        max_length=20,
        choices=Application.STATUS_CHOICES,
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.application.receipt_number}: {self.previous_status} -> {self.new_status}"
