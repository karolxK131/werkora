import { Alert, Badge, Button, Card, Checkbox, Group, Modal, NumberInput, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, COMPONENT_LABELS, fmtAmount, fmtDate, isoToday, notifyError, PAY_KIND_LABELS, type PayTerms } from '../api'
import { useDicts } from '../useDicts'
import { TONE } from '../theme'

const UNIT_SUFFIX: Record<string, string> = { hour: '/h', month: '/mies.', day: '/dzień', one_time: '' }

function NewPay({ employeeId, onClose }: { employeeId: number; onClose: () => void }) {
  const qc = useQueryClient()
  const { currencyOptions } = useDicts()
  const [f, setF] = useState({
    component: 'base',
    pay_kind: 'hourly',
    amount: '' as string | number,
    currency: 'PLN',
    cost_hourly_rate: '' as string | number,
    employer_cost_factor: '' as string | number,
    valid_from: isoToday(),
    label: '',
  })
  const save = useMutation({
    mutationFn: () =>
      api(`/employees/${employeeId}/pay-terms`, {
        body: {
          ...f,
          amount: String(f.amount),
          cost_hourly_rate: f.pay_kind !== 'hourly' && f.cost_hourly_rate !== '' ? String(f.cost_hourly_rate) : null,
          employer_cost_factor: f.employer_cost_factor !== '' ? String(f.employer_cost_factor) : null,
          label: f.label || null,
        },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['pay', employeeId] })
      onClose()
    },
    onError: notifyError,
  })
  // stawka godzinowa > 200 zł/h to najczęściej pomyłka w przecinku (test 15.12: 305 zamiast 30,5) – prosimy o potwierdzenie
  const amountNum = Number(String(f.amount).replace(',', '.'))
  const suspicious = f.pay_kind === 'hourly' && amountNum > 200
  const [confirmed, setConfirmed] = useState(false)
  const kinds = f.component === 'base' ? ['hourly', 'monthly', 'daily'] : ['monthly', 'lump_sum']
  return (
    <Modal opened onClose={onClose} title="Nowe warunki wynagrodzenia" size="lg">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate()
        }}
      >
        <Stack>
          <Text size="sm" c="dimmed">
            Poprzednia stawka zostaje w historii – kończy się dzień przed nową datą.
          </Text>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Select
              label="Składnik"
              allowDeselect={false}
              data={Object.entries(COMPONENT_LABELS).map(([value, label]) => ({ value, label }))}
              value={f.component}
              onChange={(v) => v && setF({ ...f, component: v, pay_kind: v === 'base' ? 'hourly' : 'monthly' })}
            />
            <Select
              label="Rodzaj"
              allowDeselect={false}
              data={kinds.map((k) => ({ value: k, label: PAY_KIND_LABELS[k] }))}
              value={f.pay_kind}
              onChange={(v) => v && setF({ ...f, pay_kind: v })}
            />
            <NumberInput label="Kwota" required min={0} decimalScale={4} decimalSeparator="," value={f.amount} onChange={(v) => setF({ ...f, amount: v })} />
            <Select label="Waluta" allowDeselect={false} searchable data={currencyOptions} value={f.currency} onChange={(v) => v && setF({ ...f, currency: v })} />
            <TextInput label="Obowiązuje od" type="date" required value={f.valid_from} onChange={(e) => setF({ ...f, valid_from: e.currentTarget.value })} />
            {f.component === 'base' && f.pay_kind !== 'hourly' && (
              <NumberInput
                label="Stawka godzinowa kosztu"
                description="Do kosztów projektów; puste = pensja / wymiar godzin"
                min={0}
                decimalScale={4}
                decimalSeparator=","
                value={f.cost_hourly_rate}
                onChange={(v) => setF({ ...f, cost_hourly_rate: v })}
              />
            )}
            {f.component === 'base' && (
              <NumberInput
                label="Mnożnik kosztu pracodawcy"
                description="Szacunek, np. 1,2048 – system nie liczy składek"
                min={1}
                max={5}
                decimalScale={4}
                decimalSeparator=","
                value={f.employer_cost_factor}
                onChange={(v) => setF({ ...f, employer_cost_factor: v })}
              />
            )}
            {f.component !== 'base' && <TextInput label="Opis" value={f.label} onChange={(e) => setF({ ...f, label: e.currentTarget.value })} />}
          </SimpleGrid>
          {suspicious && (
            <Alert color={TONE.warning} title="Bardzo wysoka stawka godzinowa">
              Wpisano {fmtAmount(amountNum, f.currency)} za godzinę. Sprawdź przecinek (np. 30,5 zamiast 305).
              <Checkbox mt="xs" label="Tak, ta stawka jest prawidłowa" checked={confirmed}
                        onChange={(e) => setConfirmed(e.currentTarget.checked)} />
            </Alert>
          )}
          <Button type="submit" loading={save.isPending} disabled={suspicious && !confirmed}>
            Zapisz
          </Button>
        </Stack>
      </form>
    </Modal>
  )
}

/** Wynagrodzenie – widoczne i edytowalne tylko dla szefa (D-06). */
export default function PaySection({ employeeId }: { employeeId: number }) {
  const qc = useQueryClient()
  const [adding, setAdding] = useState(false)
  const pay = useQuery({ queryKey: ['pay', employeeId], queryFn: () => api<PayTerms[]>(`/employees/${employeeId}/pay-terms`) })
  const today = isoToday()
  const [cancelling, setCancelling] = useState<PayTerms | null>(null)
  const [reason, setReason] = useState('')
  async function cancel(p: PayTerms, why = '') {
    try {
      await api(`/employees/${employeeId}/pay-terms/${p.id}${why ? `?reason=${encodeURIComponent(why)}` : ''}`, { method: 'DELETE' })
      qc.invalidateQueries({ queryKey: ['pay', employeeId] })
      qc.invalidateQueries({ queryKey: ['employee', employeeId] })
      setCancelling(null)
      setReason('')
    } catch (e) {
      notifyError(e)
    }
  }
  // błędnie wpisaną (już obowiązującą) stawkę można anulować, jeśli jest ostatnią zmianą i miesiąc nie jest zablokowany
  const isLast = (p: PayTerms) =>
    !(pay.data ?? []).some((x) => x.id !== p.id && x.component === p.component && x.status !== 'cancelled' && x.valid_from > p.valid_from)
  return (
    <Card withBorder>
      <Group justify="space-between" mb="sm">
        <Title order={4}>Wynagrodzenie</Title>
        <Button size="xs" variant="light" onClick={() => setAdding(true)}>
          Nowa stawka od dnia
        </Button>
      </Group>
      <Alert variant="light" color={TONE.neutral} mb="sm" p="xs">
        Widoczne tylko dla szefa.
      </Alert>
      {pay.data?.length === 0 && <Text c="dimmed">Brak warunków wynagrodzenia.</Text>}
      {!!pay.data?.length && (
        <Table.ScrollContainer minWidth={560}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Składnik</Table.Th>
                <Table.Th>Kwota</Table.Th>
                <Table.Th>Koszt godziny</Table.Th>
                <Table.Th>Okres</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {pay.data?.map((p) => (
                <Table.Tr key={p.id} opacity={p.status === 'active' ? 1 : 0.55}>
                  <Table.Td>
                    {p.label || COMPONENT_LABELS[p.component]}
                    <Text size="xs" c="dimmed">
                      {PAY_KIND_LABELS[p.pay_kind]}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    {fmtAmount(p.amount, p.currency)}
                    {UNIT_SUFFIX[p.unit]}
                  </Table.Td>
                  <Table.Td>
                    {p.pay_kind === 'hourly' ? '= stawka' : p.cost_hourly_rate ? fmtAmount(p.cost_hourly_rate, p.currency) + '/h' : 'pensja / wymiar'}
                  </Table.Td>
                  <Table.Td>
                    {fmtDate(p.valid_from)} – {p.valid_to ? fmtDate(p.valid_to) : 'obecnie'}
                    {p.status === 'cancelled' && (
                      <Badge ml="xs" color={TONE.neutral} size="xs">
                        anulowana
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    {p.status !== 'cancelled' && p.valid_from > today && (
                      <Button size="compact-xs" variant="subtle" color={TONE.danger} onClick={() => cancel(p)}>
                        Anuluj
                      </Button>
                    )}
                    {p.status !== 'cancelled' && p.valid_from <= today && isLast(p) && (
                      <Button size="compact-xs" variant="subtle" color={TONE.danger} onClick={() => setCancelling(p)}>
                        Anuluj (błędny wpis)
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {cancelling && (
        <Modal opened onClose={() => setCancelling(null)} title="Anulowanie obowiązującej stawki">
          <Stack>
            <Text size="sm">
              Anulujesz stawkę {fmtAmount(cancelling.amount, cancelling.currency)}
              {UNIT_SUFFIX[cancelling.unit]} obowiązującą od {fmtDate(cancelling.valid_from)}. Poprzednia stawka znów
              będzie obowiązywać, a zmiana zostanie zapisana w dzienniku. Możliwe tylko, gdy miesiące od tej daty nie
              są zablokowane.
            </Text>
            <TextInput label="Powód (np. pomyłka w kwocie)" required value={reason} maxLength={300}
                       onChange={(e) => setReason(e.currentTarget.value)} />
            <Button color={TONE.danger} disabled={reason.trim().length < 3} onClick={() => cancel(cancelling, reason.trim())}>
              Anuluj stawkę
            </Button>
          </Stack>
        </Modal>
      )}
      {adding && <NewPay employeeId={employeeId} onClose={() => setAdding(false)} />}
    </Card>
  )
}
