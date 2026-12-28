import { defineStore } from 'pinia'
import { apiDownload, apiFetch, apiFetchPage } from '~/services/backendApi'
import type { FlowMeta, FlowRequest, ReminderConfig, ReminderRow } from '~/utils/purchaseFlow'

export interface FlowRow extends Omit<FlowRequest, 'items' | 'events'> {
  items: { id: number, name: string, status: string, status_label: string, priority: string | null, priority_label: string | null, supply_place_label: string | null, receipt_missing: boolean, has_payment: boolean, quantity: number, unit: string, overdue: boolean, stage: { stage_no: number } | null }[]
}
export interface FlowKpi {
  overall: Record<string, number | null>
  by_priority: ({ priority: string, label: string } & Record<string, number | string | null>)[]
  sla: { priority: string, label: string, amount: number, unit: string, unit_label: string }[]
  rows: Record<string, any>[]
  rows_total: number
}

const B = '/purchases/flow'

export const usePurchaseFlowStore = defineStore('purchaseFlow', () => {
  const meta = ref<FlowMeta | null>(null)
  async function loadMeta(force = false) {
    if (!meta.value || force) meta.value = await apiFetch<FlowMeta>(`${B}/meta`)
    return meta.value
  }
  const list = (query: Record<string, string | number | undefined>) => apiFetchPage<FlowRow>(`${B}/requests`, query)
  const fetchOne = (id: number) => apiFetch<FlowRequest>(`${B}/requests/${id}`)
  const create = (body: Record<string, unknown>) => apiFetch<FlowRequest>(`${B}/requests`, { method: 'POST', body })
  const remove = (id: number) => apiFetch<{ id: number, deleted: boolean }>(`${B}/requests/${id}`, { method: 'DELETE' })
  const update = (id: number, body: Record<string, unknown>) => apiFetch<FlowRequest>(`${B}/requests/${id}`, { method: 'PUT', body })
  const post = (id: number, path: string, body: Record<string, unknown> = {}) => apiFetch<FlowRequest>(`${B}/requests/${id}/${path}`, { method: 'POST', body })
  const setStatus = (id: number, status: string, note?: string) => post(id, 'status', { status, note: note || null })
  const setSupplyPlace = (id: number, item: number, supply_place: string, receipt_first?: boolean) =>
    apiFetch<FlowRequest>(`${B}/requests/${id}/items/${item}/supply-place`, { method: 'PUT', body: { supply_place, receipt_first: receipt_first ?? null } })
  const setStageQuantity = (id: number, item: number, quantity: number) =>
    apiFetch<FlowRequest>(`${B}/requests/${id}/items/${item}/stage-quantity`, { method: 'PUT', body: { quantity } })
  const saveQuote = (id: number, item: number, body: Record<string, unknown>, quoteId?: number) =>
    apiFetch<FlowRequest>(`${B}/requests/${id}/items/${item}/quotes${quoteId ? `/${quoteId}` : ''}`, { method: quoteId ? 'PUT' : 'POST', body })
  const deleteQuote = (id: number, item: number, quoteId: number) =>
    apiFetch<FlowRequest>(`${B}/requests/${id}/items/${item}/quotes/${quoteId}`, { method: 'DELETE' })
  const submitToManager = (id: number, item_ids: number[]) => post(id, 'submit-to-manager', { item_ids })
  const decide = (id: number, item: number, body: Record<string, unknown>) => post(id, `items/${item}/decision`, body)
  const pay = (id: number, item: number, body: Record<string, unknown>) => post(id, `items/${item}/payment`, body)
  const transact = (id: number, item: number, body: Record<string, unknown>) => post(id, `items/${item}/transactions`, body)
  const chequeStatus = (id: number, item: number, tx: number, body: Record<string, unknown>) => post(id, `items/${item}/transactions/${tx}/cheque-status`, body)
  const financeReturn = (id: number, delay_reason?: string) => post(id, 'finance-return', delay_reason ? { delay_reason } : {})
  const itemStatus = (id: number, item: number, body: Record<string, unknown>) => post(id, `items/${item}/status`, body)
  const receipt = (id: number, item: number, file_id: string) => post(id, `items/${item}/receipt`, { file_id })
  // «درخواست تغییر اطلاعات»: the expert asks, procurement approves (request is handed back for correction) or rejects
  const requestChange = (id: number, reason: string) => post(id, 'change-request', { reason })
  const decideChange = (id: number, action: 'APPROVE' | 'REJECT', note?: string) => post(id, 'change-request/decision', { action, note: note || null })

  // delivery follow-up + reminders
  const put = (id: number, path: string, body: Record<string, unknown>) => apiFetch<FlowRequest>(`${B}/requests/${id}/${path}`, { method: 'PUT', body })
  const setDeliveryDue = (id: number, item: number, due_date: string) => put(id, `items/${item}/delivery-due`, { due_date })
  const setResponsible = (id: number, item: number, user_id: number | null) => put(id, `items/${item}/responsible`, { user_id })
  const followup = (id: number, item: number, note: string) => post(id, `items/${item}/followup`, { note: note || null })
  const deliver = (id: number, item: number, body: Record<string, unknown>) => post(id, `items/${item}/delivery`, body)
  const reminders = () => apiFetch<ReminderRow[]>(`${B}/reminders`)
  const reminderConfig = () => apiFetch<ReminderConfig>(`${B}/reminders/config`)
  const saveReminderConfig = (body: ReminderConfig) => apiFetch<ReminderConfig>(`${B}/reminders/config`, { method: 'PUT', body: body as unknown as Record<string, unknown> })

  const kpi = (query: Record<string, string | undefined>) => apiFetch<FlowKpi>(`${B}/kpi`, { query })
  const exportKpi = (query: Record<string, string | undefined>) =>
    apiDownload(`${B}/kpi/export`, query, `purchase-timing-${new Date().toISOString().slice(0, 10)}.xlsx`)

  const options = (kind?: string) => apiFetch<{ id: number, kind: string, label: string, sort_order: number, is_active: boolean, used_count: number }[]>(`${B}/options`, { query: { kind } })
  const saveOption = (body: Record<string, unknown>, id?: number) => apiFetch(`${B}/options${id ? `/${id}` : ''}`, { method: id ? 'PATCH' : 'POST', body })
  const deleteOption = (id: number) => apiFetch(`${B}/options/${id}`, { method: 'DELETE' })
  const saveVat = (rate: number) => apiFetch(`${B}/vat`, { method: 'PUT', body: { rate } })
  const saveSla = (rows: { priority: string, amount: number, unit: string }[]) => apiFetch(`${B}/sla`, { method: 'PUT', body: { rows } })

  return { meta, loadMeta, list, fetchOne, create, update, remove, setStatus, setSupplyPlace, setStageQuantity, saveQuote, deleteQuote, submitToManager, decide, pay, transact, setDeliveryDue, setResponsible, followup, deliver, reminders, reminderConfig, saveReminderConfig, chequeStatus, financeReturn, itemStatus, receipt, requestChange, decideChange, kpi, exportKpi, options, saveOption, deleteOption, saveSla, saveVat }
})
