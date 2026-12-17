import { Button, Card, Checkbox, Group, Modal, NumberInput, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, notifyError, type Schedule, type ScheduleDay } from '../api'
import ClockInput from '../components/ClockInput'
import { useDicts } from '../useDicts'

const DAYS = ['Poniedziałek', 'Wtorek', 'Środa', 'Czwartek', 'Piątek', 'Sobota', 'Niedziela']

function NamedList({
  title,
  rows,
  path,
  extra,
}: {
  title: string
  rows: { id: number; name: string; manager_user_id?: number | null }[]
  path: string
  extra?: boolean
}) {
  const qc = useQueryClient()
  const d = useDicts()
  const [edit, setEdit] = useState<{ id?: number; name: string; manager_user_id: string | null } | null>(null)
  async function save() {
    if (!edit) return
    const body = { name: edit.name, ...(extra && { manager_user_id: edit.manager_user_id ? Number(edit.manager_user_id) : null }) }
    try {
      await api(edit.id ? `${path}/${edit.id}` : path, { method: edit.id ? 'PUT' : 'POST', body })
      qc.invalidateQueries({ queryKey: [path.split('/').pop()] })
      setEdit(null)
    } catch (e) {
      notifyError(e)
    }
  }
  async function remove(r: { id: number; name: string }) {
    if (!window.confirm(`Usunąć „${r.name}”? Pozycja zniknie z list wyboru (historia pozostaje).`)) return
    try {
      await api(`${path}/${r.id}`, { method: 'DELETE' })
      qc.invalidateQueries({ queryKey: [path.split('/').pop()] })
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Card withBorder>
      <Group justify="space-between" mb="sm">
        <Title order={4}>{title}</Title>
        <Button size="xs" variant="light" onClick={() => setEdit({ name: '', manager_user_id: null })}>
          Dodaj
        </Button>
      </Group>
      {rows.length === 0 && <Text c="dimmed">Brak pozycji.</Text>}
      {rows.map((r) => (
        <Group key={r.id} justify="space-between" py={4}>
          <div>
            <Text size="sm">{r.name}</Text>
            {extra && (
              <Text size="xs" c="dimmed">
                Kierownik: {r.manager_user_id ? d.userName(r.manager_user_id) : '–'}
              </Text>
            )}
          </div>
          <Group gap={4}>
            <Button
              size="compact-xs"
              variant="subtle"
              onClick={() => setEdit({ id: r.id, name: r.name, manager_user_id: r.manager_user_id ? String(r.manager_user_id) : null })}
            >
              Zmień
            </Button>
            <Button size="compact-xs" variant="subtle" color="red" onClick={() => remove(r)}>
              Usuń
            </Button>
          </Group>
        </Group>
      ))}
      <Modal opened={!!edit} onClose={() => setEdit(null)} title={title}>
        {edit && (
          <Stack>
            <TextInput label="Nazwa" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.currentTarget.value })} />
            {extra && (
              <Select
                label="Kierownik zespołu"
                clearable
                data={d.managerOptions}
                value={edit.manager_user_id}
                onChange={(v) => setEdit({ ...edit, manager_user_id: v })}
              />
            )}
            <Button onClick={save} disabled={!edit.name}>
              Zapisz
            </Button>
          </Stack>
        )}
      </Modal>
    </Card>
  )
}

const hhmm = (v: string | null) => (v ? v.slice(0, 5) : '')

function ScheduleEditor({ value, onClose }: { value: Schedule | null; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState(value?.name ?? '')
  const [norm, setNorm] = useState(value?.daily_norm_min ?? 480)
  const [days, setDays] = useState<ScheduleDay[]>(
    value?.days ??
      DAYS.map((_, i) => ({ day_index: i, is_working: i < 5, start_time: i < 5 ? '07:00' : null, end_time: i < 5 ? '15:00' : null, break_min: 0 })),
  )
  const setDay = (i: number, patch: Partial<ScheduleDay>) => setDays(days.map((d) => (d.day_index === i ? { ...d, ...patch } : d)))
  async function save() {
    try {
      const body = { name, daily_norm_min: norm, days: days.map((d) => ({ ...d, start_time: d.start_time || null, end_time: d.end_time || null })) }
      await api(value ? `/org/schedules/${value.id}` : '/org/schedules', { method: value ? 'PUT' : 'POST', body })
      qc.invalidateQueries({ queryKey: ['schedules'] })
      onClose()
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Modal opened onClose={onClose} title="Harmonogram" size="lg">
      <Stack>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput label="Nazwa" value={name} onChange={(e) => setName(e.currentTarget.value)} />
          <NumberInput label="Norma dobowa (min)" min={1} max={720} value={norm} onChange={(v) => setNorm(Number(v) || 480)} />
        </SimpleGrid>
        <Table>
          <Table.Tbody>
            {days.map((d) => (
              <Table.Tr key={d.day_index}>
                <Table.Td>
                  <Checkbox label={DAYS[d.day_index]} checked={d.is_working} onChange={(e) => setDay(d.day_index, { is_working: e.currentTarget.checked })} />
                </Table.Td>
                <Table.Td>
                  <ClockInput compact label={`Od – ${DAYS[d.day_index]}`} disabled={!d.is_working} value={hhmm(d.start_time) || null} onChange={(v) => setDay(d.day_index, { start_time: v })} />
                </Table.Td>
                <Table.Td>
                  <ClockInput compact label={`Do – ${DAYS[d.day_index]}`} disabled={!d.is_working} value={hhmm(d.end_time) || null} onChange={(v) => setDay(d.day_index, { end_time: v })} />
                </Table.Td>
                <Table.Td>
                  <NumberInput size="xs" w={80} min={0} max={240} disabled={!d.is_working} suffix=" min" value={d.break_min} onChange={(v) => setDay(d.day_index, { break_min: Number(v) || 0 })} />
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
        <Text size="xs" c="dimmed">
          Przerwa = czas niewliczany do czasu pracy. 15-minutowa przerwa z Kodeksu pracy jest wliczana – nie wpisuj jej tutaj.
        </Text>
        <Button onClick={save} disabled={!name}>
          Zapisz
        </Button>
      </Stack>
    </Modal>
  )
}

export default function Organization() {
  const d = useDicts()
  const [schedule, setSchedule] = useState<Schedule | null | undefined>(undefined)
  const qc = useQueryClient()
  async function removeSchedule(s: Schedule) {
    if (!window.confirm(`Usunąć harmonogram „${s.name}”?`)) return
    try {
      await api(`/org/schedules/${s.id}`, { method: 'DELETE' })
      qc.invalidateQueries({ queryKey: ['schedules'] })
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Stack>
      <Title order={2}>Organizacja</Title>
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <NamedList title="Zespoły" rows={d.teams} path="/org/teams" extra />
        <NamedList title="Stanowiska" rows={d.positions} path="/org/positions" />
      </SimpleGrid>
      <Card withBorder>
        <Group justify="space-between" mb="sm">
          <Title order={4}>Harmonogramy pracy</Title>
          <Button size="xs" variant="light" onClick={() => setSchedule(null)}>
            Dodaj
          </Button>
        </Group>
        {d.schedules.map((s) => (
          <Group key={s.id} justify="space-between" py={4}>
            <div>
              <Text size="sm">{s.name}</Text>
              <Text size="xs" c="dimmed">
                {s.days
                  .filter((x) => x.is_working)
                  .map((x) => `${DAYS[x.day_index].slice(0, 2)} ${hhmm(x.start_time)}–${hhmm(x.end_time)}`)
                  .join(', ')}
              </Text>
            </div>
            <Group gap={4}>
              <Button size="compact-xs" variant="subtle" onClick={() => setSchedule(s)}>
                Zmień
              </Button>
              <Button size="compact-xs" variant="subtle" color="red" onClick={() => removeSchedule(s)}>
                Usuń
              </Button>
            </Group>
          </Group>
        ))}
      </Card>
      {schedule !== undefined && <ScheduleEditor value={schedule} onClose={() => setSchedule(undefined)} />}
    </Stack>
  )
}
