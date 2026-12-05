import { useEffect, useState } from 'react'
import { Activity, Check, LoaderCircle, Play, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'
import type {
  EnvironmentalSummary,
  IdentificationResult,
  VisionBackboneId,
  VisionBenchmarkJob,
  VisionBenchmarkResult,
  VisionBenchmarkSummary,
  VisionModels,
} from '../types'

const BENCHMARK_JOB_KEY = 'nacreai:pretrained-benchmark-job'
const BACKBONE_OPTIONS: Array<{ id: VisionBackboneId; label: string }> = [
  { id: 'dinov2_vit_b14', label: 'DINOv2 ViT-B/14' },
  { id: 'convnext_tiny', label: 'ConvNeXt-Tiny' },
  { id: 'efficientnetv2_s', label: 'EfficientNetV2-S' },
]

export function PretrainedBenchmarkPanel() {
  const [models, setModels] = useState<VisionModels | null>(null)
  const [benchmarks, setBenchmarks] = useState<VisionBenchmarkSummary[]>([])
  const [selected, setSelected] = useState<VisionBenchmarkResult | null>(null)
  const [modality, setModality] = useState<'micro' | 'macro' | 'all'>('micro')
  const [backbones, setBackbones] = useState<VisionBackboneId[]>(BACKBONE_OPTIONS.map(option => option.id))
  const [reviewed, setReviewed] = useState(false)
  const [jobId, setJobId] = useState(() => window.sessionStorage.getItem(BENCHMARK_JOB_KEY) ?? '')
  const [jobStatus, setJobStatus] = useState('')
  const [jobStage, setJobStage] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [starting, setStarting] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  async function refresh(selectedId?: string) {
    const [benchmarkResponse, modelResponse] = await Promise.all([
      api.pretrainedBenchmarks(),
      api.visionModels(),
    ])
    setBenchmarks(benchmarkResponse.items)
    setModels(modelResponse)
    const targetId = selectedId ?? benchmarkResponse.items[0]?.experiment_id
    if (targetId) setSelected(await api.pretrainedBenchmark(targetId))
    else setSelected(null)
  }

  useEffect(() => {
    let active = true
    setLoading(true)
    Promise.all([api.pretrainedBenchmarks(), api.visionModels()])
      .then(async ([benchmarkResponse, modelResponse]) => {
        if (!active) return
        setBenchmarks(benchmarkResponse.items)
        setModels(modelResponse)
        if (benchmarkResponse.items[0]) {
          const result = await api.pretrainedBenchmark(benchmarkResponse.items[0].experiment_id)
          if (active) setSelected(result)
        }
      })
      .catch(cause => {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load pretrained model results')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!jobId) return
    let active = true
    const poll = async () => {
      try {
        const job: VisionBenchmarkJob = await api.pretrainedBenchmarkJob(jobId)
        if (!active) return
        setJobStatus(job.status)
        setJobStage(job.stage)
        setElapsed(job.elapsed_seconds)
        if (job.status === 'completed') {
          window.sessionStorage.removeItem(BENCHMARK_JOB_KEY)
          setJobId('')
          if (job.result) setSelected(job.result)
          await refresh(job.result?.experiment_id)
          setNotice('Pretrained model comparison completed. Select a model below to enable identification.')
        } else if (job.status === 'failed') {
          window.sessionStorage.removeItem(BENCHMARK_JOB_KEY)
          setJobId('')
          setError(job.error ?? 'Pretrained benchmark failed')
        }
      } catch (cause) {
        if (!active) return
        window.sessionStorage.removeItem(BENCHMARK_JOB_KEY)
        setJobId('')
        setError(cause instanceof Error ? cause.message : 'Could not read pretrained benchmark status')
      }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 1500)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [jobId])

  async function startBenchmark() {
    setError(null)
    setNotice(null)
    setStarting(true)
    try {
      const job = await api.startPretrainedBenchmark({
        modality,
        backbones,
        confirm_reviewed_manifest: reviewed,
      })
      window.sessionStorage.setItem(BENCHMARK_JOB_KEY, job.job_id)
      setJobStatus(job.status)
      setJobStage(job.stage)
      setElapsed(job.elapsed_seconds)
      setJobId(job.job_id)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start pretrained benchmark')
    } finally {
      setStarting(false)
    }
  }

  async function activate(modelId: string) {
    setError(null)
    setNotice(null)
    try {
      await api.activateVisionModel(modelId)
      const updated = await api.visionModels()
      setModels(updated)
      setNotice('Model selected for AI identification.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not activate this model')
    }
  }

  return <section className="panel baseline-run-panel vision-benchmark">
    <div className="panel-title"><span>SELECT PRETRAINED BACKBONES</span></div>
    <p className="muted-copy">Backbone means model architecture. Select one or more architectures to compare; modality separately chooses which reviewed image rows to process. Each selected backbone uses the same logistic-regression head and specimen-grouped holdout/CV. The jury split is never used.</p>
    <p className="muted-copy">The first run downloads public pretrained weights into the local model cache and may take several minutes. Only the reviewed manifest rows for the selected modality are read.</p>
    <fieldset className="backbone-picker" disabled={!!jobId || starting}>
      <legend>Backbones to compare</legend>
      {BACKBONE_OPTIONS.map(option => <label key={option.id}>
        <input
          type="checkbox"
          checked={backbones.includes(option.id)}
          onChange={event => setBackbones(current => event.target.checked
            ? [...current, option.id]
            : current.filter(backbone => backbone !== option.id))}
        />
        <span>{option.label}</span>
      </label>)}
    </fieldset>
    <div className="baseline-run-controls">
      <label>Image modality
        <select value={modality} onChange={event => setModality(event.target.value as typeof modality)} disabled={!!jobId || starting}>
          <option value="micro">Micro</option>
          <option value="macro">Macro</option>
          <option value="all">All modalities</option>
        </select>
      </label>
    </div>
    <label className="baseline-review">
      <input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)} disabled={!!jobId || starting} />
      <span>I reviewed <code>data/manifests/nacre_class_manifest_draft.csv</code> and confirm it is suitable for this exploratory model comparison.</span>
    </label>
    {jobId && <div className="task-progress" role="status" aria-live="polite">
      <div className="task-progress-label"><span>Pretrained benchmark</span><span>{jobStatus || 'connecting'} · {jobStage || 'starting'} · {Math.floor(elapsed)} s</span></div>
      <div className="task-progress-track" role="progressbar" aria-label="Pretrained model benchmark" aria-valuetext={`${jobStatus || 'connecting'} · ${jobStage || 'starting'}`}><span className="task-progress-indicator" /></div>
      <small className="muted-copy">Progress is indeterminate; the page reconnects to this job after refresh.</small>
    </div>}
    {error && <div className="inline-alert" role="alert">{error}</div>}
    {notice && <p className="baseline-run-notice" role="status">{notice}</p>}
    <div className="baseline-run-footer">
      <small className="muted-copy">Evaluation is exploratory. The saved inference head is refit on all reviewed training specimens after metrics are computed.</small>
      <button className="button-primary" type="button" onClick={startBenchmark} disabled={!reviewed || backbones.length === 0 || !!jobId || starting}>
        {starting || jobId ? <LoaderCircle className="spin" size={15} /> : <Play size={15} />}
        {starting ? 'Starting…' : jobId ? 'Benchmark running…' : 'Run selected model(s)'}
      </button>
    </div>
    {loading && <div className="loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading saved pretrained benchmarks…</div>}
    {!loading && benchmarks.length === 0 && <p className="muted-copy">No pretrained benchmark is saved yet.</p>}
    {selected && <div className="vision-results">
      <div className="panel-title"><span>SPECIMEN-LEVEL RESULTS · {selected.specimen_count} SPECIMENS</span><span>{selected.modality_filter.toUpperCase()} · {selected.image_count} IMAGES</span></div>
      <div className="table-scroll"><table className="metrics-table"><thead><tr><th>BACKBONE</th><th>HOLDOUT MACRO-F1</th><th>GROUPED CV MACRO-F1</th><th>CV FOLDS</th><th>ELAPSED</th><th></th></tr></thead><tbody>
        {Object.entries(selected.models).map(([backboneId, result]) => {
          const model = models?.items.find(item => item.experiment_id === selected.experiment_id && item.backbone_id === backboneId)
          const isActive = model?.model_id === models?.active_model_id
          return <tr key={backboneId}>
            <td>{result.display_name}</td>
            <td>{result.specimen_level.macro_f1.toFixed(3)}</td>
            <td>{result.cross_validation.specimen_level?.macro_f1.toFixed(3) ?? '—'}</td>
            <td>{result.cross_validation.fold_count ?? '—'}</td>
            <td>{result.elapsed_seconds.toFixed(1)} s</td>
            <td><button className="button-secondary" type="button" disabled={!model || isActive} onClick={() => model && void activate(model.model_id)}>
              {isActive ? <><Check size={13} /> Selected</> : 'Use for identification'}
            </button></td>
          </tr>
        })}
      </tbody></table></div>
      <p className="science-note">{selected.scientific_note}</p>
    </div>}
  </section>
}

export function IdentificationPage() {
  const [models, setModels] = useState<VisionModels | null>(null)
  const [files, setFiles] = useState<File[]>([])
  const [result, setResult] = useState<IdentificationResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    api.visionModels()
      .then(data => { if (active) setModels(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load available models') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  async function identify() {
    setError(null)
    setResult(null)
    setRunning(true)
    try {
      setResult(await api.identify(files))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'AI identification failed')
    } finally {
      setRunning(false)
    }
  }

  const activeModel = models?.items.find(item => item.model_id === models.active_model_id)
  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">LOCAL INFERENCE</div><h1>AI identification</h1><p>Classify one or more uploaded images using a pretrained backbone selected from Model benchmark. Predictions use only the labels in the reviewed local manifest.</p></div>
    <section className="panel vision-panel">
      <div className="panel-title"><span>IMAGE CLASSIFICATION</span><Sparkles size={16} /></div>
      {loading ? <p className="muted-copy">Checking the local model registry…</p> : activeModel ? <p className="muted-copy">Active model: <b>{activeModel.display_name}</b> · classes: {activeModel.class_labels.join(', ')}</p> : <div className="vision-empty"><p>No model is selected yet. Run the pretrained comparison and choose a model first.</p><Link className="button-primary" to="/benchmark">Open Model benchmark</Link></div>}
      <label className="file-picker">Images
        <input type="file" accept="image/*" multiple onChange={event => {
          setFiles(Array.from(event.target.files ?? []).slice(0, 12))
          setResult(null)
          setError(null)
        }} disabled={!activeModel || running} />
      </label>
      <p className="muted-copy">{files.length} selected · maximum 12 images and 100 MiB combined per request (backend configurable). Files are analyzed locally and are not saved.</p>
      {error && <div className="inline-alert" role="alert">{error}</div>}
      <button className="button-primary" type="button" onClick={() => void identify()} disabled={!activeModel || !files.length || running}>
        {running ? <LoaderCircle className="spin" size={15} /> : <Activity size={15} />}
        {running ? 'Analyzing…' : 'Identify images'}
      </button>
    </section>
    {result && <section className="panel vision-panel">
      <div className="panel-title"><span>RESULTS · {result.backbone_name}</span><Link to="/explainability">Open explainability</Link></div>
      <div className="classification-results">{result.items.map(item => <article className="classification-card" key={`${item.sha256}-${item.filename}`}>
        <div className="classification-header"><div><b>{item.filename}</b><small>{item.width} × {item.height} · {item.format}</small></div><div className="prediction-label"><span>{item.predicted_label}</span><small>{(item.confidence * 100).toFixed(1)}% model score</small></div></div>
        <div className="probability-list">{Object.entries(item.class_probabilities).sort((a, b) => b[1] - a[1]).map(([label, probability]) => <div key={label}><span>{label}</span><span>{(probability * 100).toFixed(1)}%</span><div className="probability-track"><i style={{ width: `${Math.min(100, probability * 100)}%` }} /></div></div>)}</div>
        <details><summary>Nearest labeled specimens</summary><ul className="similarity-list">{item.nearest_specimens.map(specimen => <li key={`${specimen.specimen_id}-${specimen.image_path}`}><span><b>{specimen.label}</b> · {specimen.specimen_id}<small>{specimen.image_path}</small></span><span>{specimen.cosine_similarity.toFixed(3)}</span></li>)}</ul></details>
      </article>)}</div>
      <p className="science-note">{result.scientific_note}</p>
    </section>}
  </div>
}

export function ExplainabilityPage() {
  const [result, setResult] = useState<IdentificationResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    api.latestExplainability()
      .then(data => { if (active) setResult(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load similarity explanation') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])
  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">EXAMPLE-BASED EXPLANATION</div><h1>Explainability</h1><p>Inspect which labeled training specimens are nearest to the latest AI identification in the selected model’s feature space.</p></div>
    {loading && <section className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading the latest explanation…</section>}
    {error && <section className="panel empty-route"><h2>No explanation available</h2><p>{error}</p><Link className="button-primary" to="/identification">Run AI identification</Link></section>}
    {result && <section className="panel vision-panel">
      <div className="panel-title"><span>{result.backbone_name} · {new Date(result.generated_at).toLocaleString()}</span><Link to="/identification">New identification</Link></div>
      {result.items.map(item => <article className="explanation-item" key={`${item.sha256}-${item.filename}`}>
        <h2>{item.filename} → {item.predicted_label} ({(item.confidence * 100).toFixed(1)}% model score)</h2>
        <div className="table-scroll"><table className="metrics-table"><thead><tr><th>NEAREST TRAINING SPECIMEN</th><th>ANNOTATED LABEL</th><th>COSINE SIMILARITY</th></tr></thead><tbody>
          {item.nearest_specimens.map(specimen => <tr key={`${specimen.specimen_id}-${specimen.image_path}`}><td>{specimen.specimen_id}<small className="table-subtext">{specimen.image_path}</small></td><td>{specimen.label}</td><td>{specimen.cosine_similarity.toFixed(3)}</td></tr>)}
        </tbody></table></div>
      </article>)}
      <p className="science-note">{result.scientific_note} Similarity is an example-based aid, not a causal explanation.</p>
    </section>}
  </div>
}

function bytesLabel(bytes: number | null): string {
  if (bytes === null) return 'Unavailable'
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 ** 2).toFixed(2)} MB`
}

export function GreenAIPage() {
  const [summary, setSummary] = useState<EnvironmentalSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    api.environmentalSummary()
      .then(data => { if (active) setSummary(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load resource measurements') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])
  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">MEASURED RESOURCES</div><h1>Green AI</h1><p>View runtime, process memory, GPU memory, and GPU energy measured during pretrained-model benchmarking. Unavailable measurements are shown as such; they are not estimated.</p></div>
    {loading && <section className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading resource measurements…</section>}
    {error && <div className="inline-alert" role="alert">{error}</div>}
    {summary && <section className="panel vision-panel">
      <div className="panel-title"><span>RESOURCE MEASUREMENTS · {summary.runs.length} MODEL RUNS</span></div>
      <p className="muted-copy">{summary.message}</p>
      {!summary.measurements_available && <div className="vision-empty"><p>No measurement is available yet. Run a pretrained comparison from Model benchmark.</p><Link className="button-primary" to="/benchmark">Open Model benchmark</Link></div>}
      {!!summary.runs.length && <div className="table-scroll"><table className="metrics-table"><thead><tr><th>MODEL</th><th>TIME</th><th>PEAK PROCESS RAM</th><th>PEAK GPU RAM</th><th>GPU ENERGY</th></tr></thead><tbody>
        {summary.runs.map(run => <tr key={run.model_id}><td>{run.model_name}</td><td>{run.metrics.duration_seconds.toFixed(1)} s</td><td>{bytesLabel(run.metrics.peak_process_memory_bytes)}</td><td>{bytesLabel(run.metrics.peak_gpu_memory_bytes)}</td><td>{run.metrics.gpu_energy_wh === null ? <>Not measured<small className="table-subtext">{run.metrics.gpu_energy_unavailable_reason ?? 'GPU energy unavailable'}</small></> : `${run.metrics.gpu_energy_wh.toFixed(4)} Wh`}</td></tr>)}
      </tbody></table></div>}
      {!!summary.runs.length && <p className="science-note">GPU energy is integrated from NVML power samples when available. It excludes CPU and whole-system energy; compare results only across similar hardware and conditions.</p>}
    </section>}
  </div>
}
