import { ActionIcon, Badge, Button, Card, Group, NumberInput, Select, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { TimeInput } from '@mantine/dates'
import { IconCopy, IconPlus, IconTrash } from '@tabler/icons-react'
import AllocationEditor from './AllocationEditor'
import {
  type CalendarDay,
  DAY_TYPE_LABELS,
  type BookableProject,
  type DayOut,
  type DayRow,
  type DayType,
  dayLabel,
  EDITABLE_TYPES,
  fmtMin,
  previewMinutes,
  type Rows,
  scheduleRow,
  type TsWarning,
  WORK_TYPES,
} from '../timesheet'
import { TONE } from '../theme'

const TYPE_OPTIONS = EDITABLE_TYPES.map((value) => ({ value, label: DAY_TYPE_LABELS[value] }))

type Props = {
  projects?: BookableProject[]
  calendar: CalendarDay[]
  rows: Rows
  onChange?: (rows: Rows) => void
  serverDays?: DayOut[]
  warnings?: TsWarning[]
  lockedDates?: string[]
}

/** Tydzień jako lista dni – na telefonie jedna kolumna, każdy dzień w osobnej karcie. */
export default function WeekEditor({
  calendar,
  rows,
  onChange,
  serverDays = [],
  warnings = [],
  projects = [],
  lockedDates = [],
}: Props) {
  const readOnly = !onChange
  const byDate = Object.fromEntries(serverDays.map((d) => [d.work_date, d]))
  const set = (date: string, r: DayRow | null) => {
    if (!onChange) return
    const next = { ...rows }
    if (r) next[date] = r
    else delete next[date]
    onChange(next)
  }

  return (
    <Stack gap="xs">
      {calendar.map((c, i) => {
        const r = rows[c.work_date]
        const server = byDate[c.work_date]
        const preview = r ? previewMinutes(r) : null
        const dayWarnings = warnings.filter((w) => w.work_date === c.work_date)
        const prev = i > 0 ? rows[calendar[i - 1].work_date] : undefined
        const isWork = r && WORK_TYPES.includes(r.day_type)
        const fromLeave = !!server?.leave_request_id // dzień z zatwierdzonego wniosku – zmienia się przez wniosek
        const monthLocked = lockedDates.includes(c.work_date) // zablokowany miesiąc – tylko do odczytu
        const locked = fromLeave || monthLocked
        const showRead = r && (readOnly || locked)
        return (
          <Card key={c.work_date} withBorder padding="sm" opacity={c.employed ? 1 : 0.5}
                data-testid={`day-${c.work_date}`}>
            <Group justify="space-between" wrap="nowrap" mb={r ? 'xs' : 0}>
              <Group gap="xs" wrap="nowrap">
                <Text fw={600} miw={64} style={{ whiteSpace: 'nowrap' }}>
                  {dayLabel(c.work_date)}
                </Text>
                {c.holiday && (
                  <Badge color={TONE.danger} variant="light" size="sm">
                    {c.holiday}
                  </Badge>
                )}
                {!c.employed && (
                  <Text size="xs" c="dimmed">
                    poza umową
                  </Text>
                )}
              </Group>
              <Group gap={4} wrap="nowrap">
                {r && isWork && (
                  <Text fw={600} size="sm" c={preview === null ? TONE.danger : undefined}>
                    {preview === null ? 'błędne godziny' : fmtMin(server?.worked_minutes ?? preview)}
                  </Text>
                )}
                {fromLeave && (
                  <Badge variant="light" size="sm">
                    z wniosku
                  </Badge>
                )}
                {monthLocked && (
                  <Badge variant="light" color={TONE.neutral} size="sm">
                    miesiąc zamknięty
                  </Badge>
                )}
                {!readOnly && !locked && r && (
                  <Tooltip label="Wyczyść dzień">
                    <ActionIcon variant="subtle" color={TONE.neutral} aria-label="Wyczyść dzień"
                                onClick={() => set(c.work_date, null)}>
                      <IconTrash size={16} />
                    </ActionIcon>
                  </Tooltip>
                )}
              </Group>
            </Group>

            {!r && !readOnly && !locked && c.employed && (
              <Group gap="xs" mt="xs">
                <Button size="xs" variant="light" leftSection={<IconPlus size={14} />}
                        onClick={() => set(c.work_date, scheduleRow(c))}>
                  Praca
                </Button>
                {prev && (
                  <Button size="xs" variant="subtle" leftSection={<IconCopy size={14} />}
                          onClick={() => set(c.work_date, { ...prev, work_date: c.work_date, comment: null })}>
                    Jak poprzedni dzień
                  </Button>
                )}
                <Button size="xs" variant="subtle" color={TONE.neutral}
                        onClick={() => set(c.work_date, { ...scheduleRow(c), day_type: 'day_off' })}>
                  Wolne
                </Button>
              </Group>
            )}

            {showRead && (
              <Text size="sm">
                {DAY_TYPE_LABELS[r.day_type]}
                {isWork && ` · ${r.start_time}–${r.end_time}`}
                {isWork && r.break_minutes > 0 && ` · przerwa ${r.break_minutes} min`}
                {server && server.night_minutes > 0 && ` · noc ${fmtMin(server.night_minutes)}`}
                {r.comment && ` · ${r.comment}`}
              </Text>
            )}
            {showRead && server && server.allocations && server.allocations.length > 0 && (
              <Text size="xs" c="dimmed">
                {server.allocations
                  .map((a) => `${a.project_name ?? (a.category === 'internal' ? 'prace wewnętrzne' : 'inne')} ${fmtMin(a.minutes)}`)
                  .join(' · ')}
              </Text>
            )}

            {r && !showRead && (
              <Stack gap={6}>
                <Select size="sm" data={TYPE_OPTIONS} value={r.day_type} allowDeselect={false}
                        aria-label={`Rodzaj dnia ${dayLabel(c.work_date)}`}
                        onChange={(v) => {
                          const t = (v || 'work') as DayType
                          const base = WORK_TYPES.includes(t) && !isWork ? scheduleRow(c) : r
                          set(c.work_date, { ...base, day_type: t })
                        }} />
                {isWork && (
                  <Group gap="xs" grow wrap="nowrap">
                    <TimeInput size="sm" label="Od" value={r.start_time ?? ''}
                               onChange={(e) => set(c.work_date, { ...r, start_time: e.currentTarget.value || null })} />
                    <TimeInput size="sm" label="Do" value={r.end_time ?? ''}
                               onChange={(e) => set(c.work_date, { ...r, end_time: e.currentTarget.value || null })} />
                    <NumberInput size="sm" label="Przerwa (min)" min={0} max={720} step={5} value={r.break_minutes}
                                 onChange={(v) => set(c.work_date, { ...r, break_minutes: Number(v) || 0 })} />
                  </Group>
                )}
                {isWork && (projects.length > 0 || (r.allocations ?? []).length > 0) && (
                  <AllocationEditor value={r.allocations ?? []} worked={preview} projects={projects}
                                    onChange={(a) => set(c.work_date, { ...r, allocations: a })} />
                )}
                <TextInput size="xs" placeholder="Komentarz (opcjonalnie)" value={r.comment ?? ''} maxLength={500}
                           aria-label={`Komentarz ${dayLabel(c.work_date)}`}
                           onChange={(e) => set(c.work_date, { ...r, comment: e.currentTarget.value || null })} />
              </Stack>
            )}

            {dayWarnings.length > 0 && (
              <Stack gap={2} mt={6}>
                {dayWarnings.map((w) => (
                  <Text key={w.code} size="xs" c={TONE.warning}>
                    ⚠ {w.message}
                  </Text>
                ))}
              </Stack>
            )}
          </Card>
        )
      })}
    </Stack>
  )
}
