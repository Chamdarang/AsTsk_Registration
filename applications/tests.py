from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from applications.models import Application, ApplicationStatusHistory, Course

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
