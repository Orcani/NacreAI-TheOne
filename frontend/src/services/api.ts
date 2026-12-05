import type { AnalysisResult, BaselineFeatureFamily, ChallengeImportJob, ChallengeImportStatus, DatasetImage, DatasetSummary, EnvironmentalSummary, ExperimentJob, ExperimentModality, ExperimentResult, ExperimentSummary, Health, IdentificationResult, InferenceResourceBenchmarkJob, PredictionHistoryEntry, VisionBackboneId, VisionBenchmarkJob, VisionBenchmarkResult, VisionBenchmarkSummary, VisionModels } from '../types'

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
  datasetImageThumbnailUrl: (imageId: string) => `${API_BASE}/api/dataset/images/${encodeURIComponent(imageId)}/thumbnail`,
  datasetImagePreviewUrl: (imageId: string) => `${API_BASE}/api/dataset/images/${encodeURIComponent(imageId)}/preview`,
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
  startBaseline: (options: {
    family: BaselineFeatureFamily
    modality: ExperimentModality
    confirm_reviewed_manifest: boolean
  }) => request<ExperimentJob>('/api/experiments/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  }),
  experimentJob: (jobId: string) => request<ExperimentJob>(
    `/api/experiments/jobs/${encodeURIComponent(jobId)}`,
  ),
  visionModels: () => request<VisionModels>('/api/models'),
  activateVisionModel: (modelId: string) => request<{ active_model_id: string; model: VisionModels['items'][number] }>(
    `/api/vision/models/${encodeURIComponent(modelId)}/activate`,
    { method: 'POST' },
  ),
  pretrainedBenchmarks: () => request<{ items: VisionBenchmarkSummary[]; total: number }>('/api/vision/benchmarks'),
  pretrainedBenchmark: (id: string) => request<VisionBenchmarkResult>(
    `/api/vision/benchmarks/${encodeURIComponent(id)}`,
  ),
  startPretrainedBenchmark: (options: { modality: ExperimentModality; backbones: VisionBackboneId[]; confirm_reviewed_manifest: boolean }) => request<VisionBenchmarkJob>(
    '/api/vision/benchmark/run',
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(options) },
  ),
  pretrainedBenchmarkJob: (jobId: string) => request<VisionBenchmarkJob>(
    `/api/vision/benchmark/jobs/${encodeURIComponent(jobId)}`,
  ),
  identify: (files: File[]) => {
    const form = new FormData()
    files.forEach(file => form.append('files', file))
    return request<IdentificationResult>('/api/identification/predict', { method: 'POST', body: form })
  },
  predictionHistory: () => request<{ items: PredictionHistoryEntry[]; total: number }>('/api/identification/history'),
  savedPrediction: (predictionId: string) => request<IdentificationResult>(
    `/api/identification/history/${encodeURIComponent(predictionId)}`,
  ),
  predictionHistoryCsvUrl: () => `${API_BASE}/api/identification/history.csv`,
  latestExplainability: () => request<IdentificationResult>('/api/explainability/latest'),
  predictionPreviewUrl: (predictionId: string, imageIndex: number) =>
    `${API_BASE}/api/identification/history/${encodeURIComponent(predictionId)}/images/${imageIndex}`,
  environmentalSummary: () => request<EnvironmentalSummary>('/api/environmental/summary'),
  startInferenceResourceBenchmark: () => request<InferenceResourceBenchmarkJob>(
    '/api/environmental/inference-benchmark/run',
    { method: 'POST' },
  ),
  inferenceResourceBenchmarkJob: (jobId: string) => request<InferenceResourceBenchmarkJob>(
    `/api/environmental/inference-benchmark/jobs/${encodeURIComponent(jobId)}`,
  ),
}

