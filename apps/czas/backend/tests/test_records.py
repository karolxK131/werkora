"""Miesięczna ewidencja – przypadki referencyjne T-06…T-10 i założenia E1–E6 (czyste funkcje, bez bazy)."""

from datetime import date, time, timedelta

from app.worktime.records import DayRec, MonthInput, build_month, month_dates, norm_minutes, period_start
from app.worktime.rules import compute_day


def work(d: date, start=time(8), end=time(16), brk=0) -> DayRec:
    r = compute_day(d, start, end, brk, time(22))
    return DayRec(d, "work", start, end, brk, r.worked_minutes, r.night_minutes)


def full_time(m: date, fte: float = 1.0) -> dict[date, float]:
    return {d: fte for d in month_dates(m)}


def weekdays(m: date, holidays=()) -> list[date]:
    return [d for d in month_dates(m) if d.isoweekday() <= 5 and d not in holidays]


def test_t06_norm_february_2027():
    m = date(2027, 2, 1)
    assert norm_minutes(month_dates(m), full_time(m), {}) == 160 * 60


def test_t07_half_time_21_days():
    m = date(2026, 12, 1)  # grudzień 2026: 23 dni pn–pt, święta 24, 25 (czw, pt), 26 (sob)
    hol = {date(2026, 12, 24): "Wigilia", date(2026, 12, 25): "BN", date(2026, 12, 26): "BN2"}
    # 23 dni pn–pt − 3 święta poza niedzielą (sobota też obniża) = 20 dni
    assert norm_minutes(month_dates(m), full_time(m), hol) == 160 * 60
    m2 = date(2027, 6, 1)  # czerwiec 2027: 22 dni pn–pt, Boże Ciało 27.05 nie w czerwcu → 22
    jun = norm_minutes(month_dates(m2), full_time(m2, 0.5), {})
    assert jun == 22 * 240
    # 21 dni roboczych przy ½ etatu = 84 h
    days21 = month_dates(date(2027, 1, 1))  # styczeń 2027: 21 dni pn–pt, 1.01 (pt) i 6.01 (śr) święta
    hol21 = {date(2027, 1, 1): "Nowy Rok", date(2027, 1, 6): "Trzech Króli"}
    assert norm_minutes(days21, {d: 0.5 for d in days21}, hol21) == 76 * 60  # 19 dni × 4 h
    assert norm_minutes(days21, {d: 0.5 for d in days21}, {}) == 84 * 60


def test_norm_partial_employment():
    m = date(2027, 2, 1)
    employed = {d: 1.0 for d in month_dates(m) if d >= date(2027, 2, 15)}
    assert norm_minutes(month_dates(m), employed, {}) == 10 * 480


def test_regular_month_no_overtime():
    m = date(2027, 2, 1)
    days = [work(d) for d in weekdays(m)]
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(weekdays(m)), days=days))
    assert r.totals["worked_minutes"] == 160 * 60
    assert r.totals["norm_minutes"] == 160 * 60
    assert r.totals["overtime_minutes"] == 0
    assert r.warnings == []
    assert len(r.rows) == 28 and r.rows[0]["kind"] == "praca" and r.rows[5]["kind"] == "wolne (harmonogram)"


def test_t08_saturday_work_is_weekly_overtime_100():
    m = date(2027, 2, 1)
    days = [work(d) for d in weekdays(m)] + [work(date(2027, 2, 6))]  # sobota
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(weekdays(m)), days=days))
    assert r.totals["overtime_daily_minutes"] == 0
    assert r.totals["overtime_weekly_minutes"] == 480
    assert r.totals["overtime_100_minutes"] == 480 and r.totals["overtime_50_minutes"] == 0


def test_daily_overtime_50_and_not_double_counted():
    m = date(2027, 2, 1)
    days = [work(d) for d in weekdays(m)]
    days[0] = work(date(2027, 2, 1), time(6), time(16))  # 10 h → 2 h nadgodzin dobowych
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(weekdays(m)), days=days))
    assert r.totals["overtime_daily_minutes"] == 120
    assert r.totals["overtime_weekly_minutes"] == 0   # nie liczone drugi raz
    assert r.totals["overtime_50_minutes"] == 120
    assert r.rows[0]["overtime"] == 120


def test_t09_holiday_work_warning_and_hours():
    m = date(2027, 11, 1)
    hol = {date(2027, 11, 1): "Wszystkich Świętych", date(2027, 11, 11): "Święto Niepodległości"}
    sched = set(weekdays(m, hol))
    days = [work(d) for d in sorted(sched)] + [work(date(2027, 11, 11))]  # praca w święto (czwartek)
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=sched, holidays=hol, days=days))
    assert r.totals["holiday_minutes"] == 480
    assert any(w["code"] == "holiday_work" for w in r.warnings)
    assert r.totals["overtime_weekly_minutes"] == 480  # bez dnia wolnego w zamian
    assert r.rows[10]["holiday"] == "Święto Niepodległości"


def test_t10_contract_hours_only():
    m = date(2027, 2, 1)
    days = [work(d, time(8), time(14)) for d in weekdays(m)]  # 6 h × 20 = 120 h
    r = build_month(MonthInput(m, "UZ", days=days))
    assert r.totals["worked_minutes"] == 120 * 60
    assert r.totals["norm_minutes"] is None and r.totals["overtime_minutes"] == 0
    assert r.totals["night_minutes"] == 0


def test_absence_reduces_norm_for_overtime():
    m = date(2027, 2, 1)
    wd = weekdays(m)
    days = [work(d) for d in wd[5:]] + [DayRec(d, "leave", absence_label="Urlop wypoczynkowy", absence_minutes=480)
                                        for d in wd[:5]]
    days.append(work(date(2027, 2, 13)))  # sobota w tygodniu po urlopie
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(wd), days=days))
    assert r.totals["norm_after_absences_minutes"] == 120 * 60
    assert r.totals["overtime_weekly_minutes"] == 480
    assert r.totals["absences"] == [{"label": "Urlop wypoczynkowy", "excused": True, "days": 5, "minutes": 2400}]


def test_unexcused_absence_does_not_reduce_norm():
    m = date(2027, 2, 1)
    wd = weekdays(m)
    days = [work(d) for d in wd[1:]] + [DayRec(wd[0], "absence_unexcused", absence_minutes=480)]
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(wd), days=days))
    assert r.totals["norm_after_absences_minutes"] == 160 * 60
    assert r.totals["overtime_minutes"] == 0


def test_settlement_period_three_months():
    assert period_start(date(2027, 5, 1), 3) == date(2027, 4, 1)
    jan, feb, mar = date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)
    hol = {date(2027, 1, 1): "NR", date(2027, 1, 6): "TK"}
    employed = {**full_time(jan), **full_time(feb), **full_time(mar)}
    sched = set(weekdays(jan, hol)) | set(weekdays(feb)) | set(weekdays(mar))
    days = [work(d) for d in sorted(sched)] + [work(date(2027, 1, 9))]  # sobota w styczniu
    jan_r = build_month(MonthInput(jan, "UOP", settlement_months=3, employed=employed, scheduled=sched,
                                   holidays=hol, days=[x for x in days if x.work_date < feb]))
    assert jan_r.totals["overtime_weekly_minutes"] == 0 and jan_r.totals["period_end"] is None
    mar_r = build_month(MonthInput(mar, "UOP", settlement_months=3, employed=employed, scheduled=sched,
                                   holidays=hol, days=days))
    assert mar_r.totals["overtime_weekly_minutes"] == 480
    assert mar_r.totals["worked_minutes"] == 23 * 480  # tylko marzec


def test_t05_restart_in_same_doba_across_month_boundary():
    m = date(2027, 3, 1)
    prev = work(date(2027, 2, 28), time(14), time(22))  # niedziela 14–22
    days = [work(date(2027, 3, 1), time(8), time(16))]   # pn 08–16 → 6 h w tej samej dobie
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(weekdays(m)), days=days,
                               previous_day=prev))
    assert r.totals["overtime_daily_minutes"] == 0  # nadgodziny przypisane do dnia, w którym zaczęła się doba
    days2 = [work(date(2027, 3, 1), time(14), time(22)), work(date(2027, 3, 2), time(8), time(16))]
    r2 = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(weekdays(m)), days=days2))
    assert r2.totals["overtime_daily_minutes"] == 360
    assert r2.rows[0]["overtime"] == 360


def test_task_based_no_overtime():
    m = date(2027, 2, 1)
    days = [work(d, time(6), time(18)) for d in weekdays(m)]
    r = build_month(MonthInput(m, "UOP", working_time_system="zadaniowy", employed=full_time(m),
                               scheduled=set(weekdays(m)), days=days))
    assert r.totals["overtime_minutes"] == 0


def test_warnings_pending_missing_and_limit():
    m = date(2027, 2, 1)
    wd = weekdays(m)
    days = [work(d, time(6), time(18)) for d in wd[5:]]  # 4 h nadgodzin dziennie × 15 dni = 60 h
    r = build_month(MonthInput(m, "UOP", employed=full_time(m), scheduled=set(wd), days=days,
                               pending_weeks=[date(2027, 2, 1)], year_overtime_before=100 * 60))
    codes = [w["code"] for w in r.warnings]
    assert codes[0] == "pending_timesheet"
    assert codes.count("missing_day") == 5
    assert "overtime_limit" in codes
    assert r.rows[0]["kind"] == "brak wpisu"
    _ = timedelta


def test_part_time_hours_over_fte_are_not_overtime():
    m = date(2027, 2, 1)
    days = [work(d) for d in weekdays(m)]  # ½ etatu, a pracuje po 8 h
    r = build_month(MonthInput(m, "UOP", employed=full_time(m, 0.5), scheduled=set(weekdays(m)), days=days))
    assert r.totals["norm_minutes"] == 80 * 60
    assert r.totals["overtime_weekly_minutes"] == 0
    assert r.totals["over_fte_minutes"] == 80 * 60
    assert any(w["code"] == "over_fte" for w in r.warnings)
    days.append(work(date(2027, 2, 6)))  # sobota ponad pełny wymiar → nadgodziny
    r2 = build_month(MonthInput(m, "UOP", employed=full_time(m, 0.5), scheduled=set(weekdays(m)), days=days))
    assert r2.totals["overtime_weekly_minutes"] == 480 and r2.totals["over_fte_minutes"] == 80 * 60
