`AGENTS.md` 규약에 따라 교육 소개 랜딩 페이지(`GET /`), Ajax 비동기 신청 폼, 그리고 접수번호 기반 내 신청 조회 모달을 구현해줘.

[구현 요구사항]
1. 정적 에셋 및 뷰 (`static/images/default-course.svg`, `applications/views.py`)
   - 외부 이미지 링크가 깨지거나 오프라인 환경이어도 시각적으로 완성도 있게 보이도록 깔끔한 교육 배너용 `static/images/default-course.svg` 파일을 직접 생성해.
   - `landing_view`에 `@ensure_csrf_cookie`를 적용해 첫 방문 시에도 `csrftoken` 쿠키가 발급되도록 해.
   - `is_active=True`인 `Course` 목록을 조회하여, JSON 직렬화 가능한 리스트(`courses_data`)와 한국 표준시 오늘 날짜(`today = timezone.localdate().isoformat()`)를 컨텍스트로 `applications/landing.html`에 전달해.

2. 반응형 랜딩 페이지 UI (`applications/templates/applications/landing.html`)
   - Tailwind CSS CDN을 사용해 모바일·태블릿·데스크톱 반응형 레이아웃으로 구성해.
   - 과정 목록 데이터는 반드시 `{{ courses_data|json_script:"courses-data" }}`로 안전하게 전달해 (인라인 `<script>`에 `|safe`로 직접 출력 금지).
   - **상단 네비게이션 바**: 서비스 브랜드명(히어로스쿨 교육 신청 센터), 우측에 **[내 신청 조회]** 버튼과 관리자 바로가기(`/manage/`) 링크를 배치해.
   - **Section 1 (히어로 섹션)**: 선택된 교육의 교육명(`title`), 한 줄 소개(`subtitle`), 대표 이미지(`thumbnail_url` 또는 `/static/images/default-course.svg` 폴백), "지금 교육 신청하기" 스크롤 이동 버튼을 배치해. 복수 과정이 있을 경우 상단에 과정 전환 탭 버튼을 제공하고, 탭 변경 시 히어로·커리큘럼 영역뿐 아니라 하단 신청 폼의 `course` 선택값도 자동 동기화해.
   - **Section 2 (교육 상세 소개 & 커리큘럼)**: `description`과 `curriculum` JSON 데이터를 주차별 카드 형태로 명확히 렌더링해.
   - **Section 3 (교육 신청 폼)**:
     - 입력 필드: 교육 과정 선택(`course`), 이름(`applicant_name`), 이메일(`email`), 기본 주소(`address`), 상세 주소(`address_detail`, 선택 입력), 연락 가능 날짜(`preferred_contact_date`, `<input type="date" min="{{ today }}">` 적용 — JS `toISOString()` 사용 금지), 개인정보 수집·이용 동의 체크박스.
     - 기본 주소 입력란 옆에는 Daum(Kakao) 우편번호 검색 API(`https://t1.daumcdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js`)를 연동한 **[주소 검색]** 버튼을 배치하되, 오프라인·차단 환경에서도 직접 입력할 수 있도록 `readonly`를 걸지 마. 클릭 시 `typeof daum === 'undefined'`이면 크래시 없이 "주소 검색 서비스를 불러올 수 없습니다. 주소를 직접 입력해 주세요." 인라인 안내를 표시해.

3. Ajax 비동기 처리 (인라인 Vanilla JS)
   - 사용자 입력값을 `innerHTML`로 렌더링할 때는 반드시 `escapeHtml()` 유틸을 통과시켜 XSS를 방어해.
   - **교육 신청 제출**:
     - `submit` 이벤트를 가로채어 페이지 새로고침 없이 `POST /api/v1/applications/`로 JSON 요청을 전송해 (`X-CSRFToken` 헤더 포함).
     - 전송 전 이전 필드 에러 메시지와 전역 알림 배너를 모두 초기화하고, `address`와 `address_detail`을 공백으로 합쳐(`trim()`) `address` 필드로 전송해.
     - 전송 중에는 제출 버튼을 비활성화하고 로딩 상태("신청 접수 중...")를 표시해 중복 제출을 방지해.
     - 성공(201) 시: 폼 영역을 신청 완료 요약 카드(발급된 `receipt_number` 강조 표시 + 복사 버튼, 신청 과정명, 신청자명, 선택한 연락 가능 날짜, "추가 신청하기" 리셋 버튼)로 전환해.
     - 실패(400) 시: 백엔드 DRF가 반환한 필드별 에러 및 `non_field_errors`를 각 입력 필드 하단에 빨간색 인라인 텍스트로 표시해.
     - 그 외 오류(`429`, `403`, `500`, 네트워크 오류) 시: 폼 상단 전역 알림 영역에 명확한 안내 메시지를 표시해.
   - **내 신청 조회 모달**:
     - 헤더의 **[내 신청 조회]** 버튼 클릭 시 모달을 열고, 접수번호(`receipt_number`)와 이메일(`email`)을 입력받아 `POST /api/v1/applications/lookup/`을 비동기 호출해.
     - 조회 성공 시 현재 진행 상태 뱃지(`접수` / `확인중` / `완료` / `취소`), 교육 과정명, 신청자명, 희망 연락 가능 날짜를 모달 내에 표시하고, 실패(404) 시 안내 에러 메시지를 표시해.

[에이전트 자가 검증]
1. `applications/tests.py`에 랜딩 페이지 뷰 테스트를 추가해:
   - `GET /` 응답이 200 OK이고 `TemplateSyntaxError` 없이 정상 렌더링되는지 확인.
   - 응답 쿠키에 `csrftoken`이 포함(`@ensure_csrf_cookie` 동작)되어 있는지 확인.
   - `static/images/default-course.svg` 파일이 실제로 존재하는지 확인.
2. `docker compose exec web python manage.py test`를 실행해 기존 테스트와 추가 테스트 모두 통과하는지 확인.