from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from applications.services.mail_service import send_due_contact_reminders


class Command(BaseCommand):
    help = "연락 가능 날짜가 도래한 교육 신청자에게 사전 안내 리마인드 메일을 일괄 발송합니다."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="기준 날짜 (YYYY-MM-DD 형식, 미지정 시 한국 시간 오늘 날짜 기준)",
        )

    def handle(self, *args, **options):
        date_str = options.get("date")
        if date_str:
            try:
                target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError as exc:
                raise CommandError(
                    f"날짜 형식이 올바르지 않습니다. YYYY-MM-DD 형식으로 입력해주세요: {date_str}"
                ) from exc
        else:
            target_date = timezone.localdate()

        result = send_due_contact_reminders(target_date=target_date)
        sent_count = result["sent_count"]
        failed_count = result["failed_count"]

        self.stdout.write(
            self.style.SUCCESS(
                f"[{target_date.isoformat()}] 리마인드 메일 발송 완료 - sent_count={sent_count}, failed_count={failed_count}"
            )
        )
