import { Alert, Button, Group, Modal, Stack, Text, Textarea } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, notifyError, notifyOk } from '../../api'

/** Statusy, w których wycena jest zablokowana (etap 5b, E5-03) – jak LOCKED_STATUSES w backendzie. */
export const LOCKED_STATUSES = ['sent', 'awaiting', 'accepted', 'in_execution', 'completed']

/** Baner projektu po wysłaniu oferty: treść tylko do odczytu, powrót do wyceny wyłącznie z podaniem powodu. */
export function LockBanner({ p, canReopen }: { p: any; canReopen: boolean }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const ok = reason.trim().length >= 3

  async function reopen() {
    setBusy(true)
    try {
      await api(`/projects/${p.id}/reopen`, { method: 'POST', body: { reason: reason.trim() } })
      notifyOk('Projekt wrócił do wyceny – wysłana oferta i zatwierdzona wersja pozostały bez zmian')
      setOpen(false)
      setReason('')
      qc.invalidateQueries({ queryKey: ['project', String(p.id)] })
    } catch (e) {
      notifyError(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Alert color="indigo" title="Wycena wysłana do klienta – tylko do odczytu" data-testid="lock-banner">
        <Group justify="space-between" align="flex-end" wrap="wrap">
          <Text size="sm">
            Pozycji, ilości, cen i narzutów nie można zmieniać, dopóki projekt ma status po wysłaniu oferty. Wysłana oferta i
            zatwierdzona wersja są zachowane bez zmian.
          </Text>
          {canReopen && (
            <Button size="xs" variant="white" color="indigo" onClick={() => setOpen(true)}>
              Wróć do wyceny
            </Button>
          )}
        </Group>
      </Alert>
      <Modal opened={open} onClose={() => setOpen(false)} title="Wróć do wyceny">
        <Stack>
          <Text size="sm">
            Projekt wróci do statusu „W trakcie wyceny” i będzie można go zmieniać. Wysłana oferta (PDF) i zatwierdzona wersja
            zostają w archiwum bez zmian. Powód trafi do historii projektu.
          </Text>
          <Textarea
            label="Powód"
            placeholder="np. klient poprosił o zmianę zakresu"
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            maxLength={500}
            autosize
            minRows={2}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setOpen(false)}>
              Anuluj
            </Button>
            <Button disabled={!ok} loading={busy} onClick={reopen}>
              Wróć do wyceny
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  )
}
