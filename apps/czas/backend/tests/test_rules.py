"""Przypadki referencyjne T-xx (TIME_TRACKING_DESIGN.md §6) – liczone co do minuty, bez bazy."""

from datetime import date, time

import pytest

from app.worktime.rules import (
    DayInput,
    RuleError,
    WeekContext,
    check_overlaps,
    compute_day,
    week_warnings,
)

N22 = time(22, 0)


def codes(ws):
    return sorted(w.code for w in ws)


def test_t01_day_with_break():
    assert compute_day(date(2027, 3, 1), time(7), time(16), 30, N22).worked_minutes == 510
    assert compute_day(date(2027, 3, 1), time(7), time(15), 30, N22).worked_minutes == 450


def test_t02_night_shift():
    r = compute_day(date(2027, 1, 12), time(22), time(6), 0, N22)
    assert (r.worked_minutes, r.night_minutes) == (480, 480)


def test_t03_dst_to_winter():
    assert compute_day(date(2026, 10, 24), time(22), time(6), 0, N22).worked_minutes == 540


def test_t04_dst_to_summer():
    assert compute_day(date(2027, 3, 27), time(22), time(6), 0, N22).worked_minutes == 420


def test_night_partial_and_break_from_day_part():
    r = compute_day(date(2027, 1, 12), time(18), time(23), 30, N22)
    assert (r.worked_minutes, r.night_minutes) == (270, 60)
    r = compute_day(date(2027, 1, 12), time(21), time(22, 30), 60, time(21))
    assert (r.worked_minutes, r.night_minutes) == (30, 30)


@pytest.mark.parametrize("start,end,brk", [(time(8), time(8), 1440), (time(8), time(9), 60), (time(8), time(9), -1)])
def test_invalid_days(start, end, brk):
    with pytest.raises(RuleError):
        compute_day(date(2027, 1, 12), start, end, brk, N22)


def test_t05_restart_in_same_doba():
    mon = date(2027, 1, 11)
    days = [DayInput(mon, "work", time(14), time(22)), DayInput(date(2027, 1, 12), "work", time(8), time(16))]
    ws, ot = week_warnings(days, WeekContext(week_start=mon))
    assert ot[mon] == 360
    assert "daily_rest" in codes(ws) and "daily_overtime" in codes(ws)


def test_regular_week_no_warnings():
    mon = date(2027, 1, 11)
    days = [DayInput(date(2027, 1, 11 + i), "work", time(7), time(15)) for i in range(5)]
    ws, ot = week_warnings(days, WeekContext(week_start=mon))
    assert ws == [] and not any(ot.values())


def test_weekly_rest_and_sunday_holiday():
    mon = date(2027, 1, 11)
    days = [DayInput(date(2027, 1, 11 + i), "work", time(7), time(15)) for i in range(7)]
    ws, _ = week_warnings(days, WeekContext(week_start=mon, holidays={date(2027, 1, 13): "Test"}))
    assert {"weekly_rest", "sunday_work", "holiday_work"} <= set(codes(ws))


def test_previous_week_rest():
    mon = date(2027, 1, 11)
    prev = DayInput(date(2027, 1, 10), "work", time(16), time(2))
    ws, _ = week_warnings([DayInput(mon, "work", time(7), time(15))], WeekContext(week_start=mon, previous_day=prev))
    assert "daily_rest" in codes(ws)


def test_contract_of_mandate_no_rest_checks():
    mon = date(2027, 1, 11)
    days = [DayInput(mon, "work", time(14), time(23)), DayInput(date(2027, 1, 12), "work", time(6), time(18))]
    ws, ot = week_warnings(days, WeekContext(week_start=mon, labour_code=False))
    assert ws == [] and ot == {}


def test_overlap_blocked():
    days = [DayInput(date(2027, 1, 11), "work", time(22), time(6)),
            DayInput(date(2027, 1, 12), "work", time(5), time(9))]
    with pytest.raises(RuleError):
        check_overlaps(days)
