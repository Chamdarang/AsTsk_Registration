from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from applications.admin import ApplicationAdmin, ApplicationStatusHistoryAdmin
from applications.models import Application, ApplicationStatusHistory, Course
from applications.services.sheets_service import sanitize_spreadsheet_value

User = get_user_model()


class EducationApplyAPITestCase(APITestCase):
    def setUp(self):
        self.course = Course.objects.create(
            title="테스트 백엔드 과정",
            subtitle="테스트 부제목",
            description="테스트 설명",
            curriculum=[
                {"week": "1주차", "title": "기초", "topics": ["Django", "PostgreSQL"]},
            ],
            is_active=True,
        )
        self.admin_user = User.objects.create_superuser(
            username="testadmin",
            email="testadmin@example.com",
            password="password123!",
        )
        self.today = timezone.localdate()
        self.applications_url = "/api/v1/applications/"
        self.lookup_url = "/api/v1/applications/lookup/"
        self.courses_url = "/api/v1/courses/"
        self.health_url = "/api/health/"

    def _create_payload(self, **overrides):
        data = {
            "course": self.course.id,
            "applicant_name": "홍길동",
            "email": "Hong.GilDong@Example.com",
            "address": "서울시 강남구 역삼동 1-1",
            "preferred_contact_date": self.today.isoformat(),
        }
        data.update(overrides)
        return data

    def test_health_check_returns_200(self):
        response = self.client.get(self.health_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"status": "ok", "database": "connected"})

    def test_list_courses_returns_active_courses_array(self):
        Course.objects.create(
            title="비활성 과정",
            subtitle="비활성",
            description="숨김",
            curriculum=[],
            is_active=False,
        )
        response = self.client.get(self.courses_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], self.course.title)

    def test_create_application_success(self):
        response = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("receipt_number", response.data)
        self.assertTrue(
            response.data["receipt_number"].startswith(f"APP-{self.today.strftime('%Y%m%d')}-")
        )
        self.assertEqual(response.data["email"], "hong.gildong@example.com")
        self.assertEqual(response.data["status"], Application.STATUS_RECEIVED)

        app = Application.objects.get(receipt_number=response.data["receipt_number"])
        histories = list(app.status_histories.all())
        self.assertEqual(len(histories), 1)
        self.assertEqual(histories[0].previous_status, "")
        self.assertEqual(histories[0].new_status, Application.STATUS_RECEIVED)
        self.assertEqual(histories[0].note, "신규 신청 접수")

    def test_create_application_past_date_blocked(self):
        yesterday = (self.today - timedelta(days=1)).isoformat()
        response = self.client.post(
            self.applications_url,
            self._create_payload(preferred_contact_date=yesterday),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("preferred_contact_date", response.data)

    def test_create_application_duplicate_course_and_email_blocked(self):
        first = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second = self.client.post(
            self.applications_url,
            self._create_payload(email="  HONG.GILDONG@example.com "),
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("이미 해당 교육 과정에 신청된 이메일입니다.", str(second.data))

    def test_reapply_allowed_after_canceled_and_restore_conflict_returns_400(self):
        first = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        first_id = first.data["id"]

        self.client.force_authenticate(user=self.admin_user)
        cancel_resp = self.client.patch(
            f"{self.applications_url}{first_id}/",
            {"status": Application.STATUS_CANCELED},
            format="json",
        )
        self.assertEqual(cancel_resp.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=None)
        reapply = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(reapply.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(reapply.data["receipt_number"], first.data["receipt_number"])

        self.client.force_authenticate(user=self.admin_user)
        restore_resp = self.client.patch(
            f"{self.applications_url}{first_id}/",
            {"status": Application.STATUS_RECEIVED},
            format="json",
        )
        self.assertEqual(restore_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("이미 활성 신청이 존재합니다", restore_resp.data["detail"])

    def test_unauthenticated_list_applications_forbidden(self):
        response = self.client.get(self.applications_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_update_status_records_history_and_retrieve_includes_histories(self):
        create_resp = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        app_id = create_resp.data["id"]

        self.client.force_authenticate(user=self.admin_user)
        patch_resp = self.client.patch(
            f"{self.applications_url}{app_id}/",
            {"status": Application.STATUS_IN_REVIEW, "admin_memo": "전화 확인 진행"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["status"], Application.STATUS_IN_REVIEW)
        self.assertEqual(patch_resp.data["admin_memo"], "전화 확인 진행")

        detail_resp = self.client.get(f"{self.applications_url}{app_id}/")
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        histories = detail_resp.data["status_histories"]
        self.assertEqual(len(histories), 2)
        self.assertEqual(histories[0]["previous_status"], Application.STATUS_RECEIVED)
        self.assertEqual(histories[0]["previous_status_display"], "접수")
        self.assertEqual(histories[0]["new_status"], Application.STATUS_IN_REVIEW)
        self.assertEqual(histories[0]["new_status_display"], "확인중")
        self.assertEqual(histories[0]["changed_by_username"], self.admin_user.username)

    def test_lookup_success_and_not_found(self):
        create_resp = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        receipt = create_resp.data["receipt_number"]

        ok_resp = self.client.post(
            self.lookup_url,
            {"receipt_number": receipt.lower(), "email": "HONG.GILDONG@EXAMPLE.COM"},
            format="json",
        )
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            set(ok_resp.data.keys()),
            {
                "receipt_number",
                "course_title",
                "applicant_name",
                "preferred_contact_date",
                "status",
                "status_display",
                "created_at",
            },
        )
        self.assertNotIn("address", ok_resp.data)
        self.assertNotIn("admin_memo", ok_resp.data)

        not_found_resp = self.client.post(
            self.lookup_url,
            {"receipt_number": receipt, "email": "other@example.com"},
            format="json",
        )
        self.assertEqual(not_found_resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_seed_data_command_is_idempotent(self):
        call_command("seed_data")
        courses_count = Course.objects.count()
        apps_count = Application.objects.count()
        histories_count = ApplicationStatusHistory.objects.count()

        call_command("seed_data")
        self.assertEqual(Course.objects.count(), courses_count)
        self.assertEqual(Application.objects.count(), apps_count)
        self.assertEqual(ApplicationStatusHistory.objects.count(), histories_count)

        today_reminders = Application.objects.filter(
            preferred_contact_date=self.today,
            is_reminder_sent=False,
            status=Application.STATUS_RECEIVED,
        ).count()
        self.assertGreaterEqual(today_reminders, 2)

    def test_admin_list_filters_and_delete(self):
        first = self.client.post(
            self.applications_url,
            self._create_payload(applicant_name="김필터", email="filter1@example.com"),
            format="json",
        )
        second = self.client.post(
            self.applications_url,
            self._create_payload(applicant_name="이검색", email="search2@example.com"),
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(user=self.admin_user)
        self.client.patch(
            f"{self.applications_url}{second.data['id']}/",
            {"status": Application.STATUS_COMPLETED},
            format="json",
        )

        status_resp = self.client.get(f"{self.applications_url}?status=COMPLETED")
        self.assertEqual(status_resp.status_code, status.HTTP_200_OK)
        self.assertIsInstance(status_resp.data, list)
        self.assertEqual(len(status_resp.data), 1)
        self.assertEqual(status_resp.data[0]["applicant_name"], "이검색")

        search_resp = self.client.get(f"{self.applications_url}?search={first.data['receipt_number']}")
        self.assertEqual(search_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(search_resp.data), 1)
        self.assertEqual(search_resp.data[0]["email"], "filter1@example.com")

        del_resp = self.client.delete(f"{self.applications_url}{first.data['id']}/")
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Application.objects.filter(id=first.data["id"]).exists())

    def test_schema_and_swagger_ui(self):
        schema_resp = self.client.get("/api/schema/")
        self.assertEqual(schema_resp.status_code, status.HTTP_200_OK)
        docs_resp = self.client.get("/api/docs/")
        self.assertEqual(docs_resp.status_code, status.HTTP_200_OK)

    def test_landing_page_renders_with_csrf_cookie_and_default_svg_exists(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("csrftoken", response.cookies)
        content = response.content.decode("utf-8")
        self.assertIn('id="courses-data"', content)
        self.assertIn(f'min="{self.today.isoformat()}"', content)
        self.assertIn("교육 신청 센터", content)

        svg_path = Path(settings.BASE_DIR) / "static" / "images" / "default-course.svg"
        self.assertTrue(svg_path.is_file())

    def test_manage_page_redirects_unauthenticated_to_admin_login(self):
        response = self.client.get("/manage/")
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertIn("/admin/login/", response["Location"])

    def test_manage_page_renders_for_staff_with_csrf_cookie(self):
        self.client.force_login(self.admin_user)
        response = self.client.get("/manage/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("csrftoken", response.cookies)
        content = response.content.decode("utf-8")
        self.assertIn("교육 신청 관리 대시보드", content)
        self.assertIn("오늘 연락 대상 메일 발송", content)

    def test_django_admin_save_model_and_bulk_actions_record_status_history(self):
        app1 = Application.objects.create(
            course=self.course,
            applicant_name="관리자테스트1",
            email="admin1@example.com",
            address="서울시 중구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
        )
        app2 = Application.objects.create(
            course=self.course,
            applicant_name="관리자테스트2",
            email="admin2@example.com",
            address="서울시 서초구",
            preferred_contact_date=self.today,
            status=Application.STATUS_IN_REVIEW,
        )

        factory = RequestFactory()
        request = factory.post("/admin/applications/application/")
        request.user = self.admin_user
        setattr(request, "session", "session")
        setattr(request, "_messages", FallbackStorage(request))

        model_admin = ApplicationAdmin(Application, AdminSite())

        # 1) 단건 수정 save_model
        app1.status = Application.STATUS_IN_REVIEW
        model_admin.save_model(request, app1, form=None, change=True)
        latest_history = app1.status_histories.first()
        self.assertIsNotNone(latest_history)
        self.assertEqual(latest_history.previous_status, Application.STATUS_RECEIVED)
        self.assertEqual(latest_history.new_status, Application.STATUS_IN_REVIEW)
        self.assertEqual(latest_history.changed_by, self.admin_user)
        self.assertEqual(latest_history.note, "Django Admin 수정")

        # 2) 일괄 상태 변경 액션 (mark_completed)
        qs = Application.objects.filter(pk__in=[app1.pk, app2.pk])
        model_admin.mark_completed(request, qs)

        app1.refresh_from_db()
        app2.refresh_from_db()
        self.assertEqual(app1.status, Application.STATUS_COMPLETED)
        self.assertEqual(app2.status, Application.STATUS_COMPLETED)

        h1 = app1.status_histories.first()
        h2 = app2.status_histories.first()
        self.assertEqual(h1.previous_status, Application.STATUS_IN_REVIEW)
        self.assertEqual(h1.new_status, Application.STATUS_COMPLETED)
        self.assertEqual(h1.changed_by, self.admin_user)
        self.assertEqual(h2.previous_status, Application.STATUS_IN_REVIEW)
        self.assertEqual(h2.new_status, Application.STATUS_COMPLETED)
        self.assertEqual(h2.changed_by, self.admin_user)

        # 이미 COMPLETED인 건에 동일 액션 재실행 시 중복 이력 생성되지 않음
        prev_count = ApplicationStatusHistory.objects.count()
        model_admin.mark_completed(request, qs)
        self.assertEqual(ApplicationStatusHistory.objects.count(), prev_count)

    def test_create_application_sends_confirmation_multipart_email(self):
        mail.outbox.clear()
        response = self.client.post(self.applications_url, self._create_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 1)

        sent_mail = mail.outbox[0]
        self.assertEqual(sent_mail.to, ["hong.gildong@example.com"])
        self.assertIn(response.data["receipt_number"], sent_mail.subject)
        self.assertTrue(len(sent_mail.alternatives) >= 1)
        html_body, mimetype = sent_mail.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn(response.data["receipt_number"], html_body)
        self.assertIn(self.course.title, html_body)

    def test_create_application_succeeds_even_if_confirmation_mail_fails(self):
        with patch(
            "applications.services.mail_service.EmailMultiAlternatives.send",
            side_effect=RuntimeError("SMTP down"),
        ):
            response = self.client.post(
                self.applications_url,
                self._create_payload(email="mailfail@example.com"),
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Application.objects.filter(email="mailfail@example.com").exists()
        )

    def test_send_contact_reminders_command_idempotency_and_date_option(self):
        target_app = Application.objects.create(
            course=self.course,
            applicant_name="오늘대상자",
            email="due.today@example.com",
            address="서울시 강남구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
            is_reminder_sent=False,
        )
        canceled_app = Application.objects.create(
            course=self.course,
            applicant_name="취소신청자",
            email="canceled.today@example.com",
            address="서울시 서초구",
            preferred_contact_date=self.today,
            status=Application.STATUS_CANCELED,
            is_reminder_sent=False,
        )
        tomorrow_app = Application.objects.create(
            course=self.course,
            applicant_name="내일대상자",
            email="due.tomorrow@example.com",
            address="서울시 송파구",
            preferred_contact_date=self.today + timedelta(days=1),
            status=Application.STATUS_RECEIVED,
            is_reminder_sent=False,
        )

        mail.outbox.clear()
        out1 = StringIO()
        call_command("send_contact_reminders", stdout=out1)
        self.assertIn("sent_count=1", out1.getvalue())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["due.today@example.com"])
        self.assertTrue(len(mail.outbox[0].alternatives) >= 1)

        target_app.refresh_from_db()
        canceled_app.refresh_from_db()
        tomorrow_app.refresh_from_db()
        self.assertTrue(target_app.is_reminder_sent)
        self.assertIsNotNone(target_app.reminder_sent_at)
        self.assertFalse(canceled_app.is_reminder_sent)
        self.assertFalse(tomorrow_app.is_reminder_sent)

        # 2회차 실행 시 중복 발송 없음 (멱등성)
        out2 = StringIO()
        call_command("send_contact_reminders", stdout=out2)
        self.assertIn("sent_count=0", out2.getvalue())
        self.assertEqual(len(mail.outbox), 1)

        # --date 옵션 검증 및 잘못된 날짜 형식 CommandError 검증
        tomorrow_str = (self.today + timedelta(days=1)).isoformat()
        out3 = StringIO()
        call_command("send_contact_reminders", date=tomorrow_str, stdout=out3)
        self.assertIn("sent_count=1", out3.getvalue())
        self.assertEqual(len(mail.outbox), 2)

        with self.assertRaises(CommandError):
            call_command("send_contact_reminders", date="2026/99/99")

    def test_admin_send_reminders_api(self):
        Application.objects.create(
            course=self.course,
            applicant_name="API리마인드",
            email="api.reminder@example.com",
            address="서울시 마포구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
            is_reminder_sent=False,
        )

        unauth_resp = self.client.post("/api/v1/applications/send-reminders/")
        self.assertEqual(unauth_resp.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin_user)
        mail.outbox.clear()
        resp = self.client.post("/api/v1/applications/send-reminders/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data, {"sent_count": 1, "failed_count": 0})
        self.assertEqual(len(mail.outbox), 1)

        # 즉시 재호출 시 0건
        resp2 = self.client.post("/api/v1/applications/send-reminders/")
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertEqual(resp2.data, {"sent_count": 0, "failed_count": 0})

    def test_admin_export_csv_with_bom_and_filters(self):
        Application.objects.create(
            course=self.course,
            applicant_name="김씨에스브이",
            email="csv1@example.com",
            address="서울시 강남구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
        )
        Application.objects.create(
            course=self.course,
            applicant_name="이완료",
            email="csv2@example.com",
            address="서울시 송파구",
            preferred_contact_date=self.today,
            status=Application.STATUS_COMPLETED,
        )

        self.client.force_authenticate(user=self.admin_user)
        resp = self.client.get("/api/v1/applications/export-csv/?status=COMPLETED")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp["Content-Type"].startswith("text/csv"))
        expected_filename = f'applications_{self.today.strftime("%Y%m%d")}.csv'
        self.assertIn(expected_filename, resp["Content-Disposition"])

        decoded = resp.content.decode("utf-8")
        self.assertTrue(decoded.startswith("\ufeff"))
        self.assertIn("접수번호,신청일시,교육명", decoded)
        self.assertIn("이완료", decoded)
        self.assertNotIn("김씨에스브이", decoded)

    @override_settings(
        GOOGLE_SHEET_ID="",
        GOOGLE_SERVICE_ACCOUNT_FILE="",
        GOOGLE_SERVICE_ACCOUNT_JSON="",
    )
    def test_admin_export_sheets_returns_400_when_unconfigured(self):
        self.client.force_authenticate(user=self.admin_user)
        resp = self.client.post("/api/v1/applications/export-sheets/")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Google Sheets 인증 키가 설정되지 않았습니다", resp.data["detail"])

    @override_settings(
        GOOGLE_SHEET_ID="test-sheet-id",
        GOOGLE_SERVICE_ACCOUNT_FILE="",
        GOOGLE_SERVICE_ACCOUNT_JSON='{"type": "service_account", "project_id": "demo"}',
    )
    def test_admin_export_sheets_success_with_mocked_gspread(self):
        Application.objects.create(
            course=self.course,
            applicant_name="박시트",
            email="sheet@example.com",
            address="서울시 용산구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
        )

        mock_worksheet = MagicMock()
        mock_worksheet.get_all_values.return_value = [["h"], ["old1"], ["old2"], ["old3"]]
        mock_spreadsheet = MagicMock()
        mock_spreadsheet.sheet1 = mock_worksheet
        mock_spreadsheet.url = "https://docs.google.com/spreadsheets/d/test-sheet-id"
        mock_client = MagicMock()
        mock_client.open_by_key.return_value = mock_spreadsheet

        self.client.force_authenticate(user=self.admin_user)
        with (
            patch(
                "applications.services.sheets_service.Credentials.from_service_account_info",
                return_value=MagicMock(),
            ),
            patch(
                "applications.services.sheets_service.gspread.authorize",
                return_value=mock_client,
            ),
        ):
            resp = self.client.post("/api/v1/applications/export-sheets/")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["exported_count"], 1)
        self.assertEqual(
            resp.data["spreadsheet_url"],
            "https://docs.google.com/spreadsheets/d/test-sheet-id",
        )
        mock_worksheet.clear.assert_not_called()
        mock_worksheet.update.assert_called_once()
        mock_worksheet.batch_clear.assert_called_once_with(["A3:J4"])
        _, kwargs = mock_worksheet.update.call_args
        self.assertEqual(kwargs["range_name"], "A1")
        self.assertEqual(len(kwargs["values"]), 2)
        self.assertEqual(kwargs["values"][0][0], "접수번호")
        self.assertEqual(kwargs["values"][1][3], "박시트")

    def test_export_csv_escapes_formula_injection_values(self):
        Application.objects.create(
            course=self.course,
            applicant_name="=CMD|' /C calc'!A0",
            email="formula@example.com",
            address="+1+1 서울시 강남구",
            preferred_contact_date=self.today,
            status=Application.STATUS_RECEIVED,
            admin_memo="@SUM(1,2)",
        )

        self.client.force_authenticate(user=self.admin_user)
        resp = self.client.get("/api/v1/applications/export-csv/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        decoded = resp.content.decode("utf-8")
        self.assertIn("'=CMD|' /C calc'!A0", decoded)
        self.assertIn("'+1+1 서울시 강남구", decoded)
        self.assertIn("'@SUM(1,2)", decoded)

        self.assertEqual(sanitize_spreadsheet_value("-100"), "'-100")
        self.assertEqual(sanitize_spreadsheet_value("\tcmd"), "'\tcmd")
        self.assertEqual(sanitize_spreadsheet_value("\rcmd"), "'\rcmd")
        self.assertEqual(sanitize_spreadsheet_value("정상텍스트"), "정상텍스트")

    def test_application_status_history_admin_is_immutable(self):
        factory = RequestFactory()
        request = factory.get("/admin/applications/applicationstatushistory/")
        request.user = self.admin_user

        history_admin = ApplicationStatusHistoryAdmin(ApplicationStatusHistory, AdminSite())
        self.assertFalse(history_admin.has_add_permission(request))
        self.assertFalse(history_admin.has_change_permission(request))
        self.assertFalse(history_admin.has_delete_permission(request))

    def test_receipt_number_collision_retries_on_save(self):
        existing = Application.objects.create(
            course=self.course,
            applicant_name="기존신청자",
            email="existing.receipt@example.com",
            address="서울시 강남구",
            preferred_contact_date=self.today,
        )
        fresh_receipt = f"APP-{self.today.strftime('%Y%m%d')}-ZZ99"
        with patch.object(
            Application,
            "generate_receipt_number",
            side_effect=[existing.receipt_number, fresh_receipt],
        ):
            new_app = Application.objects.create(
                course=self.course,
                applicant_name="재시도신청자",
                email="retry.receipt@example.com",
                address="서울시 서초구",
                preferred_contact_date=self.today,
            )
        self.assertEqual(new_app.receipt_number, fresh_receipt)
