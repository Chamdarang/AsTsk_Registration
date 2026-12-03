`AGENTS.md` 규약에 따라 연락 가능 날짜 기준 자동 안내 메일 파이프라인, 수동 발송 API, CSV 다운로드, Google Spreadsheet API 내보내기 기능을 구현해줘.

[구현 요구사항]
1. HTML 이메일 템플릿 및 발송 서비스 (`applications/templates/emails/`, `applications/services/mail_service.py`)
   - `applications/templates/emails/confirmation.html` (신청 접수 완료 및 발급된 `receipt_number`, 희망 연락 가능 날짜 안내)과 `reminder.html` (연락 가능일 도래 사전 안내) 템플릿을 작성해.
   - `mail_service.py`에서는 `EmailMultiAlternatives`와 `strip_tags`를 사용해 HTML과 Plain Text 멀티파트 메일을 발송해.
   - `send_application_confirmation(application)`:
     - 신청 접수 직후 호출되며, 메일 서버 장애가 발생하더라도 예외를 로깅만 하고 신청 접수 트랜잭션 자체는 롤백되지 않도록 격리해.
     - `ApplicationViewSet.perform_create`에서 이 함수를 호출하도록 연결해.
   - `send_due_contact_reminders(target_date=None)`:
     - `target_date`(기본값: `timezone.localdate()`)와 `preferred_contact_date`가 일치하고, `is_reminder_sent=False`이며, `status != 'CANCELED'`인 신청 건을 조회해 안내 메일을 발송해.
     - **멱등성 보장**: 각 신청 건마다 `transaction.atomic()` 및 `select_for_update()`로 행 잠금을 걸어 발송 성공 시 `is_reminder_sent=True`, `reminder_sent_at=timezone.now()`를 기록해 중복 발송을 원천 차단하고 `[REMINDER_SENT]` 로그를 남겨.
     - 처리 결과 `{"sent_count": N, "failed_count": M}` 딕셔너리를 반환해.

2. CLI 스케줄링 커맨드 (`applications/management/commands/send_contact_reminders.py`) & 메일 백엔드 자동 전환
   - `python manage.py send_contact_reminders` 실행 시 `send_due_contact_reminders()`를 호출해 처리 건수를 표준 출력으로 리포트해.
   - `--date YYYY-MM-DD` 옵션을 지원해 특정 날짜 기준으로도 수동 실행·검수할 수 있게 해.
   - `config/settings.py`에서 `EMAIL_HOST_USER` 환경변수가 비어있으면 자동으로 `django.core.mail.backends.console.EmailBackend`를 사용해 로컬 검수 시 콘솔에서 메일 본문을 즉시 확인할 수 있게 설정해.

3. 관리자 액션 API 3종 (`applications/views.py`, `applications/services/sheets_service.py`)
   - `POST /api/v1/applications/send-reminders/` (`IsAdminUser`):
     - `send_due_contact_reminders()`를 호출하고 `{"sent_count": N, "failed_count": M}` JSON을 반환해. `manage.html`의 **[오늘 연락 대상 메일 발송]** 버튼과 연결해 토스트 알림 및 목록 자동 갱신을 처리해.
   - `GET /api/v1/applications/export-csv/` (`IsAdminUser`):
     - 현재 쿼리파라미터(`?status=`, `?search=`)가 반영된 신청 목록을 `utf-8-sig`(Excel 한글 깨짐 방지 BOM 포함) CSV 스트림(`Content-Disposition: attachment; filename="applications_YYYYMMDD.csv"`)으로 반환하고 `manage.html`의 **[CSV 다운로드]** 버튼과 연결해.
   - `POST /api/v1/applications/export-sheets/` (`IsAdminUser`) & `sheets_service.py`:
     - `gspread`와 `google-auth`를 사용해 서비스 계정 키(`GOOGLE_SERVICE_ACCOUNT_FILE` 경로 또는 `GOOGLE_SERVICE_ACCOUNT_JSON` 문자열)로 인증하고 `GOOGLE_SHEET_ID` 스프레드시트의 첫 번째 워크시트에 헤더(`['접수번호', '신청일시', '교육명', '이름', '이메일', '주소', '연락가능일', '상태', '리마인드메일발송', '관리자메모']`)와 현재 필터링된 신청 목록을 일괄 기록한 뒤 시트 URL을 반환해 (`[SHEETS_EXPORT]` 로그 기록).
     - 로컬 검수 환경에서 Google 인증 환경변수가 설정되지 않은 경우, 500 에러 대신 명확한 안내 메시지(`"Google Sheets 인증 키가 설정되지 않았습니다. .env 설정 또는 CSV 다운로드를 이용해주세요."`)와 함께 400 응답을 반환해. `manage.html`의 **[Google Sheets로 내보내기]** 버튼과 연결해.

4. 테스트 보강 (`applications/tests.py`)
   - `send_contact_reminders` 커맨드를 두 번 연속 실행했을 때 첫 번째 실행에서만 시드 데이터의 당일 대상 건이 발송되고 두 번째 실행에서는 `sent_count == 0`이 되는 멱등성 테스트와 CSV 다운로드(200) 테스트를 추가하고 통과시켜줘.