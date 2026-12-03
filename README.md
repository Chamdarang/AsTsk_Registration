# Education Apply System (교육 과정 신청 및 관리 시스템)

## 1. 프로젝트 개요

교육 과정 소개부터 비동기 신청 접수, 접수번호 기반 내 신청 조회, 관리자 전용 대시보드, 희망 연락 가능일 기준 리마인드 메일 발송, CSV 및 Google Sheets 내보내기까지 교육 운영의 핵심 흐름(**교육 소개 → 신청 접수 → 신청 관리**)을 통합 구현한 웹 애플리케이션입니다.

단순 CRUD 구현에 그치지 않고 실서비스 운영 환경에서 발생하는 데이터 정합성(중복 신청 차단, 취소 후 재신청, 동시 상태 변경 제어), 보안(권한 분리, CSRF, XSS, 수식 주입 방어), 장애 격리(메일 서버 장애 시 신청 트랜잭션 보호), 외부 API 키가 설정되지 않았을 경우의 로컬 검수 폴백(콘솔 메일 백엔드, CSV 다운로드)까지 고려해 설계했습니다.

---

## 2. 사용 기술 및 실행 방법 (Quick Start)

### 기술 스택

| 영역 | 기술 |
| --- | --- |
| Backend | Python 3.11+, Django 5.x, Django REST Framework, `drf-spectacular` |
| Database | PostgreSQL 16 (`psycopg[binary]`) |
| Infra | Docker, Docker Compose (`postgres:16-alpine` healthcheck 연동) |
| Frontend | Django Templates, Tailwind CSS (CDN), Vanilla JS (`fetch` API), Daum 우편번호 API |
| Integration | `gspread`, `google-auth`, Django Email (`EmailMultiAlternatives`) |

### Docker Compose 원클릭 실행

```bash
git clone <repository-url>
cd AsTsk_Registration
cp .env.example .env
docker compose up -d --build
```

컨테이너 기동 시 `python manage.py migrate && python manage.py seed_data && python manage.py runserver 0.0.0.0:8000`이 자동 실행됩니다.

- **자동 적재 시드 데이터 (`seed_data`)**:
  - 활성 교육 과정 2개 (4주차 커리큘럼 포함)
  - 샘플 신청 데이터 5건 (당일 연락 가능일 기준 리마인드 발송 테스트용 미발송 2건 포함)
  - 기본 관리자 계정: `admin` / `admin1234!`
- **이메일 설정 안내**: `.env`에 `EMAIL_HOST_USER`가 비어 있으면 `django.core.mail.backends.console.EmailBackend`가 자동 활성화되어 컨테이너 로그/콘솔에서 발송된 HTML·Plain Text 메일을 즉시 확인할 수 있습니다.

### 주요 접속 경로

| 구분 | URL | 비고 |
| --- | --- | --- |
| 사용자 랜딩 및 신청 페이지 | `http://localhost:8000/` | 교육 소개, 비동기 신청 폼, 내 신청 조회 모달 |
| 관리자 전용 대시보드 | `http://localhost:8000/manage/` | Staff 로그인 필요 (`/admin/login/` 자동 리다이렉트) |
| Django Admin | `http://localhost:8000/admin/` | `admin` / `admin1234!` |
| Swagger API 문서 | `http://localhost:8000/api/docs/` | `drf-spectacular` OpenAPI 3.0 기반 |
| OpenAPI 스키마 | `http://localhost:8000/api/schema/` | YAML/JSON 스키마 |
| 헬스체크 | `http://localhost:8000/api/health/` | DB `SELECT 1` 연결 상태 검증 |

### 주요 관리 커맨드

```bash
# 초기 시드 데이터 멱등 적재
docker compose exec web python manage.py seed_data

# 오늘(KST) 연락 가능일 대상 리마인드 메일 일괄 발송
docker compose exec web python manage.py send_contact_reminders

# 특정 날짜 기준 리마인드 메일 수동 발송
docker compose exec web python manage.py send_contact_reminders --date 2026-12-03

# 전체 자동화 테스트 실행
docker compose exec web python manage.py test -v 2
```

---

## 3. 주요 기능 및 API 명세

### 사용자 기능 (`/`)
- **교육 과정 전환 탭 연동**: 과정별 상세 설명·주차별 커리큘럼 전환 시 하단 신청 폼의 선택 과정이 자동 동기화됩니다.
- **표준 주소 입력 및 폴백**: Daum 우편번호 API로 도로명/지번 주소와 우편번호를 입력하며(`readonly` 기본 적용), 외부 스크립트 로드 실패 시 직접 입력 모드로 자동 전환됩니다.
- **Ajax 비동기 신청**: 클라이언트·서버 이중 검증(한국 시간 기준 과거 날짜 차단, 동일 과정 활성 이메일 중복 차단) 후 고유 접수번호(`APP-YYYYMMDD-XXXX`)를 즉시 발급합니다.
- **내 신청 조회 모달**: `POST /api/v1/applications/lookup/`으로 접수번호와 이메일이 모두 일치하는 경우에만 최소 정보(접수번호, 과정명, 신청자명, 연락 가능일, 상태, 신청일시)를 반환합니다.

### 관리자 기능 (`/manage/`, `/admin/`)
- **실시간 현황 요약 및 검색**: 전체·접수·확인중·완료 건수 카드, 상태 필터(`?status=`) 및 300ms 디바운스 검색(`?search=`).
- **즉시 상태 변경 및 이력 타임라인**: 테이블 내 상태 드롭다운 변경 시 중복 제약 충돌(400) 발생 시 UI를 이전 상태로 자동 롤백하며, 상세 모달에서 전체 상태 변경 이력(`ApplicationStatusHistory`)을 확인합니다.
- **리마인드 메일 일괄 발송**: `[오늘 연락 대상 메일 발송]` 버튼 클릭 시 중복 클릭 방지 비활성화, 발송 결과 토스트 표시, 목록·통계 자동 갱신을 수행합니다.
- **CSV / Google Sheets 내보내기**: 현재 적용된 필터 조건 그대로 UTF-8 BOM(`utf-8-sig`) CSV 다운로드 및 Google Sheets 첫 번째 워크시트 내보내기를 지원합니다.
- **Django Admin 연동**: 단건 수정 및 일괄 상태 변경 액션(`확인중으로 변경`, `완료로 변경`) 모두 상태 변경 이력을 기록하며, 이력 모델(`ApplicationStatusHistoryAdmin`)은 추가·수정·삭제를 차단해 감사 로그 불변성을 유지합니다.

### REST API 명세

| Method | Endpoint | 권한 | 설명 |
| --- | --- | --- | --- |
| `GET` | `/api/health/` | `AllowAny` | DB 연결 상태 확인 (`200 OK` / `503`) |
| `GET` | `/api/schema/` | `AllowAny` | OpenAPI 스키마 반환 |
| `GET` | `/api/docs/` | `AllowAny` | Swagger UI |
| `GET` | `/api/v1/courses/` | `AllowAny` | 활성 교육 과정 목록 조회 (배열 반환) |
| `GET` | `/api/v1/applications/` | `IsAdminUser` | 신청 목록 조회 (`?status=`, `?search=` 필터) |
| `POST` | `/api/v1/applications/` | `AllowAny` (`AnonRateThrottle`) | 교육 신청 접수 및 접수 확인 메일 발송 |
| `GET` | `/api/v1/applications/<int:pk>/` | `IsAdminUser` | 신청 단건 상세 및 `status_histories` 조회 |
| `PATCH` | `/api/v1/applications/<int:pk>/` | `IsAdminUser` | 신청 정보·상태 수정 및 이력 기록 |
| `DELETE` | `/api/v1/applications/<int:pk>/` | `IsAdminUser` | 신청 데이터 삭제 |
| `POST` | `/api/v1/applications/lookup/` | `AllowAny` (`AnonRateThrottle`) | 접수번호 + 이메일 일치 시 단건 상태 조회 |
| `POST` | `/api/v1/applications/send-reminders/` | `IsAdminUser` | 오늘(KST) 연락 가능일 대상 리마인드 메일 일괄 발송 |
| `GET` | `/api/v1/applications/export-csv/` | `IsAdminUser` | 필터링된 신청 목록 CSV(`utf-8-sig`) 다운로드 |
| `POST` | `/api/v1/applications/export-sheets/` | `IsAdminUser` | 필터링된 신청 목록 Google Sheets 내보내기 |

---

## 4. 데이터 모델 및 운영 설계 의도

### 데이터 모델 및 인덱스
- **`Course`**: 과정명, 부제목, 설명, 주차별 커리큘럼(`JSONField`), 썸네일 URL, 활성 여부.
- **`Application`**: 고유 접수번호(`receipt_number`), 과정 FK(`on_delete=models.PROTECT`로 신청 이력이 존재하는 과정의 실수 삭제 방지), 신청자 정보, 희망 연락 가능일, 상태(`RECEIVED`, `IN_REVIEW`, `COMPLETED`, `CANCELED`), 관리자 메모, 리마인드 발송 여부 및 시각.
  - 복합 인덱스 `(preferred_contact_date, is_reminder_sent)`: 일일 리마인드 배치 조회 성능 최적화.
  - 복합 인덱스 `(status, -created_at)`: 관리자 대시보드 상태 필터 + 최신순 정렬 쿼리 최적화.
- **`ApplicationStatusHistory`**: 이전 상태, 신규 상태, 처리자(`changed_by`), 사유(`note`), 변경 시각을 기록하는 불변 감사 로그.

### 데이터 무결성
- **조건부 유니크 제약**: PostgreSQL `UniqueConstraint(fields=["course", "email"], condition=~Q(status="CANCELED"), name="unique_active_application_per_course_email")`를 적용해 동일 과정 중복 신청을 DB 레벨에서 차단하면서도, 취소(`CANCELED`)된 신청자는 동일 과정에 재신청할 수 있게 설계했습니다. 취소 건을 활성 상태로 복구할 때 충돌이 발생하면 `IntegrityError`를 감지해 500 대신 400 응답을 반환합니다.
- **이메일 정규화 및 접수번호 충돌 재시도**: `Application.save()`에서 이메일을 소문자·공백 제거로 정규화해 모든 진입 경로(API, Admin, 커맨드)의 대소문자 중복을 차단하고, 자동 생성 접수번호 충돌 시 세이브포인트(`transaction.atomic()`) 기반으로 최대 5회 재시도합니다.
- **한국 표준시(KST) 통일**: `TIME_ZONE = "Asia/Seoul"`, `USE_TZ = True` 환경에서 모든 날짜 비교·파일명은 `timezone.localdate()`, 내보내기 일시는 `timezone.localtime()`으로 통일했습니다.

### 추적성 및 보안
- **동시성 제어**: API `partial_update`와 Django Admin 단건/일괄 상태 변경 모두 `transaction.atomic()` 내 `select_for_update()`로 행 잠금을 획득한 뒤 최신 DB 상태를 기준으로 이력을 기록하고 변경된 필드만 저장합니다.
- **접근 제어 및 쓰로틀링**: 신청 목록·상세·수정·삭제·내보내기·일괄 메일 발송은 `IsAdminUser`로 보호하고, 공개 엔드포인트(`create`, `lookup`)에는 `AnonRateThrottle`을 적용했습니다.
- **웹·문서 보안**: `landing_view`와 `manage_view`에 `@ensure_csrf_cookie`를 적용하고 모든 상태 변경 Ajax 요청에 `X-CSRFToken`을 포함했습니다. 프론트엔드 동적 렌더링은 `escapeHtml()`로 XSS를 방어하며, CSV/Google Sheets 내보내기 셀 값은 `=`, `+`, `-`, `@`, `\t`, `\r` 접두사에 `'`를 붙여 수식 주입(Formula Injection)을 차단합니다.
- **운영 로그**: `[APP_CREATED]`, `[STATUS_CHANGED]`, `[REMINDER_SENT]`, `[SHEETS_EXPORT]` 접두사로 구조화된 운영 로그를 출력합니다.

### 자동 안내 메일 파이프라인 및 외부 협업
- **이중 알림 구조**: 신청 접수 직후 확인 메일(`confirmation.html`)을 발송하되 `try/except`로 예외를 격리해 메일 장애 시에도 접수 트랜잭션이 롤백되지 않게 구성했습니다.
- **리마인드 멱등성**: `send_due_contact_reminders`는 대상 ID별로 `transaction.atomic()` + `select_for_update()` 잠금을 획득한 뒤 `is_reminder_sent`, `status == "CANCELED"`, `preferred_contact_date != target_date`를 재확인해 중복·오발송을 방지합니다.
- **비파괴 Google Sheets 내보내기 및 CSV 폴백**: Google Sheets 내보내기는 기존 시트를 먼저 `clear()`하지 않고 `worksheet.update(values=rows, range_name="A1")`로 덮어쓴 뒤 남는 하단 행만 `batch_clear()`로 정리합니다. 인증 환경변수(`GOOGLE_SHEET_ID`, 서비스 계정 키)가 없는 로컬 환경에서는 500 대신 400 안내 메시지를 반환하며 CSV 다운로드로 즉시 대체할 수 있습니다.

---

## 5. AWS 배포 아키텍처 구성 계획 (우대 과제)

실서비스 운영 시 가용성, 보안, 배치 안정성을 확보하기 위한 AWS 아키텍처 구성안입니다.

```mermaid
flowchart LR
    User["사용자 / 관리자 브라우저"] --> R53["Amazon Route 53 (DNS)"]
    R53 --> CF["Amazon CloudFront"]
    CF --> S3["Amazon S3 (정적 파일)"]
    CF --> ALB["Application Load Balancer (/api/health/ 체크)"]

    subgraph VPC["AWS VPC (Public / Private Subnets)"]
        ALB --> App["ECS Fargate / EC2 Docker (Nginx + Gunicorn + Django)"]
        App --> RDS["Amazon RDS for PostgreSQL 16 (Multi-AZ)"]
        App --> SM["AWS Secrets Manager (DB/SMTP/Google 키)"]
        EB["EventBridge Scheduler (매일 09:00 KST)"] --> Task["ECS RunTask (send_contact_reminders)"]
        Task --> RDS
        Task --> SES["Amazon SES (트랜잭션/리마인드 메일)"]
        App --> SES
        App --> CW["Amazon CloudWatch Logs & Alarms"]
        Task --> CW
    end
```

| AWS 서비스 | 선정 이유 및 운영 고려사항 |
| --- | --- |
| **Route 53 + CloudFront + S3** | 커스텀 도메인 라우팅, HTTPS(ACM) 종단, 정적 자산(`collectstatic`) 엣지 캐싱으로 앱 서버 부하 분산 |
| **ALB (`/api/health/`)** | 무중단 배포 및 장애 인스턴스 자동 격리, Private Subnet의 앱 컨테이너로만 트래픽 전달 |
| **ECS Fargate (또는 EC2 Docker)** | 기존 `Dockerfile` 그대로 컨테이너 배포, Nginx + Gunicorn 워커 구성으로 동시 요청 처리 |
| **RDS for PostgreSQL 16 (Multi-AZ)** | 조건부 유니크 제약·`select_for_update()` 호환성 유지, 자동 백업(PITR) 및 Multi-AZ 장애 조치 |
| **EventBridge Scheduler + ECS RunTask** | 매일 09:00 KST에 `python manage.py send_contact_reminders` 단발성 배치 실행, `select_for_update()` 기반 중복 실행 안전 |
| **Amazon SES** | 높은 메일 도달률 및 발송량/반송률 모니터링, 기존 SMTP 환경변수(`EMAIL_HOST*`)만으로 즉시 전환 가능 |
| **Secrets Manager + CloudWatch** | `.env` 대신 암호화된 시크릿 주입, 보안 그룹 최소 권한 분리, `[APP_CREATED]`/`[REMINDER_SENT]` 로그 기반 지표·알람 구성 |

---

## 6. AI 코딩 보조 도구 사용 내역과 활용 이유 (우대 과제)

### 작업 방식
- 프로젝트 착수 시 불변 규약 문서([AGENTS.md](AGENTS.md))와 5단계 구현 명세([docs/prompts/step1.md](docs/prompts/step1.md)~[step5.md](docs/prompts/step5.md))를 먼저 정의했습니다.
- 각 단계마다 에이전트에 구현을 위임한 뒤 자동화 테스트(`manage.py test`)와 커맨드/API 실동작 검증을 게이트로 통과시키고, 구현 이후 교차 코드 리뷰를 통해 동시성·보안 취약점을 별도로 점검·보완했습니다.

### AI 활용 영역
- Docker Compose / Django 5 / DRF / `drf-spectacular` 초기 보일러플레이트 구성
- DRF Serializer 검증 로직, ViewSet 액션, HTML 이메일 템플릿 및 관리 커맨드 초안 작성
- Tailwind CSS + Vanilla JS 기반 반응형 랜딩/대시보드 마크업 및 자동화 테스트 케이스 작성

### 직접 설계·검수 및 보완한 영역
- **권한 및 보안 경계**: 비인증 사용자의 신청 목록 조회 차단(`IsAdminUser`), 접수번호+이메일 `POST` 단건 조회 응답 필드 최소화, CSRF 쿠키 보장(`@ensure_csrf_cookie`), `escapeHtml()` XSS 방어, CSV/Sheets 수식 주입 방어(`sanitize_spreadsheet_value`), 이력 Admin 불변성 강제.
- **데이터 정합성 및 동시성**: PostgreSQL 조건부 유니크 제약(`condition=~Q(status="CANCELED")`) 및 취소 건 복구 충돌 400 처리, `select_for_update()` 기반 상태 변경/리마인드 발송 멱등성(연락 가능일 재확인 포함), 접수번호 충돌 세이브포인트 재시도.
- **운영 예외 처리**: KST 기준 날짜 통일(`timezone.localdate`/`localtime`), Daum 우편번호 API 장애 시 직접 입력 폴백, Google Sheets 비파괴 업데이트(`update` 후 잔여 행 `batch_clear`) 및 키 미설정 시 400 안내 + CSV 폴백.
