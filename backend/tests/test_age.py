from datetime import date

import pytest

from app.services.care import compute_age


@pytest.mark.parametrize(
    ("birth", "today", "years", "months"),
    [
        (date(2020, 3, 10), date(2026, 3, 10), 6, 0),   # exact birthday
        (date(2020, 3, 10), date(2026, 3, 9), 5, 11),   # day before birthday
        (date(2024, 8, 2), date(2026, 12, 21), 2, 4),
        (date(2026, 12, 1), date(2026, 12, 21), 0, 0),  # puppy, under a month
        (date(2026, 1, 31), date(2026, 2, 28), 0, 0),   # 31st: month not complete on Feb 28
        (date(2026, 1, 31), date(2026, 3, 1), 0, 1),
    ],
)
def test_compute_age(birth, today, years, months):
    age = compute_age(birth, today)
    assert (age.years, age.months) == (years, months)
    assert age.total_months == years * 12 + months
    assert age.days_old == (today - birth).days


def test_leap_day_birthday_counts_from_march_first_in_non_leap_years():
    assert compute_age(date(2024, 2, 29), date(2025, 2, 28)).years == 0
    assert compute_age(date(2024, 2, 29), date(2025, 3, 1)).years == 1
    assert compute_age(date(2024, 2, 29), date(2028, 2, 29)).years == 4


def test_born_today():
    age = compute_age(date(2026, 5, 5), date(2026, 5, 5))
    assert (age.years, age.months, age.days_old) == (0, 0, 0)


def test_future_birth_date_rejected():
    with pytest.raises(ValueError):
        compute_age(date(2027, 1, 1), date(2026, 1, 1))
