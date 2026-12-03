import type { AnalysisResult, ChallengeImportJob, ChallengeImportStatus, DatasetImage, DatasetSummary, ExperimentResult, ExperimentSummary, Health } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init)
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail ?? `API request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/health'),
  summary: () => request<DatasetSummary>('/api/dataset/summary'),
  challengeImportStatus: () => request<ChallengeImportStatus>('/api/dataset/challenge/status'),
  startChallengeImport: () => request<ChallengeImportJob>('/api/dataset/challenge/import', { method: 'POST' }),
  challengeImportJob: (jobId: string) => request<ChallengeImportJob>(
    `/api/dataset/challenge/import/${encodeURIComponent(jobId)}`,
  ),
  datasetImages: (options: { q?: string; duplicatesOnly?: boolean; offset?: number; limit?: number } = {}) => {
    const params = new URLSearchParams()
    if (options.q) params.set('q', options.q)
    if (options.duplicatesOnly) params.set('duplicates_only', 'true')
    params.set('offset', String(options.offset ?? 0))
    params.set('limit', String(options.limit ?? 24))
    return request<{ items: DatasetImage[]; total: number; offset: number; limit: number }>(`/api/dataset/images?${params}`)
  },
  datasetImageUrl: (imageId: string) => `${API_BASE}/api/dataset/images/${encodeURIComponent(imageId)}`,
  datasetImageFeatures: (imageId: string) => request<AnalysisResult>(`/api/dataset/images/${encodeURIComponent(imageId)}/features`),
  analyze: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<AnalysisResult>('/api/images/analyze', { method: 'POST', body: form })
  },
  startAudit: () => request<{ job_id: string; status: string }>('/api/audit/run', { method: 'POST' }),
  auditStatus: (jobId: string) => request<{
    status: string
    progress: number
    stage: string
    result?: DatasetSummary
    error?: string
  }>(`/api/audit/status/${encodeURIComponent(jobId)}`),
  experiments: () => request<{ items: ExperimentSummary[]; total: number }>('/api/experiments'),
  experiment: (id: string) => request<ExperimentResult>(`/api/experiments/${encodeURIComponent(id)}`),
}

