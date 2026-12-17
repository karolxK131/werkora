import { Alert, Anchor } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconAlertTriangle } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../api'

interface Duplicate {
  id: number
  name: string
  status: string
}

const looksLikeEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s)

/**
 * Ostrzeżenie pod polem e-mail kartoteki: ten sam adres ma już inna kartoteka firmy. Nie blokuje zapisu
 * (dwie osoby mogą dzielić skrzynkę), ale konto Werkora powiąże się wtedy tylko z jedną z nich.
 */
export default function EmailDuplicateWarning({ email, excludeId }: { email: string; excludeId?: number }) {
  const [debounced] = useDebouncedValue(email.trim().toLowerCase(), 400)
  const enabled = looksLikeEmail(debounced)
  const q = useQuery({
    queryKey: ['employee-email-check', debounced, excludeId ?? null],
    queryFn: () =>
      api<{ duplicates: Duplicate[] }>(
        `/employees/email-check?email=${encodeURIComponent(debounced)}${excludeId ? `&exclude_id=${excludeId}` : ''}`,
      ),
    enabled,
    staleTime: 30_000,
  })
  const dups = enabled ? (q.data?.duplicates ?? []) : []
  if (!dups.length) return null
  return (
    <Alert color="yellow" variant="light" icon={<IconAlertTriangle size={18} />} title="Ten e-mail jest już w innej kartotece" data-testid="email-duplicate">
      {dups.map((d, i) => (
        <span key={d.id}>
          {i > 0 && ', '}
          <Anchor component={Link} to={`/pracownicy/${d.id}`} size="sm">
            {d.name}
          </Anchor>
        </span>
      ))}
      . Możesz zapisać, ale konto Werkora z tym adresem powiąże się tylko z jedną kartoteką. Sprawdź, czy to nie ta sama osoba.
    </Alert>
  )
}
