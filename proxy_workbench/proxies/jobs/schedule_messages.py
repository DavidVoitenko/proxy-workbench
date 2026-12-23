"""Schedule decisions, localized messages and validation errors."""
from __future__ import annotations

from typing import Mapping

from proxy_workbench.base import i18n

#: Why a tick did or did not produce a run. Closed set: every reason is a token the UI can translate.
REASON_DUE = 'due'
REASON_MANUAL = 'manual'
REASON_NOT_DUE = 'not_due'
REASON_DISABLED = 'disabled'
REASON_PAUSED_USER = 'paused_user'
REASON_PAUSED_QUIET = 'paused_quiet_hours'
REASON_PAUSED_BUDGET = 'paused_budget'
REASON_PAUSED_METERED = 'paused_metered'
REASON_PAUSED_BATTERY = 'paused_battery'
REASON_WINDOW_CLOSED = 'window_closed'
REASON_NO_SLOT = 'no_slot_in_window'
REASON_DST_SKIPPED = 'dst_slot_skipped'
REASON_COALESCED = 'coalesced_no_catchup'
REASON_COALESCED_SLEEP = 'coalesced_after_sleep'
REASON_BUDGET_DENIED = 'budget_denied'
REASON_STAGE_NOT_ALLOWED = 'stage_not_allowed'
DECISION_REASONS = (
    REASON_DUE, REASON_MANUAL, REASON_NOT_DUE, REASON_DISABLED, REASON_PAUSED_USER,
    REASON_PAUSED_QUIET, REASON_PAUSED_BUDGET, REASON_PAUSED_METERED, REASON_PAUSED_BATTERY,
    REASON_WINDOW_CLOSED, REASON_NO_SLOT, REASON_DST_SKIPPED, REASON_COALESCED,
    REASON_COALESCED_SLEEP, REASON_BUDGET_DENIED, REASON_STAGE_NOT_ALLOWED,
)

#: (ru, en) for every code this module emits. Translated through the existing i18n.tr, never hardcoded.
MESSAGES: Mapping[str, tuple[str, str]] = {
    'E_VALIDATION_FIELD': ('Некорректное поле «{}»: {}', 'Invalid field "{}": {}'),
    'E_VALIDATION_SCHEMA': ('Некорректная структура: {}', 'Invalid structure: {}'),
    'E_VALIDATION_UNKNOWN_FIELD': ('Неизвестные поля: {}', 'Unknown fields: {}'),
    'E_TIME_UNKNOWN': ('Непригодное время: {}', 'Unusable time: {}'),
    'E_LIMIT_BUDGET': ('Бюджет исчерпан ({}): {}', 'Budget exhausted ({}): {}'),
    # Notification codes take (subject, detail); a one-part message ignores the second argument.
    'SCHEDULE_PAUSED': ('Расписание {} остановлено: {}', 'Schedule {} paused: {}'),
    'SCHEDULE_RESUMED': ('Расписание {} снова запущено ({})', 'Schedule {} resumed ({})'),
    'SCHEDULE_QUIET_HOURS': ('Расписание {} в тихие часы до {}', 'Schedule {} inside quiet hours until {}'),
    'SCHEDULE_OUTSIDE_WINDOW': ('Расписание {} вне рабочего окна до {}',
                                'Schedule {} outside its window until {}'),
    'SCHEDULE_SKIPPED': ('Расписание {} пропущено: {}', 'Schedule {} skipped: {}'),
    'BUDGET_EXHAUSTED': ('Бюджет расписания {} исчерпан: {}', 'Budget of schedule {} exhausted: {}'),
    'BUDGET_RESET': ('Бюджет расписания {} обновлён в {}', 'Budget of schedule {} reset at {}'),
    'BELOW_MINIMUM': ('{} ниже минимума ({})', '{} is below the minimum ({})'),
    'RECOVERED': ('{} восстановился ({})', '{} recovered ({})'),
    'POWER_RESTRICTED': ('Расписание {} ограничено питанием: {}', 'Schedule {} restricted by power: {}'),
}


def message(code: str, *args: object) -> str:
    """Localized text for a machine-readable code."""
    ru, en = MESSAGES.get(code, (code, code))
    try:
        return i18n.tr(ru, en).format(*args)
    except (IndexError, KeyError):
        return i18n.tr(ru, en)


def describe(code: str) -> tuple[str, str]:
    """(ru, en) pair for a code, for callers that keep their own catalogs."""
    return MESSAGES.get(code, (code, code))


class ScheduleError(Exception):
    """Configuration problem. `code` is a the shared contract code, `field` names the offending key."""

    def __init__(self, code: str, field_name: str, detail_ru: str, detail_en: str):
        self.code = code
        self.field = field_name
        self.detail = (detail_ru, detail_en)
        super().__init__(self.text())

    def text(self) -> str:
        detail = i18n.tr(*self.detail)
        if self.code == 'E_LIMIT_BUDGET':
            return message(self.code, self.field, detail)
        if self.code in ('E_VALIDATION_UNKNOWN_FIELD', 'E_TIME_UNKNOWN', 'E_VALIDATION_SCHEMA'):
            return message(self.code, detail)
        return message(self.code, self.field, detail)
