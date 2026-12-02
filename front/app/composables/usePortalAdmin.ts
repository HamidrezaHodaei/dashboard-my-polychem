// «مدیریت پرتال مشتریان» -- thin typed wrappers over /api/portal-admin/* (staff JWT, portal.* permissions).
import { apiFetch, apiFetchBlob, apiFetchPage } from '~/services/backendApi'

export interface PortalAccount {
  id: number; customer_id: number; company_name: string; username: string
  first_name: string | null; last_name: string | null; full_name: string
  email: string | null; phone: string | null
  access_level: 'VIEWER' | 'ORDERER'; access_level_label: string
  is_active: boolean; locked: boolean; must_change_password: boolean
  last_login_jalali: string | null; last_login_ip: string | null
}
export interface PortalCustomerRow {
  id: number; name: string; national_id: string | null; is_active: boolean
  accounts_count: number; active_accounts: number; last_login_jalali: string | null
}
export interface PortalBracket { id?: number; min_weight: number; price_per_kg: number }

export const ORDER_STATUS_LABELS: Record<string, string> = {
  awaiting_proforma: 'در انتظار پیش‌فاکتور', awaiting_proforma_approval: 'در انتظار تایید پیش‌فاکتور',
  awaiting_bill_issue: 'در انتظار صدور حواله', awaiting_loading: 'آماده بارگیری',
  loading_complete: 'بارگیری شده', delivered: 'تحویل شده', cancelled: 'لغو شده',
}
export const TICKET_STATUS_LABELS: Record<string, string> = {
  open: 'باز', inprogress: 'در حال بررسی (پاسخ مشتری)', awaiting: 'پاسخ داده شد (در انتظار مشتری)', resolved: 'حل شده', closed: 'بسته',
}
export const TICKET_CATEGORY_LABELS: Record<string, string> = {
  financial: 'مالی', technical: 'فنی', billing: 'صورتحساب', order: 'سفارش', product: 'محصول', other: 'سایر',
}
export const PRIORITY_LABELS: Record<string, string> = { low: 'پایین', medium: 'متوسط', high: 'بالا', critical: 'بحرانی' }
export const LEVEL_OPTIONS = [
  { value: 'ORDERER', label: 'قیمت، سفارش و تیکت' },
  { value: 'VIEWER', label: 'فقط مشاهده قیمت' },
]

export function usePortalAdmin() {
  const auth = useAuthStore()
  const can = (key: string) => auth.isAdmin || auth.hasPermission(key)
  const base = '/portal-admin'

  const api = {
    stats: () => apiFetch<Record<string, number>>(`${base}/stats`),
    customers: (q: Record<string, any>) => apiFetchPage<PortalCustomerRow>(`${base}/customers`, q),
    customer: (id: number) => apiFetch<any>(`${base}/customers/${id}`),
    createAccount: (customerId: number, body: any) => apiFetch<PortalAccount>(`${base}/customers/${customerId}/accounts`, { method: 'POST', body }),
    updateAccount: (id: number, body: any) => apiFetch<PortalAccount>(`${base}/accounts/${id}`, { method: 'PUT', body }),
    resetPassword: (id: number, body: any) => apiFetch<PortalAccount>(`${base}/accounts/${id}/reset-password`, { method: 'POST', body }),
    unlock: (id: number) => apiFetch<PortalAccount>(`${base}/accounts/${id}/unlock`, { method: 'POST' }),
    deleteAccount: (id: number) => apiFetch<any>(`${base}/accounts/${id}`, { method: 'DELETE' }),
    activity: (q: Record<string, any>) => apiFetchPage<any>(`${base}/activity`, q),

    priceOverview: () => apiFetch<any>(`${base}/price/overview`),
    save: (kind: 'categories' | 'products' | 'packaging' | 'payment-terms', body: any, id?: number) =>
      apiFetch<any>(`${base}/price/${kind}${id ? `/${id}` : ''}`, { method: id ? 'PUT' : 'POST', body }),
    remove: (kind: 'categories' | 'products' | 'packaging' | 'payment-terms', id: number) =>
      apiFetch<any>(`${base}/price/${kind}/${id}`, { method: 'DELETE' }),
    saveSettings: (body: any) => apiFetch<any>(`${base}/price/settings`, { method: 'PUT', body }),
    specialPrices: (customerId: number) => apiFetch<{ bracket_id: number, price_per_kg: number }[]>(`${base}/price/customers/${customerId}`),
    saveSpecialPrices: (customerId: number, prices: { bracket_id: number, price_per_kg: number | null }[]) =>
      apiFetch<any>(`${base}/price/customers/${customerId}`, { method: 'PUT', body: { prices } }),

    orders: (q: Record<string, any>) => apiFetchPage<any>(`${base}/orders`, q),
    order: (id: number) => apiFetch<any>(`${base}/orders/${id}`),
    updateOrder: (id: number, body: any) => apiFetch<any>(`${base}/orders/${id}`, { method: 'PUT', body }),
    uploadProforma: (id: number, file: File) => {
      const body = new FormData(); body.append('file', file)
      return apiFetch<any>(`${base}/orders/${id}/proforma`, { method: 'POST', body })
    },
    tickets: (q: Record<string, any>) => apiFetchPage<any>(`${base}/tickets`, q),
    ticket: (id: number) => apiFetch<any>(`${base}/tickets/${id}`),
    replyTicket: (id: number, message: string) => apiFetch<any>(`${base}/tickets/${id}/messages`, { method: 'POST', body: { message } }),
    setTicketStatus: (id: number, status: string) => apiFetch<any>(`${base}/tickets/${id}`, { method: 'PUT', body: { status } }),
  }

  async function downloadFile(path: string, name: string) {
    const blob = await apiFetchBlob(`${base}${path}`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return { api, can, downloadFile }
}
