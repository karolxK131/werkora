import {
  Alert,
  Badge,
  Button,
  Card,
  Drawer,
  FileButton,
  Group,
  Menu,
  Modal,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { IconDownload, IconPlus, IconSearch, IconUpload } from '@tabler/icons-react'
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useCanEdit, useCanSeeCosts } from '../App'
import { api, download, fmtDateTime, fmtMoney, notifyError, notifyOk } from '../api'
import { useAppConfig, withCurrent } from '../appConfig'

const EMPTY = { code: '', name: '', category_id: null, unit: 'szt', manufacturer: '', catalog_no: '', ean: '', image_url: '', vat_rate: '23', attributes: {}, modules: null, description: '' }

function MaterialDrawer({ id, opened, onClose }: { id: number | null; opened: boolean; onClose: () => void }) {
  const cfg = useAppConfig()
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const cats = useQuery({ queryKey: ['categories'], queryFn: () => api('/material-categories') })
  const costs = useCanSeeCosts()
  const sups = useQuery({ queryKey: ['suppliers'], queryFn: () => api('/suppliers'), enabled: costs })
  const m = useQuery({ queryKey: ['material', id], queryFn: () => api(`/materials/${id}`), enabled: !!id && opened })
  const [f, setF] = useState<any>(EMPTY)
  const [price, setPrice] = useState<any>({ supplier_id: null, currency: 'PLN', list_price: '', purchase_price: '', sell_price: '' })
  useEffect(() => {
    if (!id) setF(EMPTY)
    else if (m.data) setF({ ...m.data, manufacturer: m.data.manufacturer || '', modules: m.data.modules })
  }, [id, m.data, opened])
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))
  const setAttr = (k: string, v: string) => setF((x: any) => ({ ...x, attributes: { ...(x.attributes || {}), [k]: v } }))
  const catName = (c: any) => {
    const parent = cats.data?.find((x: any) => x.id === c.parent_id)
    return parent ? `${parent.name} / ${c.name}` : c.name
  }

  async function save() {
    try {
      const body = { ...f, category_id: f.category_id ? Number(f.category_id) : null, vat_rate: String(f.vat_rate), modules: f.modules === '' || f.modules == null ? null : String(f.modules) }
      for (const k of ['id', 'category', 'current_prices', 'price_history', 'comparison', 'created_at', 'updated_at', 'archived', 'is_demo', 'manufacturer_id']) delete body[k]
      const r = id ? await api(`/materials/${id}`, { method: 'PUT', body }) : await api('/materials', { body })
      qc.invalidateQueries({ queryKey: ['materials'] })
      qc.invalidateQueries({ queryKey: ['materials-all'] })
      qc.setQueryData(['material', r.id], r)
      notifyOk('Zapisano materiał')
      if (!id) onClose()
    } catch (e) {
      notifyError(e)
    }
  }

  async function addPrice() {
    try {
      const body: any = { supplier_id: Number(price.supplier_id), currency: price.currency }
      for (const k of ['list_price', 'purchase_price', 'sell_price']) body[k] = price[k] === '' ? null : String(price[k]).replace(/\s/g, '').replace(',', '.')
      const r = await api(`/materials/${id}/prices`, { body })
      qc.setQueryData(['material', id], r)
      qc.invalidateQueries({ queryKey: ['materials'] })
      setPrice({ ...price, list_price: '', purchase_price: '', sell_price: '' })
      notifyOk('Dodano cenę – poprzednia zostaje w historii')
      ;(r.warnings || []).forEach((w: string) => notifyError(new Error(w)))
    } catch (e) {
      notifyError(e)
    }
  }

  const isCable = (f.code || '').startsWith('PRZ') || Object.keys(f.attributes || {}).length > 0

  return (
    <Drawer opened={opened} onClose={onClose} position="right" size="xl" title={id ? f.name : 'Nowy materiał'}>
      <Stack>
        {f.is_demo && <Badge color="orange">Pozycja startowa – ceny DEMO są fikcyjne</Badge>}
        <SimpleGrid cols={2}>
          <TextInput label="Kod" required value={f.code} disabled={!canEdit} onChange={(e) => set('code', e.currentTarget.value)} />
          <TextInput label="Jednostka miary" value={f.unit} disabled={!canEdit} onChange={(e) => set('unit', e.currentTarget.value)} />
        </SimpleGrid>
        <TextInput label="Nazwa" required value={f.name} disabled={!canEdit} onChange={(e) => set('name', e.currentTarget.value)} />
        <SimpleGrid cols={2}>
          <Select label="Kategoria" searchable clearable data={(cats.data || []).map((c: any) => ({ value: String(c.id), label: catName(c) }))} value={f.category_id ? String(f.category_id) : null} disabled={!canEdit} onChange={(v) => set('category_id', v)} />
          <TextInput label="Producent" value={f.manufacturer} disabled={!canEdit} onChange={(e) => set('manufacturer', e.currentTarget.value)} />
          <TextInput label="Nr katalogowy" value={f.catalog_no} disabled={!canEdit} onChange={(e) => set('catalog_no', e.currentTarget.value)} />
          <TextInput label="EAN" value={f.ean} disabled={!canEdit} onChange={(e) => set('ean', e.currentTarget.value)} />
          <Select
            label="VAT materiału [%]"
            description="informacyjnie – wycena liczy VAT wg stawki projektu"
            data={['23', '19', '8', '7', '5', '0']}
            value={String(Number(f.vat_rate))}
            disabled={!canEdit}
            onChange={(v) => set('vat_rate', v)}
          />
          <NumberInput label="Szerokość [moduły TH35]" description="dla aparatury modułowej" decimalSeparator="," value={f.modules == null ? '' : Number(f.modules)} disabled={!canEdit} onChange={(v) => set('modules', v)} />
        </SimpleGrid>
        <TextInput label="Zdjęcie (adres URL)" value={f.image_url} disabled={!canEdit} onChange={(e) => set('image_url', e.currentTarget.value)} />
        {f.image_url && <img src={f.image_url} alt="" style={{ maxHeight: 120, objectFit: 'contain' }} />}
        {isCable && (
          <SimpleGrid cols={4}>
            <TextInput label="Typ" value={f.attributes?.typ || ''} disabled={!canEdit} onChange={(e) => setAttr('typ', e.currentTarget.value)} />
            <TextInput label="Liczba żył" value={f.attributes?.zyly || ''} disabled={!canEdit} onChange={(e) => setAttr('zyly', e.currentTarget.value)} />
            <TextInput label="Przekrój [mm²]" value={f.attributes?.przekroj || ''} disabled={!canEdit} onChange={(e) => setAttr('przekroj', e.currentTarget.value)} />
            <TextInput label="Materiał żyły" value={f.attributes?.material_zyly || ''} disabled={!canEdit} onChange={(e) => setAttr('material_zyly', e.currentTarget.value)} />
          </SimpleGrid>
        )}
        <Textarea label="Opis" autosize value={f.description} disabled={!canEdit} onChange={(e) => set('description', e.currentTarget.value)} />
        {canEdit && (
          <Group justify="flex-end">
            <Button onClick={save}>Zapisz</Button>
          </Group>
        )}
        {id && m.data && costs && (
          <>
            <Title order={5}>Ceny u dostawców (aktualne)</Title>
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Dostawca</Table.Th>
                  <Table.Th>Waluta</Table.Th>
                  <Table.Th className="num">Katalogowa</Table.Th>
                  <Table.Th className="num">Zakupu</Table.Th>
                  <Table.Th className="num">Sprzedaży</Table.Th>
                  <Table.Th>Od</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {m.data.comparison.map((c: any, i: number) => (
                  <Table.Tr key={i}>
                    <Table.Td>
                      {c.supplier} {c.best && <Badge size="xs" color="teal">najkorzystniejsza</Badge>} {c.is_demo && <Badge size="xs" color="orange" className="demo-badge">DEMO</Badge>}
                    </Table.Td>
                    <Table.Td>{c.currency}</Table.Td>
                    <Table.Td className="num">{c.list_price ? fmtMoney(c.list_price) : '–'}</Table.Td>
                    <Table.Td className="num">{fmtMoney(c.purchase_price)}</Table.Td>
                    <Table.Td className="num">{c.sell_price ? fmtMoney(c.sell_price) : '–'}</Table.Td>
                    <Table.Td>{fmtDateTime(c.valid_from)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            {canEdit && (
              <Card withBorder p="sm">
                <Text size="sm" fw={500} mb="xs">
                  Nowa cena (dopisywana do historii)
                </Text>
                <SimpleGrid cols={{ base: 2, sm: 5 }}>
                  <Select
                    label="Dostawca"
                    data={(sups.data || []).map((s: any) => ({ value: String(s.id), label: s.name }))}
                    value={price.supplier_id}
                    onChange={(v) => {
                      const s = sups.data?.find((x: any) => String(x.id) === v)
                      setPrice({ ...price, supplier_id: v, currency: s?.currency || price.currency })
                    }}
                  />
                  <Select label="Waluta" data={withCurrent(cfg.currencies, price.currency)} value={price.currency} onChange={(v) => setPrice({ ...price, currency: v })} />
                  <TextInput label="Katalogowa" description="rabat dostawcy" value={price.list_price} onChange={(e) => setPrice({ ...price, list_price: e.currentTarget.value })} />
                  <TextInput label="Zakupu" value={price.purchase_price} onChange={(e) => setPrice({ ...price, purchase_price: e.currentTarget.value })} />
                  <TextInput label="Sprzedaży" value={price.sell_price} onChange={(e) => setPrice({ ...price, sell_price: e.currentTarget.value })} />
                </SimpleGrid>
                <Button mt="sm" size="xs" disabled={!price.supplier_id || (!price.purchase_price && !price.list_price)} onClick={addPrice}>
                  Dodaj cenę
                </Button>
              </Card>
            )}
            <Title order={5}>Historia cen</Title>
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Data</Table.Th>
                  <Table.Th>Dostawca</Table.Th>
                  <Table.Th className="num">Zakupu</Table.Th>
                  <Table.Th>Źródło</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {m.data.price_history.map((h: any) => (
                  <Table.Tr key={h.id}>
                    <Table.Td>{fmtDateTime(h.valid_from)}</Table.Td>
                    <Table.Td>{h.supplier}</Table.Td>
                    <Table.Td className="num">{fmtMoney(h.purchase_price, h.currency)}</Table.Td>
                    <Table.Td>{h.source}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            {canEdit && (
              <Group>
                <Button
                  variant="subtle"
                  color="orange"
                  onClick={async () => {
                    await api(`/materials/${id}/archive?archived=${!m.data.archived}`, { method: 'POST' })
                    qc.invalidateQueries({ queryKey: ['materials'] })
                    onClose()
                  }}
                >
                  {m.data.archived ? 'Przywróć z archiwum' : 'Archiwizuj'}
                </Button>
                <Button
                  variant="subtle"
                  color="red"
                  onClick={async () => {
                    if (!window.confirm('Usunąć materiał na stałe? Możliwe tylko, jeśli nie jest nigdzie używany.')) return
                    try {
                      await api(`/materials/${id}`, { method: 'DELETE' })
                      qc.invalidateQueries({ queryKey: ['materials'] })
                      onClose()
                    } catch (e) {
                      notifyError(e)
                    }
                  }}
                >
                  Usuń
                </Button>
              </Group>
            )}
          </>
        )}
      </Stack>
    </Drawer>
  )
}

export default function Materials() {
  const costs = useCanSeeCosts()
  const cfg = useAppConfig()
  const showEur = cfg.currencies.includes('EUR')
  const qc = useQueryClient()
  const canEdit = useCanEdit()
  const [q, setQ] = useState('')
  const [cat, setCat] = useState<string | null>(null)
  const [archived, setArchived] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [opened, setOpened] = useState(false)
  const cats = useQuery({ queryKey: ['categories'], queryFn: () => api('/material-categories') })
  // Lista dociągana partiami (przycisk „Pokaż więcej”) – nie ucinamy po cichu do pierwszych N pozycji
  const PAGE = 200
  const list = useInfiniteQuery({
    queryKey: ['materials', q, cat, archived],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api(`/materials?q=${encodeURIComponent(q)}&archived=${archived}${cat ? `&category_id=${cat}` : ''}&limit=${PAGE}&offset=${pageParam}`),
    getNextPageParam: (last: any, pages: any[]) => {
      const loaded = pages.reduce((n, p) => n + p.items.length, 0)
      return loaded < last.total && last.items.length > 0 ? loaded : undefined
    },
  })
  const items = (list.data?.pages || []).flatMap((p: any) => p.items)
  const data = { total: list.data?.pages[0]?.total ?? 0, items }
  const [importFile, setImportFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<any | null>(null)
  const [importing, setImporting] = useState(false)
  const topCats = (cats.data || []).filter((c: any) => !c.parent_id)

  async function sendImport(file: File, opts: { dry_run: boolean; confirm_new_suppliers?: boolean }) {
    const form = new FormData()
    form.append('file', file)
    const qs = `dry_run=${opts.dry_run}&confirm_new_suppliers=${!!opts.confirm_new_suppliers}`
    return api(`/materials/import?${qs}`, { form, method: 'POST' })
  }

  // Krok 1: podgląd bez zapisu (nowe/zmienione pozycje, nowi dostawcy, ostrzeżenia, błędy z numerem wiersza)
  async function doImport(file: File | null) {
    if (!file) return
    setImporting(true)
    try {
      setPreview(await sendImport(file, { dry_run: true }))
      setImportFile(file)
    } catch (e) {
      notifyError(e)
    } finally {
      setImporting(false)
    }
  }

  // Krok 2: zapis po potwierdzeniu (nowych dostawców zakładamy tylko za zgodą)
  async function confirmImport() {
    if (!importFile || importing) return
    setImporting(true)
    try {
      const r = await sendImport(importFile, { dry_run: false, confirm_new_suppliers: (preview?.new_suppliers || []).length > 0 })
      if (r.errors.length) notifyError(new Error(`Import odrzucony (nic nie zapisano): ${r.errors.slice(0, 5).join('; ')}`))
      else notifyOk(`Zaimportowano: nowe ${r.created}, zaktualizowane ${r.updated}, ceny ${r.prices}`)
      qc.invalidateQueries({ queryKey: ['materials'] })
      qc.invalidateQueries({ queryKey: ['materials-all'] })
      qc.invalidateQueries({ queryKey: ['suppliers'] })
      setPreview(null)
      setImportFile(null)
    } catch (e) {
      notifyError(e)
    } finally {
      setImporting(false)
    }
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Baza materiałów</Title>
        <Group gap="xs">
          {canEdit && (
            <FileButton onChange={doImport} accept=".csv,.xlsx">
              {(props) => (
                <Button variant="default" leftSection={<IconUpload size={16} />} {...props}>
                  Import CSV/Excel
                </Button>
              )}
            </FileButton>
          )}
          {costs && (
          <Menu>
            <Menu.Target>
              <Button variant="default" leftSection={<IconDownload size={16} />}>
                Eksport
              </Button>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item onClick={() => download('/materials/export/xlsx').catch(notifyError)}>Excel (.xlsx)</Menu.Item>
              <Menu.Item onClick={() => download('/materials/export/csv').catch(notifyError)}>CSV</Menu.Item>
              <Menu.Item onClick={() => download('/materials-import-template').catch(notifyError)}>Szablon importu</Menu.Item>
            </Menu.Dropdown>
          </Menu>
          )}
          {canEdit && (
            <Button
              leftSection={<IconPlus size={16} />}
              onClick={() => {
                setSel(null)
                setOpened(true)
              }}
            >
              Nowy materiał
            </Button>
          )}
        </Group>
      </Group>
      <Card withBorder>
        <Group mb="sm">
          <TextInput placeholder="Szukaj: nazwa, kod, nr katalogowy, EAN" leftSection={<IconSearch size={16} />} value={q} onChange={(e) => setQ(e.currentTarget.value)} style={{ flex: 1, minWidth: 220 }} />
          <Select placeholder="Kategoria" clearable data={topCats.map((c: any) => ({ value: String(c.id), label: c.name }))} value={cat} onChange={setCat} />
          <Switch label="Archiwum" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
        </Group>
        <Text size="xs" c="dimmed" mb="xs">
          {data?.total ?? 0} pozycji.{costs && ' Ceny są przypisane do produktu, dostawcy i waluty; każda zmiana ceny trafia do historii.'}
        </Text>
        <div className="table-scroll">
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Kod</Table.Th>
                <Table.Th>Nazwa</Table.Th>
                <Table.Th className="hide-mobile">Kategoria</Table.Th>
                <Table.Th>J.m.</Table.Th>
                {costs && <Table.Th className="num">Najniższa cena PLN</Table.Th>}
                {costs && showEur && <Table.Th className="num hide-mobile">Najniższa cena EUR</Table.Th>}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {(data?.items || []).map((m: any) => {
                const best = (cur: string) => (m.current_prices || []).filter((p: any) => p.currency === cur)[0]
                const pl = best('PLN')
                const eu = best('EUR')
                return (
                  <Table.Tr
                    key={m.id}
                    className="clickable"
                    onClick={() => {
                      setSel(m.id)
                      setOpened(true)
                    }}
                  >
                    <Table.Td>{m.code}</Table.Td>
                    <Table.Td>{m.name}</Table.Td>
                    <Table.Td className="hide-mobile">{m.category}</Table.Td>
                    <Table.Td>{m.unit}</Table.Td>
                    {costs && <Table.Td className="num">
                      {pl ? fmtMoney(pl.purchase_price) : <Text span c="red" size="sm">brak</Text>}{' '}
                      {pl?.is_demo && (
                        <Badge size="xs" color="orange" className="demo-badge">
                          DEMO
                        </Badge>
                      )}
                    </Table.Td>}
                    {costs && showEur && <Table.Td className="num hide-mobile">{eu ? fmtMoney(eu.purchase_price) : '–'}</Table.Td>}
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
        </div>
      </Card>
      {list.hasNextPage && (
        <Group justify="center">
          <Button variant="default" loading={list.isFetchingNextPage} onClick={() => list.fetchNextPage()}>
            Pokaż więcej (wyświetlono {items.length} z {data.total})
          </Button>
        </Group>
      )}
      <MaterialDrawer id={sel} opened={opened} onClose={() => setOpened(false)} />
      <Modal
        opened={!!preview}
        onClose={() => {
          setPreview(null)
          setImportFile(null)
        }}
        title={`Podgląd importu: ${importFile?.name ?? ''}`}
        size="lg"
      >
        {preview && (
          <Stack>
            <Text size="sm">
              Nowe materiały: <b>{preview.created}</b>, zaktualizowane: <b>{preview.updated}</b>, nowe ceny: <b>{preview.prices}</b>. Nic nie zostało jeszcze zapisane.
            </Text>
            {(preview.warnings || []).map((w: string, i: number) => (
              <Alert key={i} color="yellow">
                {w}
              </Alert>
            ))}
            {(preview.new_suppliers || []).length > 0 && (
              <Alert color="orange" title="Nowi dostawcy (nie ma ich w bazie)">
                <Stack gap={2}>
                  {preview.new_suppliers.map((s: any) => (
                    <Text size="sm" key={s.name}>
                      „{s.name}” ({s.rows} wierszy){s.similar?.length ? ` – czy chodziło o: ${s.similar.join(', ')}?` : ''}
                    </Text>
                  ))}
                  <Text size="xs">Jeśli to literówki, popraw plik. Potwierdzenie importu założy tych dostawców.</Text>
                </Stack>
              </Alert>
            )}
            {preview.errors.length > 0 && (
              <Alert color="red" title={`Błędy (${preview.errors.length}) – import nie zostanie zapisany`}>
                <Stack gap={2} mah={200} style={{ overflow: 'auto' }}>
                  {preview.errors.slice(0, 50).map((e: string, i: number) => (
                    <Text size="xs" key={i}>
                      {e}
                    </Text>
                  ))}
                </Stack>
              </Alert>
            )}
            <Group justify="flex-end">
              <Button
                variant="default"
                onClick={() => {
                  setPreview(null)
                  setImportFile(null)
                }}
              >
                Anuluj
              </Button>
              <Button onClick={confirmImport} loading={importing} disabled={preview.errors.length > 0}>
                {(preview.new_suppliers || []).length > 0 ? 'Zaimportuj i załóż nowych dostawców' : 'Zaimportuj'}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  )
}
