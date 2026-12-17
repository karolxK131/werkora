"""Niezmienność wycen (etap 5b, E5-03; decyzja H-3) – jedno miejsce, sprawdzane przy KAŻDYM zapisie.

Nasłuch ``before_flush`` sesji ORM odrzuca (``LockedError`` → 409):

* zmianę treści projektu (dane, sekcje, pozycje, składniki), gdy projekt jest w statusie po wysłaniu
  oferty (``LOCKED_STATUSES``) – niezależnie od tego, która trasa próbuje zapisu (także przyszła);
  wyjście ze statusu zablokowanego tylko przez „Wróć do wyceny” (``allow_reopen``), z wpisem w dzienniku;
* jakąkolwiek zmianę lub usunięcie zatwierdzonej wersji projektu;
* zmianę lub usunięcie dokumentu z archiwum; zmianę wystawionej oferty (poza jednorazowym
  uzupełnieniem archiwum oferty sprzed 0.6.0).

Druga warstwa – wyzwalacze w bazie (``DB_GUARDS``, SQLite i PostgreSQL): nawet zapytanie SQL z pominięciem
aplikacji nie zmieni zatwierdzonej wersji ani dokumentu.
"""

from __future__ import annotations

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

# statusy „po wysłaniu oferty”: wysłana, oczekuje na decyzję, zaakceptowana, w realizacji, zakończona
LOCKED_STATUSES = frozenset({"sent", "awaiting", "accepted", "in_execution", "completed"})
# statusy końcowe, do których wolno przejść z zablokowanego statusu bez „Wróć do wyceny”
END_STATUSES = frozenset({"rejected", "archived"})
# pola projektu, które wolno zmieniać także w projekcie zablokowanym (nie zmieniają wyceny)
PROJECT_FREE_FIELDS = frozenset({"status", "updated_at", "deleted_at", "total_net", "total_gross", "total_cost",
                                 "total_margin", "total_hours", "variant_group", "variant_name", "reopened_from", "rev"})
OFFER_ARCHIVE_FIELDS = frozenset({"document_id", "breakdown_document_id", "options", "reconstructed"})

LOCKED_MSG = ("Projekt jest zablokowany, bo oferta została wysłana (status: {status}). Wysłane oferty i "
              "zatwierdzone wersje się nie zmieniają. Aby poprawić wycenę, użyj „Wróć do wyceny”.")


class LockedError(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def allow_reopen(session: Session) -> None:
    """Zezwala w tej transakcji na wyjście projektu ze statusu zablokowanego (trasa „Wróć do wyceny”)."""
    session.info["allow_reopen"] = True


def allow_anonymize(session: Session) -> None:
    """Anonimizacja klienta na wniosek z RODO (E7-04b): w tej transakcji wolno usunąć dane osobowe z treści
    zablokowanego projektu. Zatwierdzone wersje, oferty i dokumenty nadal są chronione (zatrzymane – J-3)."""
    session.info["allow_anonymize"] = True


def _changed(obj) -> set[str]:
    st = inspect(obj)
    return {a.key for a in st.attrs if a.history.has_changes()}


def _old(obj, key):
    h = inspect(obj).attrs[key].history
    if h.deleted:
        return h.deleted[0]
    if h.unchanged:
        return h.unchanged[0]
    return None if h.added else getattr(obj, key)  # pierwsze ustawienie pola = poprzednio brak wartości


def _project_id(session: Session, obj) -> int | None:
    from .models import EstimateItem, ItemComponent, ProjectSection

    if isinstance(obj, ProjectSection):
        return obj.project_id or (obj.project.id if obj.project is not None else None)
    if isinstance(obj, EstimateItem):
        sid = obj.section_id or (obj.section.id if obj.section is not None else None)
        if sid is None:
            return None  # nowa pozycja dopięta do sekcji – sprawdzana przez zmienioną sekcję
        sec = obj.section if obj.section is not None else session.get(ProjectSection, sid)
        return sec.project_id if sec is not None else None
    if isinstance(obj, ItemComponent):
        if obj.item_id is None:
            return None  # nowy składnik – zmieniona pozycja-rodzic jest w tej samej operacji
        item = session.get(EstimateItem, obj.item_id)
        return _project_id(session, item) if item is not None else None
    return None


def _check_project_status(session: Session, project) -> None:
    if "status" not in _changed(project):
        return
    old, new = _old(project, "status"), project.status
    # Odrzucenie i archiwizacja to naturalny koniec ścieżki po wysłanej ofercie (nie powrót do edycji wyceny):
    # nie wymagają „Wróć do wyceny”. Wysłane oferty i zatwierdzone wersje pozostają nietknięte.
    if (old in LOCKED_STATUSES and new not in LOCKED_STATUSES and new not in END_STATUSES
            and not session.info.get("allow_reopen")):
        raise LockedError("Projekt po wysłaniu oferty wraca do wyceny tylko przyciskiem „Wróć do wyceny” "
                          "(z podaniem powodu – zapis w historii projektu).")


@event.listens_for(Session, "before_flush")
def _guard(session: Session, _ctx, _instances) -> None:
    from .models import AssemblyVersion, Document, SettingsChange, EstimateItem, ItemComponent, Offer, Project, ProjectSection, ProjectVersion

    with session.no_autoflush:
        touched: set[int] = set()
        for obj in list(session.new) + list(session.dirty) + list(session.deleted):
            if isinstance(obj, Project):
                if obj in session.new:
                    continue
                _check_project_status(session, obj)
                if obj in session.deleted or _changed(obj) - PROJECT_FREE_FIELDS:
                    touched.add(obj.id)
            elif isinstance(obj, (ProjectSection, EstimateItem, ItemComponent)):
                if obj in session.dirty and not _changed(obj):
                    continue
                pid = _project_id(session, obj)
                if pid is not None:
                    touched.add(pid)
            elif isinstance(obj, ProjectVersion):
                if obj in session.new:
                    continue
                if _old(obj, "status") == "approved" and (obj in session.deleted or _changed(obj)):
                    raise LockedError(f"Wersja {obj.number} jest zatwierdzona – nie można jej zmienić ani usunąć.")
            elif isinstance(obj, AssemblyVersion):
                if obj not in session.new and (obj in session.deleted or _changed(obj)):
                    raise LockedError("Zapisana wersja zestawu nie może zostać zmieniona ani usunięta.")
            elif isinstance(obj, SettingsChange):
                if obj not in session.new and (obj in session.deleted or _changed(obj)):
                    raise LockedError("Historii zmian ustawień nie można zmienić ani usunąć.")
            elif isinstance(obj, Document):
                if obj not in session.new and (obj in session.deleted or _changed(obj)):
                    raise LockedError("Dokument z archiwum nie może zostać zmieniony ani usunięty.")
            elif isinstance(obj, Offer):
                if obj in session.new:
                    continue
                if obj in session.deleted:
                    raise LockedError("Wystawionej oferty nie można usunąć.")
                changed = _changed(obj)
                if changed - OFFER_ARCHIVE_FIELDS or any(_old(obj, k) not in (None, False) for k in changed):
                    raise LockedError("Wystawiona oferta jest niezmienna – wystaw nową ofertę.")
        if session.info.get("allow_anonymize"):
            touched.clear()
        for pid in touched:
            p = session.get(Project, pid)
            if p is None or p in session.new:
                continue
            status = _old(p, "status")
            if status in LOCKED_STATUSES:
                raise LockedError(LOCKED_MSG.format(status=status))


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_rollback")
def _reset(session: Session) -> None:
    session.info.pop("allow_reopen", None)
    session.info.pop("allow_anonymize", None)


# ---------------- druga warstwa: wyzwalacze w bazie ----------------

_PG_FN = """
CREATE OR REPLACE FUNCTION wyceny_immutable() RETURNS trigger AS $$
BEGIN
  -- warunki (np. tylko zatwierdzone wersje) są w klauzuli WHEN wyzwalacza; funkcja nie czyta kolumn,
  -- bo jest wspólna dla tabel o różnych kolumnach.
  -- Wyjątek (etap 7a): usuwanie firmy i retencja – tylko właściciel tabeli z wyceny.purge = 'on' w transakcji.
  IF current_setting('wyceny.purge', true) = 'on'
     AND (SELECT c.relowner FROM pg_class c WHERE c.oid = TG_RELID)
         = (SELECT r.oid FROM pg_roles r WHERE r.rolname = current_user) THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'wyceny: % w tabeli % jest niedozwolone (dane niezmienne)', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$ LANGUAGE plpgsql
"""

PG_GUARDS = [
    _PG_FN,
    "CREATE TRIGGER trg_documents_immutable BEFORE UPDATE OR DELETE ON documents "
    "FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()",
    "CREATE TRIGGER trg_versions_immutable BEFORE UPDATE OR DELETE ON project_versions "
    "FOR EACH ROW WHEN (OLD.status = 'approved') EXECUTE FUNCTION wyceny_immutable()",
    "CREATE TRIGGER trg_assembly_versions_immutable BEFORE UPDATE OR DELETE ON assembly_versions "
    "FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()",
    "CREATE TRIGGER trg_settings_changes_immutable BEFORE UPDATE OR DELETE ON settings_changes "
    "FOR EACH ROW EXECUTE FUNCTION wyceny_immutable()",
]
PG_DROP = [
    "DROP TRIGGER IF EXISTS trg_settings_changes_immutable ON settings_changes",
    "DROP TRIGGER IF EXISTS trg_assembly_versions_immutable ON assembly_versions",
    "DROP TRIGGER IF EXISTS trg_versions_immutable ON project_versions",
    "DROP TRIGGER IF EXISTS trg_documents_immutable ON documents",
    "DROP FUNCTION IF EXISTS wyceny_immutable()",
]
SQLITE_GUARDS = [
    "CREATE TRIGGER trg_documents_no_update BEFORE UPDATE ON documents "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: UPDATE w tabeli documents jest niedozwolone (dane niezmienne)'); END",
    "CREATE TRIGGER trg_documents_no_delete BEFORE DELETE ON documents "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: DELETE w tabeli documents jest niedozwolone (dane niezmienne)'); END",
    "CREATE TRIGGER trg_versions_no_update BEFORE UPDATE ON project_versions WHEN OLD.status = 'approved' "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana zatwierdzonej wersji jest niedozwolona'); END",
    "CREATE TRIGGER trg_versions_no_delete BEFORE DELETE ON project_versions WHEN OLD.status = 'approved' "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie zatwierdzonej wersji jest niedozwolone'); END",
    "CREATE TRIGGER trg_assembly_versions_no_update BEFORE UPDATE ON assembly_versions "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana zapisanej wersji zestawu jest niedozwolona'); END",
    "CREATE TRIGGER trg_assembly_versions_no_delete BEFORE DELETE ON assembly_versions "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie zapisanej wersji zestawu jest niedozwolone'); END",
    "CREATE TRIGGER trg_settings_changes_no_update BEFORE UPDATE ON settings_changes "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: zmiana historii ustawień jest niedozwolona'); END",
    "CREATE TRIGGER trg_settings_changes_no_delete BEFORE DELETE ON settings_changes "
    "BEGIN SELECT RAISE(ABORT, 'wyceny: usunięcie historii ustawień jest niedozwolone'); END",
]
SQLITE_DROP = ["DROP TRIGGER IF EXISTS trg_settings_changes_no_delete",
               "DROP TRIGGER IF EXISTS trg_settings_changes_no_update",
               "DROP TRIGGER IF EXISTS trg_assembly_versions_no_delete",
               "DROP TRIGGER IF EXISTS trg_assembly_versions_no_update",
               "DROP TRIGGER IF EXISTS trg_versions_no_delete", "DROP TRIGGER IF EXISTS trg_versions_no_update",
               "DROP TRIGGER IF EXISTS trg_documents_no_delete", "DROP TRIGGER IF EXISTS trg_documents_no_update"]


def install_ddl_events(metadata) -> None:
    """Wyzwalacze także przy ``create_all`` (testy, środowisko developerskie) – jak po migracji."""
    def _after(target, connection, **_kw):
        pg = connection.dialect.name == "postgresql"
        for sql in PG_GUARDS if pg else SQLITE_GUARDS:
            # „%” w komunikacie RAISE to miejsce na wartość w PL/pgSQL, a dla sterownika – znacznik parametru
            connection.exec_driver_sql(sql.replace("%", "%%") if pg else sql)

    event.listen(metadata, "after_create", _after)
