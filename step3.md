`AGENTS.md` 규약에 따라 관리자 전용 신청 관리 대시보드(`GET /manage/`), 상태 변경 이력 타임라인, 그리고 Django Admin 설정을 구현해줘.

[구현 요구사항]
1. 관리자 전용 페이지 뷰 (`applications/views.py`)
   - `manage_view`에 `@staff_member_required(login_url='/admin/login/')`과 `@ensure_csrf_cookie`를 함께 적용해 첫 방문 시에도 `csrftoken` 쿠키가 발급되도록 해.
   - 초기 렌더링용 전체 건수 및 상태별(`RECEIVED`, `IN_REVIEW`, `COMPLETED`) 요약 통계를 컨텍스트로 전달하고 `applications/manage.html`을 렌더링해.

2. 관리자 대시보드 UI & 비동기 CRUD (`applications/templates/applications/manage.html`)
   - Tailwind CSS CDN 기반 반응형 관리자 테이블 및 툴바 레이아웃으로 구성해.
   - 사용자 입력값을 `innerHTML`로 렌더링할 때는 반드시 `escapeHtml()` 유틸을 통과시켜 XSS를 방어하고, 모든 상태 변경 요청(`PATCH`, `DELETE`, `POST`)에 `X-CSRFToken` 헤더를 포함해.
   - **상단 요약 카드**: 전체 신청, 접수(RECEIVED), 확인중(IN_REVIEW), 완료(COMPLETED) 건수를 뱃지 형태로 표시해. 상태 변경·삭제 후 통계 갱신 시 필터링된 목록이 아닌 필터 없는 전체 `GET /api/v1/applications/` 기준으로 정확한 건수를 다시 계산해.
   - **운영 액션 툴바**: 우측 상단에 **[오늘 연락 대상 메일 발송]**, **[CSV 다운로드]**, **[Google Sheets로 내보내기]** 버튼 3개를 배치하고 `AGENTS.md`의 엔드포인트(`POST /api/v1/applications/send-reminders/`, `GET /api/v1/applications/export-csv/`, `POST /api/v1/applications/export-sheets/`)에 연결해.
     - `[CSV 다운로드]`와 `[Google Sheets로 내보내기]`는 현재 선택된 `status`, `search` 쿼리 파라미터를 함께 전달해.
     - Step 4 구현 전이라도 요청 실패 시 페이지가 깨지지 않고 토스트 알림으로 에러 메시지를 표시하도록 방어해.
   - **필터 및 검색 바**: 상태 필터 드롭다운(전체/접수/확인중/완료/취소)과 이름/이메일/접수번호 검색창을 두고, 검색 입력에는 300ms 디바운스를 적용해 `GET /api/v1/applications/?status=...&search=...`로 목록을 갱신해. 조회 결과가 0건이면 테이블 내에 "조건에 맞는 신청 내역이 없습니다." 빈 상태 행을 표시해.
   - **신청 목록 테이블**: 접수번호(`receipt_number`), 신청일시, 교육명, 이름, 이메일, 주소, 연락 가능 날짜, 리마인드 메일 발송 여부(`is_reminder_sent` 뱃지: 발송완료/미발송), 상태 즉시 변경 드롭다운, 관리 버튼(상세·수정 / 삭제)을 표시해.
   - **즉시 상태 변경**: 각 드롭다운에 `data-prev-status`를 유지하고 변경 시 `PATCH /api/v1/applications/<id>/`를 호출해. 성공 시 `data-prev-status`·상단 통계·토스트를 갱신하고, 실패(400 중복 활성 신청 등) 시 에러 토스트를 띄운 뒤 드롭다운 값을 `data-prev-status`로 롤백해.
   - **상세 수정 & 이력 모달**:
     - [상세·수정] 클릭 시 `GET /api/v1/applications/<id>/`를 호출해 모달을 열고 `applicant_name`, `email`, `address`, `preferred_contact_date`, `status`, `admin_memo` 수정 폼을 채워. 모달은 `ESC` 키나 배경 오버레이 클릭으로도 닫히게 해.
     - 모달 하단 **"상태 변경 이력"** 영역에 `status_histories` 배열을 순회하여 변경 시각, 상태 전이(`이전상태 → 변경상태`), 처리자 계정명(`changed_by_username` 또는 `시스템/신청자`), 비고를 타임라인 리스트로 표시해.
     - 모달 내 저장(`PATCH`) 성공 시 목록·상단 통계·모달 내 상태 변경 이력 타임라인을 즉시 갱신하고, 실패(400) 시 모달 내 에러 배너에 사유를 표시해.
   - **삭제 처리**: [삭제] 클릭 시 확인 다이얼로그 후 `DELETE /api/v1/applications/<id>/`를 호출하고 목록과 상단 통계를 갱신해.

3. Django Admin 등록 (`applications/admin.py`)
   - `ApplicationStatusHistory`를 `ApplicationAdmin`의 읽기 전용 `TabularInline`으로 연결해.
   - `CourseAdmin`, `ApplicationAdmin`에 `list_display`, `list_filter`, `search_fields`를 설정해.
   - `ApplicationAdmin.save_model()`을 오버라이드해 단건 수정 시 `status`가 변경되었으면 `ApplicationStatusHistory` 레코드(`changed_by=request.user`, `note="Django Admin 수정"`)를 자동 생성해.
   - 일괄 상태 변경 Admin Action(`확인중으로 변경`, `완료로 변경`) 실행 시에도 상태가 실제로 바뀐 건에 대해 `ApplicationStatusHistory` 레코드가 함께 기록되도록 구현해.

[에이전트 자가 검증]
1. `applications/tests.py`에 관리자 페이지 및 Admin 이력 테스트를 추가해:
   - 비로그인 상태에서 `GET /manage/` 요청 시 `/admin/login/`으로 302 리다이렉트되는지 확인.
   - 관리자 계정 로그인 후 `GET /manage/` 요청 시 200 OK와 `csrftoken` 쿠키가 발급되는지 확인.
   - Django Admin 단건 수정(`save_model`)과 일괄 상태 변경 액션 실행 시 `ApplicationStatusHistory` 레코드가 정상 생성되는지 확인.
2. `docker compose exec web python manage.py test` 실행 후 전체 통과 확인.