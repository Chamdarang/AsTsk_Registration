`AGENTS.md`의 규약을 100% 준수하여 프로젝트 초기 세팅, PostgreSQL 연동, 데이터 모델, 시드 데이터, DRF API, Swagger 문서화, 헬스체크 및 단위 테스트를 구현해줘.

[구현 요구사항]
1. Docker 및 Django 기본 설정
   - `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `.env.example`을 생성해.
   - `docker-compose.yml`의 `db` 서비스(`postgres:16-alpine`)에 `pg_isready` healthcheck를 설정하고, `web` 서비스는 `depends_on: db: condition: service_healthy` 조건을 만족한 뒤 `python manage.py migrate`와 `python manage.py seed_data`를 자동 실행하고 서버를 구동하도록 구성해.
   - `requirements.txt`에는 `Django>=5.0,<6.0`, `djangorestframework`, `drf-spectacular`, `psycopg[binary]`, `gspread`, `google-auth`, `python-dotenv`를 포함해.
   - `config/settings.py`는 환경변수로 DB 및 보안 설정을 로드하고, `TIME_ZONE = 'Asia/Seoul'`, `LANGUAGE_CODE = 'ko-kr'`, `USE_TZ = True`로 설정해.
   - DRF 설정에 `DEFAULT_THROTTLE_RATES = {'anon': '20/minute', 'user': '200/minute'}` 및 `DEFAULT_SCHEMA_CLASS = 'drf_spectacular.openapi.AutoSchema'`를 등록하고 `/api/schema/`와 `/api/docs/`(Swagger UI)를 연결해.

   - **DB 연결 고정**: `config/settings.py`의 `DATABASES['default']`는 SQLite를 사용하지 않고 반드시 `django.db.backends.postgresql` 엔진으로 고정하며, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`(Docker 기본값 `db`), `POSTGRES_PORT`(기본값 `5432`) 환경변수를 사용한다.
   - **DB 볼륨 영속화**: `docker-compose.yml`의 `db` 서비스에 named volume(`postgres_data:/var/lib/postgresql/data`)을 연결해 컨테이너 재시작 시 데이터가 초기화되지 않도록 구성한다.
   - **드라이버 호환**: `psycopg[binary]`(psycopg 3)를 사용하며 Django 5.x 기본 PostgreSQL 백엔드와 연동한다.

2. 데이터 모델 (`applications/models.py`)
   - `AGENTS.md`에 정의된 `Course`, `Application`, `ApplicationStatusHistory` 모델을 정확히 구현해.
   - `Application.save()`에서 `receipt_number`가 비어 있을 경우 `timezone.localdate()` 기준 `APP-{YYYYMMDD}-{4자리 영문대문자+숫자 랜덤}` 형식으로 중복 없이 자동 생성해.
   - 복합 인덱스 `(preferred_contact_date, is_reminder_sent)`, `(status, -created_at)`와 조건부 유니크 제약 `UniqueConstraint(fields=['course', 'email'], condition=~Q(status='CANCELED'), name='unique_active_application_per_course_email')`을 적용해.

3. 시드 데이터 커맨드 (`applications/management/commands/seed_data.py`)
   - 여러 번 실행해도 중복 생성되지 않도록 멱등성(`get_or_create`)을 보장해.
   - 교육 과정 2개("히어로스쿨 실전 백엔드 & 서비스 운영 부트캠프", "AI 에이전트 기반 풀스택 웹 개발 과정")를 4주차 커리큘럼 JSON과 함께 생성해.
   - 샘플 신청 데이터 5건(접수/확인중/완료 상태 혼합)을 생성하되, **최소 2건은 반드시 `preferred_contact_date=timezone.localdate()`, `is_reminder_sent=False`, `status="RECEIVED"`**로 생성해 즉시 리마인드 메일 테스트가 가능하도록 해. 각 샘플의 초기 `ApplicationStatusHistory`도 함께 생성해.
   - 기본 관리자 계정(`admin` / `admin1234!`)을 기존 계정이 없을 때만 생성해.

4. DRF Serializers & Views (`applications/serializers.py`, `applications/views.py`, `applications/urls.py`)
   - `ApplicationCreateSerializer`:
     - `email`을 `strip().lower()`로 정규화해.
     - `preferred_contact_date`가 `timezone.localdate()`보다 과거일 경우 ValidationError("연락 가능 날짜는 오늘 이후로 선택해주세요.")를 반환해.
     - 동일 `course`·`email`의 미취소(`exclude(status='CANCELED')`) 신청이 이미 존재하면 ValidationError("이미 해당 교육 과정에 신청된 이메일입니다.")를 반환하고, 동시 요청으로 `IntegrityError`가 발생해도 400 응답으로 처리해.
   - `ApplicationViewSet`:
     - `create` (`AllowAny`, `AnonRateThrottle`): 저장 후 최초 이력(`"" -> "RECEIVED"`, `note="신규 신청 접수"`)을 기록하고 `[APP_CREATED]` 로그를 남겨.
     - `list` (`IsAdminUser`): `?status=` 정확 일치 필터 및 `?search=`(`applicant_name`, `email`, `receipt_number` 부분 일치) 필터를 지원해.
     - `retrieve` (`IsAdminUser`): `status_histories` 목록(`previous_status_display`, `new_status_display`, `changed_by_username`, `note`, `created_at`)을 최신순으로 포함해 반환해.
     - `partial_update` (`IsAdminUser`): `transaction.atomic()` 내에서 `status`가 실제로 변경된 경우 `ApplicationStatusHistory`를 생성(`changed_by=request.user`)하고 `[STATUS_CHANGED]` 로그를 남겨.
     - `destroy` (`IsAdminUser`): 삭제 처리.
   - `POST /api/v1/applications/lookup/` (`AllowAny`, `AnonRateThrottle`):
     - `receipt_number`와 `email`(소문자 정규화)이 모두 일치하는 신청 건을 조회해 `receipt_number`, `course_title`, `applicant_name`, `preferred_contact_date`, `status`, `status_display`, `created_at`만 반환해(`address`, `admin_memo` 제외). 일치 건이 없으면 404("일치하는 신청 내역을 찾을 수 없습니다.")를 반환해.
   - `GET /api/health/` (`AllowAny`): DB 연결 확인 후 정상 시 `{"status": "ok", "database": "connected"}`(200), 실패 시 503을 반환해.

5. 단위 테스트 (`applications/tests.py`)
   - 정상 신청(201 및 `receipt_number` 발급), 과거 날짜 차단(400), 동일 과정·이메일 중복 차단(400), `CANCELED` 변경 후 동일 이메일 재신청 허용(201), 비로그인 목록 조회 차단(403), 관리자 상태 수정(200) 및 `ApplicationStatusHistory` 기록 확인, `lookup` 성공(200) 및 불일치(404) 테스트를 작성하고 실행 결과를 확인해줘.