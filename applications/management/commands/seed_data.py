from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from applications.models import Application, ApplicationStatusHistory, Course

User = get_user_model()


class Command(BaseCommand):
    help = "초기 교육 과정, 샘플 신청 데이터 및 기본 관리자 계정을 멱등하게 생성합니다."

    def handle(self, *args, **options):
        today = timezone.localdate()

        admin_user, admin_created = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@heroschool.kr",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if admin_created:
            admin_user.set_password("admin1234!")
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("기본 관리자 계정(admin)을 생성했습니다."))
        else:
            self.stdout.write("기본 관리자 계정(admin)이 이미 존재합니다.")

        courses_data = [
            {
                "title": "히어로스쿨 실전 백엔드 & 서비스 운영 부트캠프",
                "subtitle": "Django, PostgreSQL, Docker 기반 프로덕션 백엔드 아키텍처와 운영 자동화 완성",
                "description": (
                    "실무에서 바로 쓰이는 Python/Django REST Framework API 설계부터 "
                    "PostgreSQL 데이터 모델링, Docker Compose 컨테이너 운영, 로깅·모니터링 및 "
                    "장애 대응까지 4주 집중 커리큘럼으로 완성하는 실전 백엔드 과정입니다."
                ),
                "thumbnail_url": "https://images.unsplash.com/photo-1555066931-4365d14bab8c?auto=format&fit=crop&w=1200&q=80",
                "curriculum": [
                    {
                        "week": "1주차",
                        "title": "백엔드 아키텍처 & PostgreSQL 모델링",
                        "topics": [
                            "Django 5 프로젝트 구조 설계 및 환경변수 관리",
                            "PostgreSQL 인덱스, 조건부 유니크 제약조건 실전 설계",
                        ],
                    },
                    {
                        "week": "2주차",
                        "title": "DRF API 설계 & 보안/문서화",
                        "topics": [
                            "Serializer 검증, 트랜잭션 처리 및 예외 핸들링",
                            "Throttle, CSRF 보안 및 drf-spectacular Swagger 자동화",
                        ],
                    },
                    {
                        "week": "3주차",
                        "title": "운영 자동화 & 외부 시스템 연동",
                        "topics": [
                            "리마인드 메일 배치 및 커맨드 설계",
                            "CSV/Google Sheets 데이터 내보내기 및 구조화 로깅",
                        ],
                    },
                    {
                        "week": "4주차",
                        "title": "Docker Compose 배포 & 통합 테스트",
                        "topics": [
                            "컨테이너 Healthcheck 기반 무중단 기동 구성",
                            "자동화 테스트 작성 및 실전 운영 체크리스트 점검",
                        ],
                    },
                ],
                "is_active": True,
            },
            {
                "title": "AI 에이전트 기반 풀스택 웹 개발 과정",
                "subtitle": "LLM 워크플로우와 모던 웹 스택을 결합해 실제 서비스를 빠르게 출시하는 집중 과정",
                "description": (
                    "최신 AI 에이전트 오케스트레이션 기법과 Django 백엔드, 반응형 프론트엔드 UI를 "
                    "결합하여 기획부터 배포까지 혼자서 완성하는 풀스택 실전 부트캠프입니다."
                ),
                "thumbnail_url": "https://images.unsplash.com/photo-1677442136019-21780ecad995?auto=format&fit=crop&w=1200&q=80",
                "curriculum": [
                    {
                        "week": "1주차",
                        "title": "AI 에이전트 설계 원칙 & 프롬프트 엔지니어링",
                        "topics": [
                            "도구 호출(Tool Calling) 기반 에이전트 아키텍처 이해",
                            "구조화된 출력과 검증 파이프라인 구축",
                        ],
                    },
                    {
                        "week": "2주차",
                        "title": "풀스택 API & 비동기 프론트엔드 구현",
                        "topics": [
                            "REST API 연동 및 Fetch 기반 비동기 상태 관리",
                            "Tailwind CSS를 활용한 반응형 대시보드 제작",
                        ],
                    },
                    {
                        "week": "3주차",
                        "title": "RAG 검색 파이프라인 & 데이터 연동",
                        "topics": [
                            "문서 임베딩 및 하이브리드 검색 구현",
                            "외부 API 연동과 안정적인 에러 복구 전략",
                        ],
                    },
                    {
                        "week": "4주차",
                        "title": "프로덕션 배포 & 사용자 피드백 루프",
                        "topics": [
                            "Docker 기반 서비스 패키징 및 헬스체크 구성",
                            "운영 로그 분석과 에이전트 품질 평가 자동화",
                        ],
                    },
                ],
                "is_active": True,
            },
        ]

        courses = {}
        for item in courses_data:
            course, created = Course.objects.get_or_create(
                title=item["title"],
                defaults={
                    "subtitle": item["subtitle"],
                    "description": item["description"],
                    "thumbnail_url": item["thumbnail_url"],
                    "curriculum": item["curriculum"],
                    "is_active": item["is_active"],
                },
            )
            courses[item["title"]] = course
            action_msg = "생성" if created else "유지"
            self.stdout.write(f"교육 과정 [{course.title}] {action_msg}")

        backend_course = courses["히어로스쿨 실전 백엔드 & 서비스 운영 부트캠프"]
        ai_course = courses["AI 에이전트 기반 풀스택 웹 개발 과정"]

        sample_applications = [
            {
                "course": backend_course,
                "applicant_name": "김민수",
                "email": "minsu.kim@example.com",
                "address": "서울특별시 강남구 테헤란로 123",
                "preferred_contact_date": today,
                "status": Application.STATUS_RECEIVED,
                "admin_memo": "오늘 오후 2시 이후 전화 상담 희망",
                "is_reminder_sent": False,
            },
            {
                "course": ai_course,
                "applicant_name": "이서연",
                "email": "seoyeon.lee@example.com",
                "address": "서울특별시 마포구 월드컵북로 45",
                "preferred_contact_date": today,
                "status": Application.STATUS_RECEIVED,
                "admin_memo": "AI 프로젝트 경험 보유, 커리큘럼 상세 문의",
                "is_reminder_sent": False,
            },
            {
                "course": backend_course,
                "applicant_name": "박지훈",
                "email": "jihoon.park@example.com",
                "address": "경기도 성남시 분당구 판교역로 235",
                "preferred_contact_date": today + timedelta(days=1),
                "status": Application.STATUS_IN_REVIEW,
                "admin_memo": "1차 서류 확인 완료, 일정 조율 중",
                "is_reminder_sent": False,
            },
            {
                "course": ai_course,
                "applicant_name": "최유진",
                "email": "yujin.choi@example.com",
                "address": "서울특별시 송파구 올림픽로 300",
                "preferred_contact_date": today + timedelta(days=2),
                "status": Application.STATUS_COMPLETED,
                "admin_memo": "등록 및 오리엔테이션 안내 완료",
                "is_reminder_sent": True,
            },
            {
                "course": backend_course,
                "applicant_name": "정현우",
                "email": "hyunwoo.jung@example.com",
                "address": "부산광역시 해운대구 센텀중앙로 78",
                "preferred_contact_date": today + timedelta(days=3),
                "status": Application.STATUS_IN_REVIEW,
                "admin_memo": "온라인 참여 가능 여부 확인 중",
                "is_reminder_sent": False,
            },
        ]

        created_count = 0
        for sample in sample_applications:
            app, created = Application.objects.get_or_create(
                course=sample["course"],
                email=sample["email"],
                defaults={
                    "applicant_name": sample["applicant_name"],
                    "address": sample["address"],
                    "preferred_contact_date": sample["preferred_contact_date"],
                    "status": sample["status"],
                    "admin_memo": sample["admin_memo"],
                    "is_reminder_sent": sample["is_reminder_sent"],
                    "reminder_sent_at": timezone.now() if sample["is_reminder_sent"] else None,
                },
            )
            if created:
                created_count += 1
            if not app.status_histories.exists():
                ApplicationStatusHistory.objects.create(
                    application=app,
                    previous_status="",
                    new_status=Application.STATUS_RECEIVED,
                    changed_by=None,
                    note="신규 신청 접수",
                )
                if app.status != Application.STATUS_RECEIVED:
                    ApplicationStatusHistory.objects.create(
                        application=app,
                        previous_status=Application.STATUS_RECEIVED,
                        new_status=app.status,
                        changed_by=admin_user,
                        note="초기 시드 상태 반영",
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"시드 데이터 처리 완료 (신규 신청 {created_count}건 생성, 전체 신청 {Application.objects.count()}건)"
            )
        )
