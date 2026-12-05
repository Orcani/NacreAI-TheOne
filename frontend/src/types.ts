export interface DatasetSummary {
  image_count: number
  specimen_count: number
  class_count: number
  corrupt_count?: number
  exact_duplicate_count?: number
  near_duplicate_count?: number
  annotations_status: string
  dataset_available?: boolean
  message?: string
}

export interface DatasetImage {
  image_id: string
  relative_path: string
  format: string
  width: number
  height: number
  size_bytes: number
  duplicate_of: string | null
  near_duplicate_of: string | null
  near_duplicate_hamming_distance: number | null
}

export interface ChallengeImportStatus {
  status: string
  annotations_available?: boolean
  image_root_available?: boolean
  message?: string
  annotation_row_count?: number
  image_count?: number
  manifest_row_count?: number
  matched_row_count?: number
  ambiguous_row_count?: number
  image_missing_row_count?: number
  unmatched_row_count?: number
  metadata_missing_image_count?: number
  image_read_error_count?: number
  matching_status_counts?: Record<string, number>
}

export interface ChallengeImportJob {
  job_id: string
  status: string
  stage: string
  result?: ChallengeImportStatus | null
  error?: string | null
}

export interface Health {
  status: string
  service: string
}

export interface ExperimentSummary {
  experiment_id: string
  created_at: string
  feature_family: string
  modality_filter?: string
  image_count: number
  specimen_count: number
  models: string[]
}

export type BaselineFeatureFamily = 'color' | 'texture' | 'frequency' | 'fusion' | 'micro_patch'
export type ExperimentModality = 'all' | 'micro' | 'macro'

export interface ExperimentJob {
  job_id: string
  status: string
  progress: number
  stage: string
  elapsed_seconds: number
  result?: ExperimentResult | null
  error?: string | null
}

export interface ExperimentResult extends Omit<ExperimentSummary, 'models'> {
  seed: number
  feature_count: number
  manifest_sha256: string
  cross_validation?: {
    status: string
    method: string
    requested_folds: number
    fold_count?: number
    reason?: string
    specimen_overlap_count?: number
  }
  split: {
    method: string
    test_size: number
    train_specimen_count: number
    test_specimen_count: number
    specimen_overlap_count: number
  }
  models: Record<string, {
    elapsed_seconds: number
    image_level: { accuracy: number; macro_f1: number; balanced_accuracy: number }
    specimen_level: { accuracy: number; macro_f1: number; balanced_accuracy: number }
    cross_validation?: {
      status: string
      reason?: string
      specimen_level?: { accuracy: number; macro_f1: number; balanced_accuracy: number }
    }
  }>
  scientific_note: string
}

export interface VisionMetrics {
  accuracy: number
  balanced_accuracy: number
  macro_f1: number
}

export interface VisionResourceMetrics {
  duration_seconds: number
  peak_process_memory_bytes: number | null
  peak_gpu_memory_bytes: number | null
  gpu_energy_wh: number | null
  gpu_energy_measurement: string
  gpu_energy_unavailable_reason: string | null
}

export interface VisionModelRecord {
  model_id: string
  experiment_id: string
  backbone_id: string
  display_name: string
  pretrained_model: string
  modality: string
  image_count: number
  specimen_count: number
  class_labels: string[]
  created_at: string
  metrics: {
    display_name: string
    pretrained_model: string
    image_level: VisionMetrics
    specimen_level: VisionMetrics
    cross_validation: {
      status: string
      fold_count?: number
      specimen_level?: VisionMetrics
      reason?: string
    }
    elapsed_seconds: number
    resources: VisionResourceMetrics
  }
}

export type VisionBackboneId = 'dinov2_vit_b14' | 'convnext_tiny' | 'efficientnetv2_s'

export interface VisionModels {
  items: VisionModelRecord[]
  total: number
  active_model_id: string | null
}

export interface VisionBenchmarkResult {
  experiment_id: string
  created_at: string
  manifest_sha256: string
  modality_filter: string
  backbones: VisionBackboneId[]
  image_count: number
  specimen_count: number
  class_labels: string[]
  split: {
    method: string
    test_size: number
    train_specimen_count: number
    test_specimen_count: number
    specimen_overlap_count: number
  }
  models: Record<string, VisionModelRecord['metrics']>
  scientific_note: string
}

export interface VisionBenchmarkSummary {
  experiment_id: string
  created_at: string
  modality_filter: string
  image_count: number
  specimen_count: number
  models: string[]
}

export interface VisionBenchmarkJob {
  job_id: string
  status: string
  progress: number
  stage: string
  elapsed_seconds: number
  result?: VisionBenchmarkResult | null
  error?: string | null
}

export interface IdentificationResult {
  prediction_id: string
  generated_at: string
  model_id: string
  backbone_id: string
  backbone_name: string
  scientific_note: string
  items: Array<{
    filename: string
    sha256: string
    width: number
    height: number
    format: string
    predicted_label: string
    confidence: number
    class_probabilities: Record<string, number>
    nearest_specimens: Array<{
      specimen_id: string
      label: string
      image_path: string
      cosine_similarity: number
    }>
  }>
}

export interface PredictionHistoryEntry {
  prediction_id: string
  generated_at: string
  backbone_name: string
  image_count: number
  predicted_labels: string[]
}

export interface EnvironmentalSummary {
  measurements_available: boolean
  message: string
  active_model_id: string | null
  runs: Array<{
    experiment_id: string
    model_id: string
    model_name: string
    metrics: VisionResourceMetrics
  }>
  latest_inference_benchmark: InferenceResourceBenchmarkResult | null
}

export interface InferenceResourceBenchmarkResult {
  run_id: string
  experiment_id: string
  generated_at: string
  manifest_sha256: string
  sample_sha256: string
  modality: string
  sample_count: number
  specimen_count: number
  sample_policy: string
  warmup_batches: number
  repetitions: number
  device: string
  scientific_note: string
  models: Array<{
    model_id: string
    backbone_id: string
    model_name: string
    specimen_macro_f1: number
    median_duration_seconds: number
    median_ms_per_image: number
    ms_per_image_range: [number, number]
    median_gpu_energy_wh_per_image: number | null
    gpu_energy_wh_per_image_range: [number, number] | null
    energy_measured_repeats: number
    peak_process_memory_bytes: number | null
    peak_gpu_memory_bytes: number | null
    gpu_energy_measurement: string
    gpu_energy_unavailable_reason: string | null
  }>
}

export interface InferenceResourceBenchmarkJob {
  job_id: string
  status: string
  progress: number
  stage: string
  elapsed_seconds: number
  result?: InferenceResourceBenchmarkResult | null
  error?: string | null
}

export interface AnalysisResult {
  metadata: { width: number; height: number; format: string; sha256: string }
  features: {
    color: {
      rgb_mean: number[]
      hsv_mean: number[]
      lab_mean: number[]
      brightness_mean: number
      saturation_mean: number
      rgb_histogram: number[][]
    }
    texture: { glcm: Record<string, number>; entropy_bits: number; lbp_histogram: number[] }
    frequency: Record<string, number>
  }
  interpretation: string
}

