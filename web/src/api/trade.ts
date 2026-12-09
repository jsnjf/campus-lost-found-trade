import { apiGet, apiPost, http } from './request'
import type { FoundItemOut, Page } from '@/types'

export type ProductStatus = 'draft' | 'on_sale' | 'reserved' | 'sold' | 'removed' | 'frozen'
export interface Product {
  id: number
  source_found_id: number
  title: string
  description: string
  category: string
  images: string[]
  price: string | null
  seller_id: number | null
  status: ProductStatus
  listed_at: string | null
  sold_at: string | null
}
export interface AdminProduct extends Product {
  source_snapshot: { finder_id: number; publicized_at: string; claim_deadline_at: string; description: string }
  disposal_basis: string
  review_note: string
}
export interface TradeOrder {
  id: number
  product_id: number
  buyer_id: number
  seller_id: number
  price: string
  status: 'pending' | 'completed' | 'canceled'
  created_at: string
  // 来源拾物：IM 会话只能按 found_id 建，「联系拾得者」靠它复用拾物会话。
  // 仅列表 / 详情接口返回，下单与状态流转的响应里为 null。
  source_found_id?: number | null
}
export interface OwnershipReview {
  id: number
  product_id: number
  applicant_id: number
  evidence: string
  status: 'pending' | 'rejected' | 'upheld' | 'returned'
  resolution: string
}
export interface FoundHistory {
  item: FoundItemOut
  circulation: { product_id: number | null; stage: string; reasons: string[]; claim_deadline_at: string | null }
}
export interface DraftInput {
  title: string
  description: string
  price: string | null
  seller_id: number | null
  disposal_basis?: string
}

export const productLabels: Record<string, string> = {
  draft: '待审核', on_sale: '在售', reserved: '已预订', sold: '已售出', removed: '已下架', frozen: '归属核验中',
  claiming: '公示认领中', returned: '已归还',
}
export const orderLabels = { pending: '待线下交付', completed: '已完成', canceled: '已取消' }
export const reviewLabels = { pending: '待核验', rejected: '已驳回', upheld: '归属成立', returned: '已归还' }
/** 不可转售原因码 → 中文（来源：circulation_service.eligibility 的 reasons.append） */
export const reasonLabels: Record<string, string> = {
  deadline_not_set: '未设置公示期限',
  not_due: '公示期未满',
  deleted: '记录已删除',
  resolved: '已归还或已处理',
  not_in_custody: '物品不在保管中',
  excluded_category: '该分类不参与转售',
  claim_in_progress: '认领处理中',
  already_converted: '已进入交易处置',
  ownership_review_pending: '有未结的归属核验',
}
export function reasonText(code: string): string {
  return reasonLabels[code] || code
}
export function tradeDate(value?: string | null): string {
  if (!value) return '未设置'
  const normalized = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + 'Z'
  return new Date(normalized).toLocaleString('zh-CN', { hour12: false })
}
export const tradeApi = {
  products: (params: Record<string, unknown>) => apiGet<Page<Product>>('/products', params),
  product: (id: number) => apiGet<Product>(`/products/${id}`),
  buy: (product_id: number) => apiPost<TradeOrder>('/orders', { product_id }),
  orders: (page: number) => apiGet<Page<TradeOrder>>('/orders', { page, page_size: 12 }),
  orderAction: (id: number, action: 'cancel' | 'complete') => apiPost<TradeOrder>(`/orders/${id}/${action}`),
  history: (page: number) => apiGet<Page<FoundHistory>>('/users/me/found-items/history', { page, page_size: 12 }),
  report: (id: number, evidence: string) => apiPost<OwnershipReview>(`/products/${id}/ownership-reviews`, { evidence }),
  reviews: (admin: boolean, page: number) => apiGet<Page<OwnershipReview>>(
    admin ? '/admin/ownership-reviews' : '/users/me/ownership-reviews', { page, page_size: 12 }),
  adminProducts: (status: string, page: number) => apiGet<Page<AdminProduct>>('/admin/products', { status: status || undefined, page, page_size: 12 }),
  // 认领期限调整：后端只返回「已到期」的候选拾物，因此这个列表天然就是"待转售/待延期"队列
  candidates: (page: number) => apiGet<Page<FoundHistory>>('/admin/circulation/candidates', { page, page_size: 12 }),
  extendClaimDeadline: (foundId: number, data: { claim_deadline_at: string; reason: string }) =>
    apiPost<FoundItemOut>(`/admin/found-items/${foundId}/claim-deadline`, data),
  adminProduct: (id: number) => apiGet<AdminProduct>(`/admin/products/${id}`),
  saveDraft: async (id: number, data: DraftInput): Promise<AdminProduct> =>
    await http.patch(`/admin/products/${id}/draft`, data) as unknown as AdminProduct,
  // 草稿换图：后端是整组替换（不是追加），所以必须一次把选中的图全部提交。
  // 传 FormData 时 axios 会自动带 multipart boundary，见 request.ts 的请求拦截。
  uploadDraftImages: (id: number, files: File[]) => {
    const form = new FormData()
    files.forEach((file) => form.append('images', file))
    return apiPost<{ image_paths: string[]; product: AdminProduct }>(`/admin/products/${id}/images`, form)
  },
  approve: (id: number) => apiPost<AdminProduct>(`/admin/products/${id}/approve`, {
    custody_confirmed: true, public_content_confirmed: true,
  }),
  remove: (id: number, action: 'reject' | 'remove', reason: string) => apiPost<AdminProduct>(`/admin/products/${id}/${action}`, { reason }),
  scan: () => apiPost<{ created: number; scanned: number; failed: number }>('/admin/circulation/scan'),
  resolve: (id: number, decision: 'upheld' | 'rejected', reason: string) =>
    apiPost<OwnershipReview>(`/admin/ownership-reviews/${id}/resolve`, { decision, reason }),
  confirmReturn: (id: number, reason: string) => apiPost<OwnershipReview>(`/admin/ownership-reviews/${id}/confirm-return`, { reason }),
}
