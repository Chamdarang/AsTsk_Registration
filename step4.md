`AGENTS.md` 규약에 따라 연락 가능 날짜 기준 자동 안내 메일 파이프라인, 수동 발송 API, CSV 다운로드, Google Spreadsheet API 내보내기 기능을 구현해줘.

[구현 요구사항]
1. HTML 이메일 템플릿 및 발송 서비스 (`applications/templates/emails/`, `applications/services/mail_service.py`)
   - `applications/templates/emails/confirmation.html` (신청 접수 완료, 발급된 `receipt_number`, 과정명, 희망 연락 가능 날짜 안내)과 `reminder.html` (연락 가능일 도래 사전 안내) 템플릿을 작성해.
   - `mail_service.py`에서는 `EmailMultiAlternatives`와 `strip_tags`를 사용해 HTML과 Plain Text 멀티파트 메일을 발송해.
   - `send_application_confirmation(application)`:
     - 신청 접수 직후 호출되며, 메일 서버 장애가 발생하더라도 예외를 로깅만 하고 신청 접수 트랜잭션 자체는 롤백되지 않도록 `try/except`로 격리해.
     - `ApplicationViewSet.perform_create`에서 이 함수를 호출하도록 연결해.
   - `send_due_contact_reminders(target_date=None)`:
     - `target_date`(기본값: `timezone.localdate()`)와 `preferred_contact_date`가 일치하고, `is_reminder_sent=False`이며, `status != 'CANCELED'`인 신청 ID 목록을 조회해.
     - **멱등성 보장**: 각 ID마다 `transaction.atomic()` 블록 안에서 `Application.objects.select_for_update().select_related('course').get(pk=app_id)`로 행 잠금을 획득한 뒤, **반드시 `if app.is_reminder_sent or app.status == "CANCELED": continue`로 상태를 재확인**해. 발송 성공 시 `is_reminder_sent=True`, `reminder_sent_at=timezone.now()`를 저장하고 `[REMINDER_SENT]` 로그를 남겨. 개별 건 발송 실패 시 예외를 로깅하고 `failed_count`를 증가시킨 뒤 다음 건을 계속 처리해.
     - 최종 결과 `{"sent_count": N, "failed_count": M}` 딕셔너리를 반환해.

2. CLI 스케줄링 커맨드 (`applications/management/commands/send_contact_reminders.py`) & 메일 백엔드 설정
   - `python manage.py send_contact_reminders` 실행 시 `send_due_contact_reminders()`를 호출해 처리 건수(`sent_count`, `failed_count`)를 표준 출력으로 리포트해.
   - `--date YYYY-MM-DD` 옵션을 지원해 특정 날짜 기준으로도 수동 실행·검수할 수 있게 해 (형식 오류 시 `CommandError` 반환).
   - `config/settings.py`에서 `EMAIL_HOST_USER` 환경변수가 비어있으면 자동으로 `django.core.mail.backends.console.EmailBackend`를 사용해 로컬 검수 시 콘솔에서 메일 본문을 즉시 확인할 수 있게 설정해.

3. 관리자 액션 API 3종 (`applications/views.py`, `applications/services/sheets_service.py`)
   - 모든 커스텀 `@action`은 `AGENTS.md` 규약대로 `url_path="send-reminders"`, `url_path="export-csv"`, `url_path="export-sheets"`를 명시해.
   - `export-csv`와 `export-sheets`는 `list`와 동일한 `self.get_queryset()` 필터(`?status=`, `?search=`)를 공통 적용하고, 내보내는 모든 일시(`created_at`)는 반드시 `timezone.localtime()`으로 KST 변환 후 포맷팅해.
   - `POST /api/v1/applications/send-reminders/` (`IsAdminUser`):
     - `send_due_contact_reminders()`를 호출하고 `{"sent_count": N, "failed_count": M}` JSON을 반환해.
     - `manage.html`의 **[오늘 연락 대상 메일 발송]** 버튼 클릭 시 중복 클릭을 방지하기 위해 요청 중 버튼을 비활성화하고, 응답 완료 시 토스트 알림과 목록·통계 자동 갱신을 수행해.
   - `GET /api/v1/applications/export-csv/` (`IsAdminUser`):
     - 필터링된 신청 목록을 `utf-8-sig`(Excel 한글 깨짐 방지 BOM 포함) CSV 스트림(`Content-Disposition: attachment; filename="applications_YYYYMMDD.csv"`, 날짜는 `timezone.localdate()` 기준)으로 반환하고 `manage.html`의 **[CSV 다운로드]** 버튼과 연결해.
   - `POST /api/v1/applications/export-sheets/` (`IsAdminUser`) & `sheets_service.py`:
     - `gspread`와 `google-auth`를 사용해 서비스 계정 키(`GOOGLE_SERVICE_ACCOUNT_FILE` 경로 또는 `GOOGLE_SERVICE_ACCOUNT_JSON` 문자열)로 인증하고 `GOOGLE_SHEET_ID` 스프레드시트의 첫 번째 워크시트를 `worksheet.clear()` 후 키워드 인자 `worksheet.update(values=rows, range_name="A1")`로 일괄 기록해 (`gspread` v6 호환).
     - 헤더는 `['접수번호', '신청일시', '교육명', '이름', '이메일', '주소', '연락가능일', '상태', '리마인드메일발송', '관리자메모']`로 구성하고, 성공 시 스프레드시트 URL과 내보낸 건수를 JSON으로 반환하며 `[SHEETS_EXPORT]` 로그를 남겨.
     - 로컬 검수 환경에서 Google 인증 환경변수(`GOOGLE_SHEET_ID` 또는 서비스 계정 키)가 설정되지 않았거나 키 파일이 없는 경우, 500 에러 대신 명확한 안내 메시지(`"Google Sheets 인증 키가 설정되지 않았습니다. .env 설정 또는 CSV 다운로드를 이용해주세요."`)와 함께 400 응답을 반환해. 외부 Google API 호출 오류 시에도 502 JSON 안내 메시지를 반환하도록 예외를 처리해.
     - `manage.html`의 **[Google Sheets로 내보내기]** 버튼과 연결해 요청 중 버튼 비활성화, 성공 시 새 탭 열기 링크 토스트, 미설정/오류 시 안내 토스트를 띄워줘.

[에이전트 자가 검증]
1. `applications/tests.py`에 아래 케이스를 추가하고 `docker compose exec web python manage.py test` 전체 통과를 확인해:
   - 신청 생성(`POST`) 시 `django.core.mail.outbox`에 접수 확인 메일 1건이 적재되고 HTML 멀티파트(`alternatives`)가 포함되어 있는지 확인.
   - `send_contact_reminders` 2회 연속 실행 시 1회차만 대상 건이 발송(`mail.outbox` 증가 및 `is_reminder_sent=True`)되고 2회차는 `sent_count == 0`인 멱등성 검증.
   - `POST /api/v1/applications/send-reminders/` 관리자 호출 200 OK 확인.
   - `GET /api/v1/applications/export-csv/` 200 OK, `text/csv` 헤더 및 UTF-8 BOM(`\ufeff`) 포함 여부 확인.
   - Google 키 미설정 상태에서 `POST /api/v1/applications/export-sheets/` 호출 시 500이 아닌 400 JSON 안내 메시지 반환 확인.
2. 터미널에서 `docker compose exec web python manage.py send_contact_reminders`를 2회 연속 직접 실행해 1회차 발송 로그(`[REMINDER_SENT]`)와 2회차 0건 출력을 확인해.