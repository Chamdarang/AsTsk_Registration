import json
import logging
from pathlib import Path
from typing import Iterable

import gspread
from django.conf import settings
from django.utils import timezone
from google.oauth2.service_account import Credentials

from applications.models import Application

logger = logging.getLogger("applications")

EXPORT_HEADERS = [
    "접수번호",
    "신청일시",
    "교육명",
    "이름",
    "이메일",
    "주소",
    "연락가능일",
    "상태",
    "리마인드메일발송",
    "관리자메모",
]

GOOGLE_SHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

MISSING_CONFIG_MESSAGE = (
    "Google Sheets 인증 키가 설정되지 않았습니다. .env 설정 또는 CSV 다운로드를 이용해주세요."
)


class GoogleSheetsConfigError(Exception):
    """Google Sheets 연동 환경변수 또는 인증 키가 설정되지 않은 경우 발생하는 예외."""


class GoogleSheetsAPIError(Exception):
    """외부 Google Sheets API 호출 중 오류가 발생한 경우 발생하는 예외."""


def sanitize_spreadsheet_value(value: object) -> str:
    """CSV/Google Sheets 수식 주입(Formula Injection)을 방지하기 위해 위험 접두사를 이스케이프한다."""
    text = "" if value is None else str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


def format_application_export_row(app: Application) -> list[str]:
    created_kst = timezone.localtime(app.created_at).strftime("%Y-%m-%d %H:%M:%S")
    raw_row = [
        app.receipt_number,
        created_kst,
        app.course.title,
        app.applicant_name,
        app.email,
        app.address,
        app.preferred_contact_date.isoformat(),
        app.get_status_display(),
        "발송완료" if app.is_reminder_sent else "미발송",
        app.admin_memo or "",
    ]
    return [sanitize_spreadsheet_value(cell) for cell in raw_row]


def _load_google_credentials() -> Credentials:
    service_account_file = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()
    service_account_json = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()

    if service_account_file:
        key_path = Path(service_account_file)
        if not key_path.is_file():
            raise GoogleSheetsConfigError(MISSING_CONFIG_MESSAGE)
        try:
            return Credentials.from_service_account_file(
                str(key_path),
                scopes=GOOGLE_SHEETS_SCOPES,
            )
        except Exception as exc:
            logger.error("Invalid Google service account file: %s", exc)
            raise GoogleSheetsConfigError(MISSING_CONFIG_MESSAGE) from exc

    if service_account_json:
        try:
            info = json.loads(service_account_json)
            return Credentials.from_service_account_info(
                info,
                scopes=GOOGLE_SHEETS_SCOPES,
            )
        except Exception as exc:
            logger.error("Invalid Google service account JSON: %s", exc)
            raise GoogleSheetsConfigError(MISSING_CONFIG_MESSAGE) from exc

    raise GoogleSheetsConfigError(MISSING_CONFIG_MESSAGE)


def export_applications_to_sheets(applications: Iterable[Application]) -> dict[str, object]:
    """신청 목록을 Google Sheets 첫 번째 워크시트에 일괄 내보낸다."""
    sheet_id = getattr(settings, "GOOGLE_SHEET_ID", "").strip()
    if not sheet_id:
        raise GoogleSheetsConfigError(MISSING_CONFIG_MESSAGE)

    credentials = _load_google_credentials()

    app_list = list(applications)
    rows = [EXPORT_HEADERS] + [format_application_export_row(app) for app in app_list]

    try:
        client = gspread.authorize(credentials)
        spreadsheet = client.open_by_key(sheet_id)
        worksheet = spreadsheet.sheet1
        prev_row_count = len(worksheet.get_all_values())
        worksheet.update(values=rows, range_name="A1")
        if prev_row_count > len(rows):
            start_clear_row = len(rows) + 1
            end_col = gspread.utils.rowcol_to_a1(1, len(EXPORT_HEADERS)).rstrip("1")
            worksheet.batch_clear([f"A{start_clear_row}:{end_col}{prev_row_count}"])
        spreadsheet_url = spreadsheet.url or f"https://docs.google.com/spreadsheets/d/{sheet_id}"
    except Exception as exc:
        logger.exception("[SHEETS_EXPORT_FAILED] sheet_id=%s error=%s", sheet_id, exc)
        raise GoogleSheetsAPIError(
            "Google Sheets API 연동 중 오류가 발생했습니다. 인증 권한 및 스프레드시트 공유 설정을 확인해주세요."
        ) from exc

    exported_count = len(app_list)
    logger.info(
        "[SHEETS_EXPORT] sheet_id=%s exported_count=%d url=%s",
        sheet_id,
        exported_count,
        spreadsheet_url,
    )
    return {
        "spreadsheet_url": spreadsheet_url,
        "exported_count": exported_count,
    }
