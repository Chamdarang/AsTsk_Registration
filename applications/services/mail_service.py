import logging
from datetime import date

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from applications.models import Application

logger = logging.getLogger("applications")


def _send_multipart_email(subject: str, template_name: str, context: dict, recipient_email: str) -> None:
    html_body = render_to_string(template_name, context)
    text_body = strip_tags(html_body)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient_email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send(fail_silently=False)


def send_application_confirmation(application: Application) -> bool:
    """신청 접수 완료 확인 메일을 발송한다. 실패 시 예외를 삼키고 로그만 남긴다."""
    try:
        subject = f"[교육 신청 접수 완료] {application.course.title} ({application.receipt_number})"
        _send_multipart_email(
            subject=subject,
            template_name="emails/confirmation.html",
            context={"application": application},
            recipient_email=application.email,
        )
        logger.info(
            "[CONFIRMATION_SENT] receipt=%s email=%s",
            application.receipt_number,
            application.email,
        )
        return True
    except Exception as exc:
        logger.exception(
            "[CONFIRMATION_FAILED] receipt=%s email=%s error=%s",
            application.receipt_number,
            application.email,
            exc,
        )
        return False


def send_due_contact_reminders(target_date: date | None = None) -> dict[str, int]:
    """연락 가능일이 도래한 미발송·비취소 신청 건에 안내 메일을 멱등하게 일괄 발송한다."""
    effective_date = target_date or timezone.localdate()
    app_ids = list(
        Application.objects.filter(
            preferred_contact_date=effective_date,
            is_reminder_sent=False,
        )
        .exclude(status=Application.STATUS_CANCELED)
        .order_by("id")
        .values_list("id", flat=True)
    )

    sent_count = 0
    failed_count = 0

    for app_id in app_ids:
        try:
            with transaction.atomic():
                app = (
                    Application.objects.select_for_update()
                    .select_related("course")
                    .get(pk=app_id)
                )
                if (
                    app.is_reminder_sent
                    or app.status == Application.STATUS_CANCELED
                    or app.preferred_contact_date != effective_date
                ):
                    continue

                subject = f"[교육 상담 연락 안내] {app.course.title} ({app.receipt_number})"
                _send_multipart_email(
                    subject=subject,
                    template_name="emails/reminder.html",
                    context={"application": app},
                    recipient_email=app.email,
                )

                app.is_reminder_sent = True
                app.reminder_sent_at = timezone.now()
                app.save(update_fields=["is_reminder_sent", "reminder_sent_at", "updated_at"])

            logger.info(
                "[REMINDER_SENT] receipt=%s email=%s target_date=%s",
                app.receipt_number,
                app.email,
                effective_date.isoformat(),
            )
            sent_count += 1
        except Exception as exc:
            logger.exception(
                "[REMINDER_FAILED] app_id=%s target_date=%s error=%s",
                app_id,
                effective_date.isoformat(),
                exc,
            )
            failed_count += 1

    return {"sent_count": sent_count, "failed_count": failed_count}
