import { ActionIcon, Button, Group, NumberInput, Select, Stack, Text } from '@mantine/core'
import { IconPlus, IconX } from '@tabler/icons-react'
import { type Allocation, type BookableProject, fmtMin } from '../timesheet'
import { TONE } from '../theme'

const INTERNAL = 'internal'
const OTHER = 'other'

const keyOf = (a: Allocation) => (a.category === 'project' ? `p:${a.project_id}` : a.category)

function fromKey(key: string, minutes: number): Allocation {
  if (key.startsWith('p:')) return { category: 'project', project_id: Number(key.slice(2)), minutes }
  return { category: key as 'internal' | 'other', project_id: null, minutes }
}

/** Podział dnia pracy na projekty (czas projektowy). Suma nie może przekroczyć czasu pracy dnia. */
export default function AllocationEditor({ value, worked, projects, onChange }: {
  value: Allocation[]
  worked: number | null
  projects: BookableProject[]
  onChange: (v: Allocation[]) => void
}) {
  const used = value.reduce((s, a) => s + (a.minutes || 0), 0)
  const rest = (worked ?? 0) - used
  const options = [
    ...projects.map((p) => ({ value: `p:${p.id}`, label: p.number ? `${p.number} · ${p.name}` : p.name })),
    { value: INTERNAL, label: 'Prace wewnętrzne' },
    { value: OTHER, label: 'Inne' },
  ]
  const taken = new Set(value.map(keyOf))
  const add = () => {
    const free = options.find((o) => !taken.has(o.value))
    if (free) onChange([...value, fromKey(free.value, Math.max(rest, 0) || 60)])
  }
  const set = (i: number, a: Allocation) => onChange(value.map((x, j) => (j === i ? a : x)))

  return (
    <Stack gap={4}>
      {value.map((a, i) => (
        <Group key={keyOf(a) + i} gap="xs" wrap="nowrap">
          <Select size="xs" style={{ flex: 1 }} allowDeselect={false} aria-label="Projekt" value={keyOf(a)}
                  data={options.filter((o) => o.value === keyOf(a) || !taken.has(o.value))}
                  onChange={(v) => v && set(i, fromKey(v, a.minutes))} />
          <NumberInput size="xs" w={84} min={0.25} max={24} step={0.5} decimalScale={2} suffix=" h"
                       aria-label="Godziny" value={a.minutes / 60}
                       onChange={(v) => set(i, { ...a, minutes: Math.round(Number(v || 0) * 60) })} />
          <ActionIcon variant="subtle" color={TONE.neutral} aria-label="Usuń" onClick={() => onChange(value.filter((_, j) => j !== i))}>
            <IconX size={14} />
          </ActionIcon>
        </Group>
      ))}
      <Group justify="space-between" gap="xs">
        {taken.size < options.length && (
          <Button size="compact-xs" variant="subtle" leftSection={<IconPlus size={12} />} onClick={add}>
            {value.length ? 'Kolejny projekt' : 'Podziel na projekty'}
          </Button>
        )}
        {worked !== null && value.length > 0 && rest !== 0 && (
          <Text size="xs" c={rest < 0 ? TONE.danger : TONE.warning}>
            {rest < 0 ? `za dużo o ${fmtMin(-rest)}` : `nieprzypisane ${fmtMin(rest)}`}
          </Text>
        )}
      </Group>
    </Stack>
  )
}
