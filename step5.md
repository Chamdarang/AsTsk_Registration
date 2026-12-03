제출 전 전체 코드·환경 설정을 최종 점검하고, 평가자가 프로젝트의 설계 의도와 실행 방법을 한눈에 파악할 수 있도록 루트 경로의 `README.md`를 완성해줘.

[구현 요구사항]
1. 최종 점검
   - `.env.example`에 모든 환경변수(`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `GOOGLE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE`)가 주석과 함께 정리되어 있는지 확인해.
   - `.gitignore`에 `.env`, `db.sqlite3`, `__pycache__/`, `*.pyc`, `*credentials*.json`이 포함되어 있는지 확인해.
   - `python manage.py test`를 실행해 모든 단위 테스트가 통과하는지 확인해.

2. `README.md` 작성 (과제 필수 및 우대 항목 전체 포함)
   - **1. 프로젝트 개요**: 교육 서비스 핵심 흐름("교육 소개 → 신청 접수 → 신청 관리")과 실서비스 운영을 고려한 설계 목표.
   - **2. 주요 기능 및 화면 구성**:
     - 사용자 랜딩 페이지(`/`): 교육 소개, 주차별 커리큘럼, Ajax 비동기 신청, 접수번호+이메일 내 신청 조회 모달.
     - 관리자 전용 대시보드(`/manage/`): 상태별 통계, 비동기 필터/검색, 즉시 상태 변경, 상태 변경 이력 타임라인 모달, 수동 리마인드 메일 트리거, CSV 다운로드, Google Sheets 내보내기.
     - 전체 REST API 명세표 및 Swagger 문서(`http://localhost:8000/api/docs/`) 안내.
   - **3. 실행 방법 (Quick Start)**:
     - Docker Compose 원클릭 실행 가이드 (`git clone` → `.env.example` 복사 → `docker-compose up --build`, 자동 시드 데이터 및 기본 관리자 계정 `admin` / `admin1234!` 안내).
     - 로컬 가상환경 실행 및 주요 커맨드(`seed_data`, `send_contact_reminders --date YYYY-MM-DD`, `test`) 실행 방법.
   - **4. 데이터 모델 및 운영 설계 의도**:
     - ERD 및 복합 인덱스 `(preferred_contact_date, is_reminder_sent)`, `(status, -created_at)` 설계 이유.
     - 조건부 유니크 제약(`condition=~Q(status="CANCELED")`) 기반 중복 신청 방지 및 취소 후 재신청 허용 설계.
     - `ApplicationStatusHistory` 감사 로그를 통한 상태 전이 추적성 확보.
     - 연락 가능일 기준 2단계 메일 파이프라인 및 `transaction.atomic()` + `select_for_update()` 기반 중복 발송 방지(멱등성) 설계.
   - **5. AWS 배포 아키텍처 구성 계획 (우대 과제)**:
     - 실서비스 운영 환경의 고가용성, 트래픽 분리, 배치 자동화를 반영한 Mermaid 아키텍처 다이어그램(Route53, CloudFront + S3, ALB, EC2 Docker/ECS, RDS for PostgreSQL Multi-AZ, EventBridge Scheduler, Amazon SES)과 각 서비스 선정 이유.
   - **6. AI 코딩 보조 도구 사용 내역과 활용 이유 정리 (우대 과제)**:
     - 활용 도구 및 영역: 초기 보일러플레이트(Docker Compose, DRF Serializer), Tailwind 반응형 UI 마크업, 테스트 케이스 초안 작성을 통한 구현 속도 향상.
     - 직접 설계·검수 및 보완한 영역: 비인증 사용자의 신청 데이터 열람 차단 권한 분리, 동시 요청 방어를 위한 DB 조건부 유니크 제약 및 `select_for_update()` 행 잠금, 외부 키 미설정 환경의 콘솔 메일·CSV 폴백 처리 등 실운영 안정성 검증 내역 정리.
