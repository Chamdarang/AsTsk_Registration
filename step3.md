`AGENTS.md` 규약에 따라 관리자 전용 신청 관리 대시보드(`GET /manage/`), 상태 변경 이력 타임라인, 그리고 Django Admin 설정을 구현해줘.

[구현 요구사항]
1. 관리자 전용 페이지 뷰 (`applications/views.py`)
   - `manage_view`: `@staff_member_required(login_url='/admin/login/')` 데코레이터를 적용해.
   - 전체 건수 및 상태별(`RECEIVED`, `IN_REVIEW`, `COMPLETED`) 요약 통계를 컨텍스트로 전달해.
   - `applications/manage.html`을 렌더링해.

2. 관리자 대시보드 UI & 비동기 CRUD (`applications/templates/applications/manage.html`)
   - Tailwind CSS 기반 반응형 관리자 테이블 및 툴바 레이아웃으로 구성해.
   - **상단 요약 카드**: 전체 신청, 접수(RECEIVED), 확인중(IN_REVIEW), 완료(COMPLETED) 건수를 뱃지 형태로 표시해.
   - **운영 액션 툴바**: 우측 상단에 **[오늘 연락 대상 메일 발송]**, **[CSV 다운로드]**, **[Google Sheets로 내보내기]** 버튼 3개를 배치해 (각 API 연동 핸들러 포함).
   - **필터 및 검색 바**: 상태 필터 드롭다운(전체/접수/확인중/완료/취소)과 이름/이메일/접수번호 검색창을 두고, 변경 시 `GET /api/v1/applications/?status=...&search=...`를 비동기 호출해 목록을 갱신해.
   - **신청 목록 테이블**: 접수번호(`receipt_number`), 신청일시, 교육명, 이름, 이메일, 주소, 연락 가능 날짜, 리마인드 메일 발송 여부(`is_reminder_sent` 뱃지: 발송완료/미발송), 상태 즉시 변경 드롭다운, 관리 버튼(상세·수정 / 삭제)을 표시해.
   - **즉시 상태 변경**: 행의 상태 드롭다운 변경 시 즉시 `PATCH /api/v1/applications/<id>/`를 호출해 DB를 업데이트하고 상단 통계 카운트와 토스트 알림을 갱신해.
   - **상세 수정 & 이력 모달**:
     - [상세·수정] 클릭 시 `GET /api/v1/applications/<id>/`를 호출해 모달을 열고, `applicant_name`, `email`, `address`, `preferred_contact_date`, `status`, `admin_memo` 수정 폼을 채워.
     - 모달 하단 **"상태 변경 이력"** 영역에 `status_histories` 배열을 순회하여 변경 시각, 상태 전이(`이전상태 → 변경상태`), 처리자 계정명(`changed_by_username` 또는 `시스템/신청자`), 비고를 타임라인 리스트로 표시해.
     - 모달 내 저장(`PATCH`) 성공 시 목록과 모달 내 상태 변경 이력 타임라인을 즉시 갱신해.
   - **삭제 처리**: [삭제] 클릭 시 확인 다이얼로그 후 `DELETE /api/v1/applications/<id>/`를 호출하고 행 및 상단 통계를 갱신해.

3. Django Admin 등록 (`applications/admin.py`)
   - `ApplicationStatusHistory`를 `ApplicationAdmin`의 읽기 전용 `TabularInline`으로 연결해.
   - `CourseAdmin`, `ApplicationAdmin`에 `list_display`, `list_filter`, `search_fields`를 설정하고, 일괄 상태 변경 Admin Action(`확인중으로 변경`, `완료로 변경`) 실행 시에도 `ApplicationStatusHistory` 레코드가 함께 기록되도록 구현해.