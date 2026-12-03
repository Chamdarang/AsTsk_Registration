제출 전 전체 코드·환경 설정을 최종 점검하고, 평가자가 프로젝트의 설계 의도와 실행 방법을 빠르게 파악할 수 있도록 루트 경로의 `README.md`를 완성해줘.

[구현 요구사항]
1. 코드·환경 설정 교차 점검
   - `config/settings.py`와 `applications/services/`에서 실제로 참조하는 모든 환경변수를 추출해 `.env.example`과 1:1 대조해 누락 없이 주석과 함께 정리해 (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `POSTGRES_*`, `EMAIL_*`, `DEFAULT_FROM_EMAIL`, `GOOGLE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE`, `GOOGLE_SERVICE_ACCOUNT_JSON`).
   - `.gitignore`에 `.env`, `db.sqlite3`, `__pycache__/`, `*.pyc`, `*credentials*.json`, `*.log`가 포함되어 있는지 확인해.
   - `config/urls.py`와 `applications/urls.py`의 실제 라우팅을 확인해 README에 기재할 API 명세와 100% 일치시켜.
   - 프로젝트 루트에 `step1.md`~`step5.md` 파일이 있다면 `docs/prompts/` 디렉토리로 이동해 루트를 깔끔하게 정리해 (`AGENTS.md`는 루트 유지 또는 함께 이동).

2. `README.md` 작성 (과장된 수식어 없이 사실 기반의 간결한 기술 문서 톤으로 작성)
   - **1. 프로젝트 개요**: 교육 서비스 핵심 흐름("교육 소개 → 신청 접수 → 신청 관리")과 실서비스 운영을 고려한 설계 범위 요약.
   - **2. 사용 기술 및 실행 방법 (Quick Start)**:
     - 기술 스택 요약 (Python 3.11+, Django 5.x, DRF, `drf-spectacular`, PostgreSQL 16, Docker Compose, Tailwind CSS, Vanilla JS).
     - Docker Compose 원클릭 실행 가이드 (`git clone` → `cp .env.example .env` → `docker compose up -d --build`).
     - 기동 시 자동 적재되는 시드 데이터 안내(교육 과정 2개, 당일 리마인드 테스트용 샘플 신청 포함) 및 기본 관리자 계정(`admin` / `admin1234!`).
     - 주요 접속 경로 표:
       - 사용자 랜딩 및 신청 페이지: `http://localhost:8000/`
       - 관리자 전용 대시보드: `http://localhost:8000/manage/`
       - Django Admin: `http://localhost:8000/admin/`
       - Swagger API 문서: `http://localhost:8000/api/docs/`
       - 헬스체크: `http://localhost:8000/api/health/`
     - 주요 관리 커맨드 실행법 (`seed_data`, `send_contact_reminders --date YYYY-MM-DD`, `test`).
   - **3. 주요 기능 및 API 명세**:
     - 사용자 기능: 교육 과정 전환 탭 연동, Daum 우편번호 API 기반 표준 주소 입력(`readonly` 기본 적용 + 스크립트 로드 실패 시 직접 입력 자동 폴백), Ajax 비동기 신청, 접수번호(`APP-YYYYMMDD-XXXX`) + 이메일 기반 `POST` 내 신청 조회 모달.
     - 관리자 기능: 상태별 요약 통계, 디바운스 검색/필터, 즉시 상태 변경(충돌 시 UI 롤백), 상태 변경 이력 타임라인 모달, 오늘 연락 대상 메일 일괄 발송 버튼, CSV(UTF-8 BOM) 다운로드, Google Sheets 내보내기, Django Admin 연동.
     - 전체 REST API 명세표 (Method, Endpoint, 권한, 설명).
   - **4. 데이터 모델 및 운영 설계 의도**:
     - 모델 구조(`Course`, `Application`, `ApplicationStatusHistory`) 및 복합 인덱스 `(preferred_contact_date, is_reminder_sent)`, `(status, -created_at)` 설정 이유.
     - 데이터 무결성: PostgreSQL 조건부 유니크 제약(`condition=~Q(status="CANCELED")`) 기반 중복 신청 차단 및 취소 건 재신청 허용, 모델 레벨 이메일 소문자 정규화, `Course` 삭제 시 이력 보호(`models.PROTECT`).
     - 추적성 및 보안: `ApplicationStatusHistory` 감사 로그, 비인증 사용자 조회 차단(`IsAdminUser`), 공개 API `AnonRateThrottle`, CSRF 쿠키 보장(`@ensure_csrf_cookie`), 프론트엔드 `escapeHtml()` XSS 방어.
     - 자동 안내 메일 파이프라인: 접수 직후 1차 확인 메일(장애 격리) + 연락 가능일 기준 HTML 멀티파트 리마인드 메일, `transaction.atomic()` + `select_for_update()` 잠금 후 상태 재확인 기반 멱등성 보장, SMTP 미설정 시 콘솔 백엔드 자동 전환.
     - 외부 협업 및 폴백: Google Sheets 서비스 계정 단방향 내보내기 및 로컬 무키 검수 환경을 위한 CSV 다운로드 폴백.
   - **5. AWS 배포 아키텍처 구성 계획 (우대 과제)**:
     - 실서비스 운영을 가정한 Mermaid 아키텍처 다이어그램 (Route 53 → CloudFront + S3 → ALB(`/api/health/` 체크) → EC2 Docker / ECS Fargate(Nginx + Gunicorn + Django) → Amazon RDS for PostgreSQL Multi-AZ / EventBridge Scheduler → `send_contact_reminders` → Amazon SES).
     - 각 AWS 서비스 선정 이유와 운영 시 고려사항(보안 그룹 분리, Secrets Manager, 백업/모니터링)을 간결한 표 또는 불릿으로 정리.
   - **6. AI 코딩 보조 도구 사용 내역과 활용 이유 (우대 과제)**:
     - 작업 방식: 공통 규약(`AGENTS.md`)과 단계별 명세(`docs/prompts/step1~5.md`)를 먼저 설계한 뒤 에이전트에 단계적으로 구현을 위임하고, 각 단계별 자가 테스트 및 브라우저 수동 검증 후 커밋 단위로 관리.
     - AI 활용 영역: Docker/Django 초기 보일러플레이트, DRF Serializer, Tailwind 반응형 UI 마크업, 단위 테스트 초안 작성을 통한 단기간 내 구현 범위 확대.
     - 직접 설계·검수 및 보완한 영역: 권한 분리(비인증 조회 차단), DB 조건부 유니크 제약 및 `select_for_update()` 중복 발송 방지, KST 시간대 통일(`timezone.localdate`/`localtime`), 주소 입력 폴백 및 Google 키 미설정 시 400/CSV 폴백 등 실운영 예외 케이스 보완 내역 정리.

[에이전트 자가 검증]
1. `docker compose exec web python manage.py check` 실행 후 오류 0건 확인.
2. `docker compose exec web python manage.py test` 실행 후 전체 테스트 통과 확인.
3. `git status`를 확인해 `.env`, `db.sqlite3`, `*credentials*.json` 등 민감 파일이 추적 대상에 포함되지 않았는지 확인.