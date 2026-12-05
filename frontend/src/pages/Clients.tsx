import { CrudPage } from '../components/CrudPage'

export default function Clients() {
  return (
    <CrudPage
      title="Klienci"
      endpoint="/clients"
      canDelete
      empty={{ name: '', contact_person: '', email: '', phone: '', address: '', tax_id: '', notes: '' }}
      fields={[
        { key: 'name', label: 'Nazwa / imię i nazwisko', list: true },
        { key: 'contact_person', label: 'Osoba kontaktowa', list: true },
        { key: 'phone', label: 'Telefon', list: true },
        { key: 'email', label: 'E-mail', list: true },
        { key: 'tax_id', label: 'NIP' },
        { key: 'address', label: 'Adres', type: 'textarea' },
        { key: 'notes', label: 'Notatki', type: 'textarea' },
      ]}
    />
  )
}
