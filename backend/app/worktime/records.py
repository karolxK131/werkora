"""Miesięczna ewidencja czasu pracy – czysta funkcja bez bazy (TIME_TRACKING_DESIGN.md §4, przypadki T-06…T-10).

Wejście: zatwierdzone dni kart z całego okresu rozliczeniowego (do końca miesiąca), warunki zatrudnienia
na każdy dzień, święta. Wyjście: wiersze dzienne miesiąca, podsumowanie i ostrzeżenia. System liczy
godziny, nie kwoty dodatków.

ZAŁOŻENIA DO POTWIERDZENIA (szef, kierownik, administrator – D-10), opisane też w ZALOZENIA_EWIDENCJI.md:
- E1: wymiar (UOP) = 8 h × dni pn–pt − 8 h × każde święto w dniu innym niż niedziela, razy etat;
  przy zatrudnieniu w trakcie miesiąca liczony tylko z dni zatrudnienia (T-06, T-07).
- E2: usprawiedliwiona nieobecność (urlop, choroba, nieobecność usprawiedliwiona) w dniu roboczym
  obniża wymiar o swoją liczbę godzin; nieusprawiedliwiona nie obniża.
- E3: nadgodziny dobowe = praca ponad normę dobową harmonogramu + ponowna praca w tej samej dobie (A4).
  Przy niepełnym etacie próg dobowy to norma harmonogramu (8 h), nie część etatu.
- E4: nadgodziny z przekroczenia przeciętnej tygodniowej liczymy tylko w ostatnim miesiącu okresu
  rozliczeniowego: przepracowane − (wymiar − nieobecności) − nadgodziny dobowe, z całego okresu.
  Okresy liczone od stycznia (np. 3 miesiące: sty–mar, kwi–cze…).
- E5: dodatek 100%: nadgodziny z przeciętnej tygodniowej, nadgodziny dobowe w niedzielę i święto oraz
  nadgodziny dobowe w porze nocnej (przybliżenie: min(nadgodziny dnia, godziny nocne dnia)). Reszta 50%.
- E7: niepełny etat: nadgodziny z przeciętnej dopiero ponad wymiar pełnego etatu; godziny między wymiarem
  etatu a pełnym wymiarem pokazujemy osobno („ponad wymiar etatu”) z ostrzeżeniem – limit i dodatek z umowy.
- E6: system zadaniowy: dni pracy i nieobecności bez nadgodzin. Zlecenie: sama liczba godzin (T-10).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time, timedelta

from .rules import DAY_TYPE_LABELS, TZ, WORK_TYPES, daily_overtime, interval

RULES_VERSION = "2026.1"
EXCUSED = ("leave", "sick", "absence_excused")
ABSENCES = EXCUSED + ("absence_unexcused",)
WEEKDAYS = ("pn", "wt", "śr", "cz", "pt", "sb", "nd")


@dataclass
class DayRec:
    work_date: date
    day_type: str
    start_time: time | None = None
    end_time: time | None = None
    break_minutes: int = 0
    worked_minutes: int = 0
    night_minutes: int = 0
    absence_label: str | None = None    # rodzaj nieobecności (z wniosku)
    absence_minutes: int = 0            # wymiar nieobecności (z wniosku)


@dataclass
class MonthInput:
    month: date                                   # 1. dzień miesiąca
    contract_type: str                            # UOP / UZ
    working_time_system: str = "podstawowy"
    settlement_months: int = 1
    daily_norm_min: int = 480
    employed: dict[date, float] = field(default_factory=dict)   # dzień zatrudnienia (UOP) → etat
    scheduled: set[date] = field(default_factory=set)           # dni robocze wg harmonogramu
    holidays: dict[date, str] = field(default_factory=dict)
    days: list[DayRec] = field(default_factory=list)             # zatwierdzone dni okresu rozliczeniowego
    previous_day: DayRec | None = None                           # ostatni dzień pracy przed okresem
    pending_weeks: list[date] = field(default_factory=list)      # karty niezatwierdzone (nieliczone)
    year_overtime_before: int = 0                                # nadgodziny w roku przed tym miesiącem
    overtime_limit_h: int = 150


@dataclass
class MonthResult:
    rows: list[dict]
    totals: dict
    warnings: list[dict]


def month_end(m: date) -> date:
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def month_dates(m: date) -> list[date]:
    return [m + timedelta(days=i) for i in range((month_end(m) - m).days + 1)]


def period_start(m: date, settlement_months: int) -> date:
    s = settlement_months if settlement_months in (1, 2, 3, 4, 6, 12) else 1
    return date(m.year, (m.month - 1) // s * s + 1, 1)


def is_period_end(m: date, settlement_months: int) -> bool:
    s = settlement_months if settlement_months in (1, 2, 3, 4, 6, 12) else 1
    return m.month % s == 0


def norm_minutes(dates: list[date], employed: dict[date, float], holidays: dict[date, str]) -> int:
    """E1: wymiar czasu pracy z dni zatrudnienia (T-06, T-07)."""
    total = 0.0
    for d in dates:
        fte = employed.get(d)
        if fte is None:
            continue
        if d.isoweekday() <= 5:
            total += 480 * fte
        if d in holidays and d.isoweekday() != 7:
            total -= 480 * fte
    return round(total)


def _fmt(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}:{m:02d} h"


def build_month(inp: MonthInput) -> MonthResult:
    dates = month_dates(inp.month)
    in_month = set(dates)
    by_date = {d.work_date: d for d in inp.days}
    uop = inp.contract_type == "UOP"
    overtime_on = uop and inp.working_time_system not in ("zadaniowy", "brak")

    # nadgodziny dobowe – z całego okresu (doba może przechodzić przez granicę miesiąca)
    work = sorted((d for d in inp.days if d.day_type in WORK_TYPES and d.start_time and d.end_time),
                  key=lambda d: d.work_date)
    chain = ([inp.previous_day] if inp.previous_day and inp.previous_day.start_time else []) + work
    ivs = [(d.work_date, interval(d.work_date, d.start_time, d.end_time, TZ), d.worked_minutes) for d in chain]
    daily = daily_overtime(ivs, inp.daily_norm_min) if overtime_on else {}
    if inp.previous_day:
        daily.pop(inp.previous_day.work_date, None)

    rows: list[dict] = []
    warnings: list[dict] = []
    t = {"worked_minutes": 0, "night_minutes": 0, "sunday_minutes": 0, "holiday_minutes": 0,
         "overtime_daily_minutes": 0, "overtime_weekly_minutes": 0, "overtime_50_minutes": 0,
         "overtime_100_minutes": 0, "absence_minutes": 0, "work_days": 0}
    absences: dict[str, dict] = {}
    for d in dates:
        rec = by_date.get(d)
        holiday = inp.holidays.get(d)
        sunday = d.isoweekday() == 7
        row = {"date": d.isoformat(), "weekday": WEEKDAYS[d.weekday()], "holiday": holiday, "sunday": sunday,
               "kind": "", "start": None, "end": None, "worked": 0, "night": 0, "overtime": 0,
               "absence": None, "absence_minutes": 0}
        if rec and rec.day_type in WORK_TYPES:
            ot = daily.get(d, 0)
            row.update(kind=DAY_TYPE_LABELS[rec.day_type], start=rec.start_time.isoformat(timespec="minutes"),
                       end=rec.end_time.isoformat(timespec="minutes"), worked=rec.worked_minutes,
                       night=rec.night_minutes if uop else 0, overtime=ot)
            t["worked_minutes"] += rec.worked_minutes
            t["work_days"] += 1
            if uop:
                t["night_minutes"] += rec.night_minutes
                if holiday:
                    t["holiday_minutes"] += rec.worked_minutes
                    warnings.append({"code": "holiday_work", "work_date": d.isoformat(),
                                     "message": f"{d:%d.%m}: praca w święto ({holiday}) – udziel innego dnia wolnego"})
                elif sunday:
                    t["sunday_minutes"] += rec.worked_minutes
                    warnings.append({"code": "sunday_work", "work_date": d.isoformat(),
                                     "message": f"{d:%d.%m}: praca w niedzielę – udziel innego dnia wolnego"})
            if ot:
                t["overtime_daily_minutes"] += ot
                hundred = ot if (sunday or holiday) else min(ot, rec.night_minutes)
                t["overtime_100_minutes"] += hundred
                t["overtime_50_minutes"] += ot - hundred
        elif rec and rec.day_type in ABSENCES:
            label = rec.absence_label or DAY_TYPE_LABELS[rec.day_type]
            row.update(kind=DAY_TYPE_LABELS[rec.day_type], absence=label, absence_minutes=rec.absence_minutes)
            t["absence_minutes"] += rec.absence_minutes
            a = absences.setdefault(label, {"label": label, "excused": rec.day_type in EXCUSED, "days": 0,
                                            "minutes": 0})
            a["days"] += 1
            a["minutes"] += rec.absence_minutes
        elif rec:
            row["kind"] = DAY_TYPE_LABELS.get(rec.day_type, rec.day_type)
        elif uop and d not in inp.employed:
            row["kind"] = "poza zatrudnieniem"
        elif holiday:
            row["kind"] = "święto"
        elif sunday:
            row["kind"] = "niedziela"
        elif uop and d in inp.scheduled:
            row["kind"] = "brak wpisu"
            warnings.append({"code": "missing_day", "work_date": d.isoformat(),
                             "message": f"{d:%d.%m}: dzień roboczy bez wpisu w zatwierdzonej karcie"})
        else:
            row["kind"] = "wolne (harmonogram)" if uop else ""
        rows.append(row)

    norm = norm_minutes(dates, inp.employed, inp.holidays) if uop else None
    excused_month = sum(r.absence_minutes for r in inp.days if r.work_date in in_month and r.day_type in EXCUSED)
    t["norm_minutes"] = norm
    t["norm_after_absences_minutes"] = max(0, norm - excused_month) if norm is not None else None
    t["period_start"] = period_start(inp.month, inp.settlement_months).isoformat()
    t["period_end"] = month_end(inp.month).isoformat() if is_period_end(inp.month, inp.settlement_months) else None

    if overtime_on and is_period_end(inp.month, inp.settlement_months):
        start = period_start(inp.month, inp.settlement_months)
        pdates = [start + timedelta(days=i) for i in range((month_end(inp.month) - start).days + 1)]
        pset = set(pdates)
        p_norm = norm_minutes(pdates, inp.employed, inp.holidays)
        p_excused = sum(r.absence_minutes for r in inp.days if r.work_date in pset and r.day_type in EXCUSED)
        p_worked = sum(r.worked_minutes for r in inp.days if r.work_date in pset and r.day_type in WORK_TYPES)
        p_daily = sum(m for d, m in daily.items() if d in pset)
        # E7: niepełny etat – nadgodziny dopiero ponad wymiar pełnego etatu; godziny między wymiarem etatu
        # a pełnym wymiarem pokazujemy osobno (limit i dodatek wynikają z umowy, art. 151 § 5 KP)
        ftes = [inp.employed[d] for d in pdates if d in inp.employed]
        fte = ftes[-1] if ftes else 1.0
        full = norm_minutes(pdates, {d: 1.0 for d in inp.employed}, inp.holidays)
        weekly = max(0, p_worked - max(0, full - round(p_excused / fte)) - p_daily)
        over_fte = max(0, p_worked - max(0, p_norm - p_excused) - p_daily - weekly)
        t["overtime_weekly_minutes"] = weekly
        t["over_fte_minutes"] = over_fte
        if over_fte:
            warnings.append({"code": "over_fte", "work_date": None,
                             "message": f"Godziny ponad wymiar etatu (poniżej pełnego wymiaru): {_fmt(over_fte)} – "
                                        "rozlicz wg limitu z umowy (art. 151 § 5 KP)"})
        t["overtime_100_minutes"] += weekly
        t["period_norm_minutes"] = p_norm
        t["period_worked_minutes"] = p_worked
    t["overtime_minutes"] = t["overtime_daily_minutes"] + t["overtime_weekly_minutes"]

    for w in inp.pending_weeks:
        warnings.insert(0, {"code": "pending_timesheet", "work_date": w.isoformat(),
                            "message": f"Karta z tygodnia od {w:%d.%m} nie jest zatwierdzona – jej godziny "
                                       "nie są w ewidencji"})
    limit = inp.overtime_limit_h * 60
    if overtime_on and inp.year_overtime_before + t["overtime_minutes"] > limit:
        warnings.append({"code": "overtime_limit", "work_date": None,
                         "message": f"Przekroczony roczny limit nadgodzin ({inp.overtime_limit_h} h): "
                                    f"{_fmt(inp.year_overtime_before + t['overtime_minutes'])} w roku"})
    t["absences"] = sorted(absences.values(), key=lambda a: a["label"])
    return MonthResult(rows, t, warnings)
