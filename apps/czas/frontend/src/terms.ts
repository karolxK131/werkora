// Formularz warunków zatrudnienia (wspólny dla nowego pracownika i zmiany warunków).

export type TermsForm = {
  valid_from: string
  contract_type: 'UOP' | 'UZ'
  fte: string
  working_time_system: string
  settlement_months: number
  schedule_id: string | null
  position_id: string | null
  team_id: string | null
  manager_user_id: string | null
  contractual_leave_days: number | null
  change_reason: string
}

export const emptyTerms = (valid_from: string): TermsForm => ({
  valid_from,
  contract_type: 'UOP',
  fte: '1',
  working_time_system: 'podstawowy',
  settlement_months: 1,
  schedule_id: null,
  position_id: null,
  team_id: null,
  manager_user_id: null,
  contractual_leave_days: null,
  change_reason: '',
})

const num = (v: string | null) => (v ? Number(v) : null)

/** Ciało żądania dla API (identyfikatory jako liczby). */
export const termsBody = (t: TermsForm) => ({
  ...t,
  schedule_id: num(t.schedule_id),
  position_id: num(t.position_id),
  team_id: num(t.team_id),
  manager_user_id: num(t.manager_user_id),
  change_reason: t.change_reason || null,
})
