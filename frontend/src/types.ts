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
  workbook_available?: boolean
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

