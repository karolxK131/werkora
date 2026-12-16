import { Button, Modal, Stack, Text } from '@mantine/core'
import { useEffect, useState } from 'react'
import { api, type Me } from '../api'

/**
 * Dwa konta w jednej przeglądarce (test 15.12): logowanie w drugiej karcie podmienia wspólne cookie sesji,
 * a pierwsza karta dalej wygląda jak poprzednie konto i zapisuje jako nowe. Przy powrocie do karty sprawdzamy,
 * czy sesja nadal należy do tej samej osoby – jeśli nie, blokujemy ekran i prosimy o odświeżenie.
 */
export default function AccountWatch({ me }: { me: Me }) {
  const [other, setOther] = useState<string | null>(null)
  useEffect(() => {
    const check = async () => {
      if (document.visibilityState === 'hidden') return
      try {
        const now = await api<Me>('/me')
        if (now.id !== me.id) setOther(now.name)
      } catch {
        /* 401 obsługuje api() (przekierowanie do logowania); brak sieci – sprawdzimy przy następnym powrocie */
      }
    }
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', check)
    return () => {
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', check)
    }
  }, [me.id])
  return (
    <Modal opened={other !== null} onClose={() => {}} withCloseButton={false} closeOnClickOutside={false}
           closeOnEscape={false} title="Zalogowano na inne konto">
      <Stack>
        <Text size="sm">
          W tej przeglądarce zalogowano w międzyczasie jako <b>{other}</b>. Ta karta pokazuje jeszcze dane poprzedniego
          konta, więc zapisy mogłyby trafić do niewłaściwej osoby. Odśwież stronę.
        </Text>
        <Button onClick={() => window.location.reload()}>Odśwież</Button>
      </Stack>
    </Modal>
  )
}
