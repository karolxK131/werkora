import { NumberInput, Select, SimpleGrid, TextInput } from '@mantine/core'
import { CONTRACT_LABELS, WTS_LABELS } from '../api'
import type { TermsForm } from '../terms'
import { useDicts } from '../useDicts'

const FTE_OPTIONS = [
  { value: '1', label: 'Pełny etat' },
  { value: '0.75', label: '3/4 etatu' },
  { value: '0.5', label: '1/2 etatu' },
  { value: '0.25', label: '1/4 etatu' },
]

export default function TermsFields({
  value,
  onChange,
  dateLabel = 'Obowiązuje od',
  showReason = false,
}: {
  value: TermsForm
  onChange: (t: TermsForm) => void
  dateLabel?: string
  showReason?: boolean
}) {
  const d = useDicts()
  const set = (patch: Partial<TermsForm>) => onChange({ ...value, ...patch })
  const uop = value.contract_type === 'UOP'
  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }}>
      <TextInput label={dateLabel} type="date" required value={value.valid_from} onChange={(e) => set({ valid_from: e.currentTarget.value })} />
      <Select
        label="Rodzaj umowy"
        allowDeselect={false}
        data={['UOP', 'UZ'].map((v) => ({ value: v, label: CONTRACT_LABELS[v] }))}
        value={value.contract_type}
        onChange={(v) => v && set({ contract_type: v as 'UOP' | 'UZ' })}
      />
      {uop && (
        <>
          <Select label="Wymiar etatu" allowDeselect={false} data={FTE_OPTIONS} value={value.fte} onChange={(v) => v && set({ fte: v })} />
          <Select
            label="System czasu pracy"
            allowDeselect={false}
            data={['podstawowy', 'zadaniowy', 'ruchomy'].map((v) => ({ value: v, label: WTS_LABELS[v] }))}
            value={value.working_time_system}
            onChange={(v) => v && set({ working_time_system: v })}
          />
          <Select
            label="Okres rozliczeniowy"
            allowDeselect={false}
            data={[1, 2, 3, 4, 6, 12].map((m) => ({ value: String(m), label: `${m} mies.` }))}
            value={String(value.settlement_months)}
            onChange={(v) => v && set({ settlement_months: Number(v) })}
          />
        </>
      )}
      {!uop && (
        <NumberInput
          label="Dni wolne wg umowy (rocznie)"
          description="Puste = umowa nie przewiduje"
          min={0}
          max={60}
          value={value.contractual_leave_days ?? ''}
          onChange={(v) => set({ contractual_leave_days: v === '' ? null : Number(v) })}
        />
      )}
      <Select label="Harmonogram" clearable data={d.scheduleOptions} value={value.schedule_id} onChange={(v) => set({ schedule_id: v })} />
      <Select label="Stanowisko" clearable searchable data={d.positionOptions} value={value.position_id} onChange={(v) => set({ position_id: v })} />
      <Select label="Zespół" clearable searchable data={d.teamOptions} value={value.team_id} onChange={(v) => set({ team_id: v })} />
      <Select
        label="Przełożony"
        description="Gdy pusty – kierownik zespołu"
        clearable
        searchable
        data={d.managerOptions}
        value={value.manager_user_id}
        onChange={(v) => set({ manager_user_id: v })}
      />
      {showReason && (
        <TextInput label="Powód zmiany" placeholder="np. aneks – zmiana etatu" value={value.change_reason} onChange={(e) => set({ change_reason: e.currentTarget.value })} />
      )}
    </SimpleGrid>
  )
}
