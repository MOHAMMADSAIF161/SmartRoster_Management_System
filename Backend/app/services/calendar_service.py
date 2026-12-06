
import os
import requests

from datetime import date
from functools import lru_cache
from sqlalchemy import text
from sqlalchemy.orm import Session
from dotenv import load_dotenv

load_dotenv()

API_URL = "https://calendarific.com/api/v2/holidays"
API_KEY = os.getenv("CALENDARIFIC_API_KEY")

WEEKDAY_COLUMNS = {
    0: "operates_monday",
    1: "operates_tuesday",
    2: "operates_wednesday",
    3: "operates_thursday",
    4: "operates_friday",
    5: "operates_saturday",
    6: "operates_sunday",
}


def get_operating_calendars(db: Session):
    query = text("""
        SELECT
            brand_process_id,
            operates_monday,
            operates_tuesday,
            operates_wednesday,
            operates_thursday,
            operates_friday,
            operates_saturday,
            operates_sunday,
            public_holiday_policy
        FROM brand_process_calendars
        WHERE is_active = TRUE
    """)

    rows = db.execute(query).mappings().all()

    return {
        row["brand_process_id"]: dict(row)
        for row in rows
    }


@lru_cache(maxsize=10)
def fetch_india_holidays(year: int):
    if not API_KEY:
        raise RuntimeError(
            "CALENDARIFIC_API_KEY is missing from Backend/.env"
        )

    params = {
        "api_key": API_KEY,
        "country": "IN",
        "year": year,
        "type": "national",
    }

    try:
        response = requests.get(
            API_URL,
            params=params,
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        if data.get("meta", {}).get("code") != 200:
            raise RuntimeError(
                data.get("meta", {}).get(
                    "error_detail",
                    "Calendarific API request failed"
                )
            )

        holidays = data.get("response", {}).get("holidays", [])

        return {
            date.fromisoformat(item["date"]["iso"]): item["name"]
            for item in holidays
            if item.get("date", {}).get("iso")
        }

    except requests.RequestException as exc:
        raise RuntimeError(
            f"Could not fetch India public holidays: {exc}"
        ) from exc


def get_public_holidays(
    db: Session,
    start_date: date,
    end_date: date
):
    holidays = fetch_india_holidays(start_date.year)

    return {
        holiday_date: holiday_name
        for holiday_date, holiday_name in holidays.items()
        if start_date <= holiday_date <= end_date
    }


def is_process_operating(
    calendar: dict,
    target_date: date,
    is_public_holiday: bool = False
) -> bool:

    if not calendar:
        return False

    # Saturday and Sunday are company-wide weekly holidays
    if target_date.weekday() in (5, 6):
        return False

    # Apply India-wide national holiday policy
    if is_public_holiday:
        if calendar["public_holiday_policy"] != "OPERATE":
            return False

    column = WEEKDAY_COLUMNS[target_date.weekday()]

    return bool(calendar[column])
