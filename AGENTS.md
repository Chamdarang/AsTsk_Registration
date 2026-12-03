\# 프로젝트 공통 개발 규약 (Education Apply System)



이 파일은 프로젝트 전체의 불변 규약이다. 모든 단계의 코드(모델, 시리얼라이저, 뷰, 템플릿, JS, 테스트)는 아래 명세를 정확히 준수한다.



\## 1. 기술 스택 및 인프라

\- \*\*Backend\*\*: Python 3.11+, Django 5.x, Django REST Framework (DRF), `drf-spectacular`

\- \*\*Database\*\*: PostgreSQL 16

\- \*\*Container\*\*: Docker Compose (`db`: `postgres:16-alpine` + `pg\_isready` healthcheck, `web`: Django 8000 포트 바인딩, `depends\_on: db: condition: service\_healthy`)

\- \*\*Frontend\*\*: Django Templates + Tailwind CSS (CDN) + Vanilla JS (`fetch` API, 외부 JS 프레임워크 미사용)



\## 2. 핵심 개발 및 운영 원칙

1\. \*\*코드 생략 금지\*\*: `# TODO`, `...`, 요약 주석으로 코드를 생략하지 않고 모든 파일을 즉시 실행 가능한 완성 코드로 작성한다.

2\. \*\*한국 표준시(KST) 날짜 통일\*\*: `TIME\_ZONE = 'Asia/Seoul'`, `USE\_TZ = True`를 사용하고, 모든 날짜 계산과 비교는 `date.today()` 대신 반드시 `django.utils.timezone.localdate()`를 사용한다.

3\. \*\*CSRF 보안\*\*: 모든 상태 변경(`POST`, `PATCH`, `DELETE`) Ajax 요청은 헤더에 쿠키에서 추출한 `X-CSRFToken`을 포함한다.

4\. \*\*구조화된 운영 로그\*\*: Python `logging` 모듈을 사용하여 주요 이벤트 발생 시 `\[APP\_CREATED]`, `\[STATUS\_CHANGED]`, `\[REMINDER\_SENT]`, `\[SHEETS\_EXPORT]` 접두사로 로그를 남긴다.



\## 3. 불변 데이터 모델 스키마 (`applications` 앱)



\### `Course` (교육 과정)

\- `title`: `CharField(max\_length=120)`

\- `subtitle`: `CharField(max\_length=255)`

\- `description`: `TextField`

\- `curriculum`: `JSONField` (형식: `\[{"week": "1주차", "title": "주제", "topics": \["상세1", "상세2"]}]`)

\- `thumbnail\_url`: `CharField(max\_length=500, blank=True, default="")`

\- `is\_active`: `BooleanField(default=True)`

\- `created\_at`: `DateTimeField(auto\_now\_add=True)`



\### `Application` (교육 신청)

\- `receipt\_number`: `CharField(max\_length=20, unique=True, editable=False)` (저장 시 비어있으면 `APP-{YYYYMMDD}-{4자리 영문대문자+숫자 랜덤}` 자동 생성)

\- `course`: `ForeignKey(Course, on\_delete=models.PROTECT, related\_name="applications")`

\- `applicant\_name`: `CharField(max\_length=50)`

\- `email`: `EmailField` (소문자·공백 제거 정규화 저장)

\- `address`: `CharField(max\_length=255)`

\- `preferred\_contact\_date`: `DateField`

\- `status`: `CharField(max\_length=20, default="RECEIVED")`

&#x20; - Choices: `("RECEIVED", "접수")`, `("IN\_REVIEW", "확인중")`, `("COMPLETED", "완료")`, `("CANCELED", "취소")`

\- `admin\_memo`: `TextField(blank=True, default="")`

\- `is\_reminder\_sent`: `BooleanField(default=False)`

\- `reminder\_sent\_at`: `DateTimeField(null=True, blank=True)`

\- `created\_at`: `DateTimeField(auto\_now\_add=True)`

\- `updated\_at`: `DateTimeField(auto\_now=True)`

\- \*\*인덱스\*\*: `(preferred\_contact\_date, is\_reminder\_sent)`, `(status, -created\_at)`

\- \*\*제약조건\*\*: `UniqueConstraint(fields=\["course", "email"], condition=\~Q(status="CANCELED"), name="unique\_active\_application\_per\_course\_email")`



\### `ApplicationStatusHistory` (상태 변경 이력)

\- `application`: `ForeignKey(Application, on\_delete=models.CASCADE, related\_name="status\_histories")`

\- `previous\_status`: `CharField(max\_length=20, blank=True, default="")`

\- `new\_status`: `CharField(max\_length=20)`

\- `changed\_by`: `ForeignKey(settings.AUTH\_USER\_MODEL, null=True, blank=True, on\_delete=models.SET\_NULL)`

\- `note`: `CharField(max\_length=255, blank=True, default="")`

\- `created\_at`: `DateTimeField(auto\_now\_add=True)`



\## 4. 불변 URL 및 API 라우팅

\- `GET /`: 교육 소개 및 비동기 신청 랜딩 페이지 + 내 신청 조회 모달

\- `GET /manage/`: 관리자 전용 신청 관리 대시보드 (`@staff\_member\_required`)

\- `GET /admin/`: Django 기본 관리자

\- `GET /api/health/`: DB 연결 상태 확인 헬스체크 (`AllowAny`)

\- `GET /api/schema/`, `GET /api/docs/`: `drf-spectacular` 기반 OpenAPI 스키마 및 Swagger UI

\- `GET /api/v1/courses/`: 활성 교육 목록 조회 (`AllowAny`)

\- `GET /api/v1/applications/`: 신청 목록 조회 (`IsAdminUser`, 쿼리파라미터 `?status=`, `?search=`)

\- `POST /api/v1/applications/`: 교육 신청 접수 (`AllowAny`, `AnonRateThrottle`)

\- `GET /api/v1/applications/<int:pk>/`: 신청 단건 상세 및 `status\_histories` 조회 (`IsAdminUser`)

\- `PATCH /api/v1/applications/<int:pk>/`: 신청 상태·정보 수정 (`IsAdminUser`)

\- `DELETE /api/v1/applications/<int:pk>/`: 신청 데이터 삭제 (`IsAdminUser`)

\- `POST /api/v1/applications/lookup/`: `receipt\_number` + `email` 일치 시 신청 상태 단건 조회 (`AllowAny`, `AnonRateThrottle`)

\- `POST /api/v1/applications/send-reminders/`: 오늘 연락 가능일 대상 안내 메일 즉시 일괄 발송 (`IsAdminUser`)

\- `GET /api/v1/applications/export-csv/`: 필터링된 신청 목록 CSV(`utf-8-sig`) 다운로드 (`IsAdminUser`)

\- `POST /api/v1/applications/export-sheets/`: Google Sheets 내보내기 (`IsAdminUser`)



\## 5. 런타임 오류 방지 필수 체크리스트 (모든 단계 공통)

\- \*\*CSRF 쿠키 보장\*\*: `landing\_view`, `manage\_view`에 `@ensure\_csrf\_cookie`를 반드시 적용해 첫 방문 시에도 JS `fetch`에서 `csrftoken` 쿠키를 읽을 수 있게 한다.

\- \*\*DRF 커스텀 액션 URL\*\*: `@action` 사용 시 메서드명(언더스코어)에 의존하지 않고 반드시 `url\_path="lookup"`, `url\_path="send-reminders"`, `url\_path="export-csv"`, `url\_path="export-sheets"`를 명시한다.

\- \*\*정적 파일 경로\*\*: `config/settings.py`에 `STATIC\_URL = "/static/"` 및 `STATICFILES\_DIRS = \[BASE\_DIR / "static"]`을 반드시 설정한다.

\- \*\*상태 복구 중복 방어\*\*: `ApplicationViewSet.partial\_update`에서 `CANCELED` 상태의 신청을 활성 상태로 변경할 때 조건부 유니크 제약(`IntegrityError`)이 발생하면 500 대신 400 응답("동일 과정에 이미 활성 신청이 존재합니다.")을 반환한다.

\- \*\*Swagger 스키마 분리\*\*: `POST /api/v1/applications/lookup/` 액션은 전용 `ApplicationLookupSerializer`(`receipt\_number`, `email`)를 연결해 `/api/docs/`에 정확한 요청 스키마가 표시되도록 한다.

\- \*\*응답 포맷 고정\*\*: `ApplicationViewSet`과 `CourseViewSet`은 `pagination\_class = None`을 명시해 프론트엔드 JS와 응답 스키마(배열) 불일치를 방지한다.

\- \*\*모델 레벨 이메일 정규화\*\*: `Application.save()`에서 `self.email = self.email.strip().lower()`를 수행해 생성·수정·Admin 모든 경로에서 대소문자 중복을 차단한다.

\- \*\*프론트엔드 XSS 방어\*\*: `landing.html`, `manage.html`에서 사용자 입력값을 `innerHTML`로 렌더링할 때 반드시 `escapeHtml()` 유틸을 통과시킨다.

\- \*\*Docker 기동 단순화\*\*: 별도 `entrypoint.sh` 파일을 만들지 않고 `docker-compose.yml`의 `web.command`에서 `sh -c "python manage.py migrate \&\& python manage.py seed\_data \&\& python manage.py runserver 0.0.0.0:8000"`을 직접 실행한다.

