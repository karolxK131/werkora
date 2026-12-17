"""Reguły czasu pracy – czyste funkcje bez bazy (TIME_TRACKING_DESIGN.md §2.2–2.3, przypadki T-xx).

Wersja reguł zapisywana jest przy wynikach (RULES_VERSION) – zmiana przepisów = nowa wersja, stare dane
zachowują swoją. Wszystkie obliczenia na czasie rzeczywistym (UTC), więc zmiana czasu letni/zimowy jest
liczona poprawnie (T-03, T-04).

ZAŁOŻENIA DO POTWIERDZENIA (szef, kierownik, administrator – D-10), opisane też w PR:
- A1: przerwa wpisana jako suma minut jest NIEWLICZANA do czasu pracy (przykład ze specyfikacji:
  07:00–16:00 z przerwą 30 min = 8,5 h). Przerwę 15 min z art. 134 KP wpisujemy więc jako 0.
- A2: przerwa pomniejsza najpierw czas dzienny, dopiero potem nocny (nie znamy godzin przerwy).
- A3: pora nocna = 8 kolejnych godzin od `night_start` z ustawień firmy (domyślnie 22:00–06:00).
- A4: doba pracownicza = 24 h od rozpoczęcia pracy w danym dniu; praca rozpoczęta ponownie w tej dobie
  to nadgodziny dobowe (T-05). W karcie tygodniowej pokazujemy je jako „możliwe nadgodziny” – formalne
  rozliczenie nadgodzin (w tym z przekroczenia przeciętnej tygodniowej) robi miesięczna ewidencja.
- A5: odpoczynek tygodniowy 35 h sprawdzamy w obrębie tygodnia karty (pn 00:00 – nd 24:00).
- A6: kontrole odpoczynku i nadgodzin dotyczą tylko umowy o pracę; przy zleceniu liczymy same godziny.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

RULES_VERSION = "2026.1"
TZ = ZoneInfo("Europe/Warsaw")

WORK_TYPES = ("work", "remote", "business_trip")
DAY_TYPES = WORK_TYPES + ("day_off", "holiday", "leave", "sick", "absence_excused", "absence_unexcused", "other")
DAY_TYPE_LABELS = {
    "work": "praca", "remote": "praca zdalna", "business_trip": "delegacja", "day_off": "wolne (harmonogram)",
    "holiday": "święto", "leave": "urlop", "sick": "choroba", "absence_excused": "nieobecność usprawiedliwiona",
    "absence_unexcused": "nieobecność nieusprawiedliwiona", "other": "inne",
}

DAILY_REST_MIN = 11 * 60
WEEKLY_REST_MIN = 35 * 60
NIGHT_LEN = timedelta(hours=8)
MAX_SPAN = timedelta(hours=24)
LONG_DAY_MIN = 13 * 60  # doba pracy dłuższa niż 13 h – prawie na pewno pomyłka (odpoczynek 11 h)


class RuleError(ValueError):
    """Błąd blokujący zapis dnia."""


def _utc(day: date, t: time, tz: ZoneInfo = TZ) -> datetime:
    return datetime.combine(day, t, tzinfo=tz).astimezone(UTC)


def _check_exists(day: date, t: time, tz: ZoneInfo = TZ) -> None:
    """Godzina z „dziury” zmiany czasu (np. 02:15 w dniu przejścia na czas letni) nie istnieje."""
    local = datetime.combine(day, t, tzinfo=tz)
    if local.astimezone(UTC).astimezone(tz).replace(tzinfo=None) != local.replace(tzinfo=None):
        raise RuleError(f"Godzina {t:%H:%M} nie istnieje w dniu {day:%d.%m.%Y} (zmiana czasu)")


def interval(day: date, start: time, end: time, tz: ZoneInfo = TZ) -> tuple[datetime, datetime]:
    """Przedział pracy w UTC; `end <= start` = praca przez północ (koniec następnego dnia)."""
    s = _utc(day, start, tz)
    e = _utc(day + timedelta(days=1) if end <= start else day, end, tz)
    return s, e


def _minutes(a: datetime, b: datetime) -> int:
    return max(0, int((b - a).total_seconds() // 60))


def _overlap(a: tuple[datetime, datetime], b: tuple[datetime, datetime]) -> int:
    return _minutes(max(a[0], b[0]), min(a[1], b[1]))


def night_overlap(iv: tuple[datetime, datetime], night_start: time, tz: ZoneInfo = TZ) -> int:
    """Minuty przedziału w porze nocnej (okna nocne z dnia poprzedniego, tego samego i następnego)."""
    local_day = iv[0].astimezone(tz).date()
    total = 0
    for d in (local_day - timedelta(days=1), local_day, local_day + timedelta(days=1)):
        ns = datetime.combine(d, night_start, tzinfo=tz)
        ne = (ns.replace(tzinfo=None) + NIGHT_LEN).replace(tzinfo=tz)  # 8 h zegarowo (np. 22–6)
        total += _overlap(iv, (ns.astimezone(UTC), ne.astimezone(UTC)))
    return total


@dataclass(frozen=True)
class DayResult:
    worked_minutes: int
    night_minutes: int
    gross_minutes: int


def compute_day(day: date, start: time, end: time, break_minutes: int, night_start: time,
                tz: ZoneInfo = TZ) -> DayResult:
    """Czas pracy dnia (T-01…T-04). Rzuca RuleError przy danych niemożliwych do zapisu."""
    if break_minutes < 0:
        raise RuleError("Przerwa nie może być ujemna")
    if start == end:  # 08:00–08:00 to nie 24 h pracy, tylko prawdopodobna pomyłka
        raise RuleError("Godzina zakończenia jest taka sama jak rozpoczęcia – popraw godziny")
    _check_exists(day, start, tz)
    _check_exists(day + timedelta(days=1) if end <= start else day, end, tz)
    iv = interval(day, start, end, tz)
    gross = _minutes(*iv)
    if gross <= 0 or iv[1] - iv[0] > MAX_SPAN:
        raise RuleError("Nieprawidłowe godziny pracy")
    if break_minutes >= gross:
        raise RuleError("Przerwa jest dłuższa niż czas pracy")
    worked = gross - break_minutes
    night = min(night_overlap(iv, night_start, tz), worked)  # A2: przerwa najpierw z czasu dziennego
    return DayResult(worked, night, gross)


# ---------------- ostrzeżenia tygodnia ----------------


@dataclass
class DayInput:
    work_date: date
    day_type: str
    start_time: time | None = None
    end_time: time | None = None
    break_minutes: int = 0


@dataclass
class Warning:
    code: str
    message: str
    work_date: date | None = None

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message,
                "work_date": self.work_date.isoformat() if self.work_date else None}


@dataclass
class WeekContext:
    week_start: date
    night_start: time = time(22, 0)
    daily_norm_min: int = 480                     # norma dobowa z harmonogramu
    labour_code: bool = True                      # umowa o pracę (A6)
    holidays: dict[date, str] = field(default_factory=dict)
    previous_day: DayInput | None = None          # ostatni dzień pracy przed tygodniem (odpoczynek 11 h)
    tz: ZoneInfo = TZ
    weekly_limit_min: int | None = None           # etat < 1: tygodniowy wymiar (np. 0,5 etatu = 20 h)


def _fmt_h(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}:{m:02d} h"


def daily_overtime(intervals: list[tuple[date, tuple[datetime, datetime], int]], norm: int) -> dict[date, int]:
    """Możliwe nadgodziny dobowe (A4, T-05): ponad normę w dniu + ponowna praca w tej samej dobie."""
    out: dict[date, int] = {}
    for i, (d, iv, worked) in enumerate(intervals):
        doba = (iv[0], iv[0] + timedelta(hours=24))
        again = sum(_overlap(other, doba) for _, other, _ in intervals[i + 1:])
        out[d] = max(0, worked - norm) + again
    return out


def week_warnings(days: list[DayInput], ctx: WeekContext) -> tuple[list[Warning], dict[date, int]]:
    """Ostrzeżenia (zapis możliwy) i możliwe nadgodziny dobowe na dzień."""
    warnings: list[Warning] = []
    work = sorted((d for d in days if d.day_type in WORK_TYPES and d.start_time and d.end_time),
                  key=lambda d: d.work_date)
    ivs: list[tuple[date, tuple[datetime, datetime], int]] = []
    for d in work:
        r = compute_day(d.work_date, d.start_time, d.end_time, d.break_minutes, ctx.night_start, ctx.tz)
        ivs.append((d.work_date, interval(d.work_date, d.start_time, d.end_time, ctx.tz), r.worked_minutes))
        if r.worked_minutes > LONG_DAY_MIN:
            warnings.append(Warning("long_day", f"Dzień pracy dłuższy niż 13 h ({_fmt_h(r.worked_minutes)}) – "
                                                "sprawdź godziny", d.work_date))
        if d.work_date in ctx.holidays:
            warnings.append(Warning("holiday_work", f"Praca w święto ({ctx.holidays[d.work_date]})", d.work_date))
        elif d.work_date.isoweekday() == 7:
            warnings.append(Warning("sunday_work", "Praca w niedzielę", d.work_date))
        if ctx.labour_code and r.night_minutes:
            warnings.append(Warning("night_work", f"Praca w porze nocnej: {_fmt_h(r.night_minutes)}", d.work_date))

    total = sum(w for _, _, w in ivs)
    if ctx.weekly_limit_min is not None and total > ctx.weekly_limit_min:
        warnings.append(Warning("fte_exceeded", f"Godziny w tygodniu ({_fmt_h(total)}) przekraczają wymiar etatu "
                                                f"({_fmt_h(ctx.weekly_limit_min)})"))

    if not ctx.labour_code:
        return warnings, {}

    overtime = daily_overtime(ivs, ctx.daily_norm_min)
    for d, minutes in overtime.items():
        if minutes:
            warnings.append(Warning("daily_overtime", f"Możliwe nadgodziny dobowe: {_fmt_h(minutes)}", d))

    chain = list(ivs)
    if ctx.previous_day and ctx.previous_day.start_time and ctx.previous_day.end_time:
        p = ctx.previous_day
        chain.insert(0, (p.work_date, interval(p.work_date, p.start_time, p.end_time, ctx.tz), 0))
    for (_, a, _), (d, b, _) in zip(chain, chain[1:], strict=False):
        gap = _minutes(a[1], b[0])
        if gap < DAILY_REST_MIN:
            warnings.append(Warning("daily_rest", f"Odpoczynek dobowy krótszy niż 11 h ({_fmt_h(gap)})", d))

    if ivs:
        ws = _utc(ctx.week_start, time(0), ctx.tz)
        we = _utc(ctx.week_start + timedelta(days=7), time(0), ctx.tz)
        edges = [ws] + [x for _, iv, _ in ivs for x in iv] + [we]
        longest = max(_minutes(edges[i], edges[i + 1]) for i in range(0, len(edges), 2))
        if longest < WEEKLY_REST_MIN:
            warnings.append(Warning("weekly_rest", f"Brak 35 h nieprzerwanego odpoczynku w tygodniu "
                                                   f"(najdłuższy: {_fmt_h(longest)})"))
    return warnings, overtime


def check_overlaps(days: list[DayInput], tz: ZoneInfo = TZ) -> None:
    """Blokada: godziny dwóch dni nie mogą na siebie zachodzić (np. nocka i poranna zmiana)."""
    ivs = sorted((interval(d.work_date, d.start_time, d.end_time, tz), d.work_date)
                 for d in days if d.day_type in WORK_TYPES and d.start_time and d.end_time)
    for (a, _), (b, d) in zip(ivs, ivs[1:], strict=False):
        if b[0] < a[1]:
            raise RuleError(f"Godziny pracy {d:%d.%m} nakładają się na poprzedni dzień")
