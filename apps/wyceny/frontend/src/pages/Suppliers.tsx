import { Badge } from '@mantine/core'
import { fmtNum } from '../api'
import { CrudPage } from '../components/CrudPage'
import { useAppConfig } from '../appConfig'

export default function Suppliers() {
  const cfg = useAppConfig()
  return (
    <CrudPage
      title="Dostawcy"
      endpoint="/suppliers"
      canDelete
      intro="Każdy produkt może mieć różne ceny u różnych dostawców. Rabat dostawcy jest stosowany, gdy wprowadzasz lub importujesz cenę katalogową. Integracje API z hurtowniami nie są jeszcze dostępne – cenniki importuj z Excel/CSV w Bazie materiałów."
      empty={{ name: '', contact: '', email: '', phone: '', country: 'PL', currency: 'PLN', discount_pct: 0, terms: '', active: true }}
      fields={[
        {
          key: 'name',
          label: 'Nazwa',
          list: true,
          render: (r) => (
            <>
              {r.name}{' '}
              {r.is_demo && (
                <Badge size="xs" color="orange" className="demo-badge">
                  DEMO
                </Badge>
              )}
            </>
          ),
        },
        { key: 'country', label: 'Kraj', type: 'select', options: cfg.enabled_markets, list: true, more: true },
        { key: 'currency', label: 'Waluta', type: 'select', options: cfg.currencies, list: true, more: true },
        { key: 'discount_pct', label: 'Rabat [%]', type: 'number', list: true, render: (r) => `${fmtNum(r.discount_pct)}%` },
        { key: 'phone', label: 'Telefon' },
        { key: 'email', label: 'E-mail', list: true },
        { key: 'active', label: 'Aktywny', type: 'switch', more: true },
        { key: 'contact', label: 'Dane kontaktowe', type: 'textarea' },
        { key: 'terms', label: 'Indywidualne warunki handlowe', type: 'textarea', more: true },
      ]}
    />
  )
}
