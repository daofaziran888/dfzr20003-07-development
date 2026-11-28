import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

async function fetchJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    throw new Error(`接口返回 ${response.status}，数据未更新`)
  }
  return (await response.json()) as T
}

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ── 跨所续学 ────────────────────────────────────────────────────

async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const payload = (await response.json()) as any
  if (!response.ok && payload?.detail && !payload?.message) {
    // FastAPI 业务校验返回 400 + detail，转成页面统一的 { ok, message }。
    return { ...payload, ok: false, message: String(payload.detail) } as T
  }
  return payload as T
}

export async function loadApprenticeProgress(apprenticeId: number): Promise<any> {
  return await fetchJson<any>(`/api/continuation/apprentice/${apprenticeId}/progress`)
}

export async function loadContinuationCandidates(
  apprenticeId: number,
  process?: string,
): Promise<any> {
  const params = new URLSearchParams({ apprentice_id: String(apprenticeId) })
  if (process) params.set('process', process)
  return await fetchJson<any>(`/api/continuation/candidates?${params.toString()}`)
}

export async function loadClassSeats(classId: number): Promise<any> {
  return await fetchJson<any>(`/api/continuation/classes/${classId}/seats`)
}

export async function loadEnrollments(params: Record<string, string> = {}): Promise<any> {
  const query = new URLSearchParams(params).toString()
  return await fetchJson<any>(`/api/continuation/enrollments?${query}`)
}

export async function submitEnrollment(values: {
  apprentice_id: number
  class_id: number
  credential_id?: number | null
  remark?: string
}): Promise<any> {
  return await postJson<any>('/api/continuation/enrollments', values)
}

export async function confirmEnrollment(enrollmentId: number): Promise<any> {
  return await postJson<any>(`/api/continuation/enrollments/${enrollmentId}/confirm`)
}

export async function cancelEnrollment(enrollmentId: number, reason = ''): Promise<any> {
  return await postJson<any>(`/api/continuation/enrollments/${enrollmentId}/cancel`, { reason })
}

export async function applyExemption(enrollmentId: number): Promise<any> {
  return await postJson<any>(`/api/continuation/enrollments/${enrollmentId}/exemption`)
}

export async function submitScoreCorrection(values: {
  apprentice_id: number
  process: string
  original_class_id: number
  corrected_conclusion: string
  master_name?: string
  reason?: string
}): Promise<any> {
  return await postJson<any>('/api/continuation/score-corrections', values)
}

export async function cancelClass(classId: number, reason = ''): Promise<any> {
  return await postJson<any>(`/api/continuation/classes/${classId}/cancel`, { reason })
}
