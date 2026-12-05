import { useEffect, useState } from 'react'
import { Activity, Check, Download, LoaderCircle, Play, Printer, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'
import type {
  EnvironmentalSummary,
  IdentificationResult,
  PredictionHistoryEntry,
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
  const [history, setHistory] = useState<PredictionHistoryEntry[]>([])
  const [historyLoading, setHistoryLoading] = useState(true)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    api.visionModels()
      .then(data => { if (active) setModels(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load available models') })
      .finally(() => { if (active) setLoading(false) })
    api.predictionHistory()
      .then(async data => {
        if (!active) return
        setHistory(data.items)
        const latest = data.items[0]
        if (latest) {
          const savedResult = await api.savedPrediction(latest.prediction_id)
          if (active) setResult(savedResult)
        }
      })
      .catch(cause => {
        if (active) setHistoryError(cause instanceof Error ? cause.message : 'Could not load saved identifications')
      })
      .finally(() => { if (active) setHistoryLoading(false) })
    return () => { active = false }
  }, [])

  async function identify() {
    setError(null)
    setRunning(true)
    try {
      const prediction = await api.identify(files)
      setResult(prediction)
      try {
        const savedHistory = await api.predictionHistory()
        setHistory(savedHistory.items)
        setHistoryError(null)
      } catch (cause) {
        setHistoryError(cause instanceof Error ? cause.message : 'Could not refresh saved identifications')
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'AI identification failed')
    } finally {
      setRunning(false)
    }
  }

  async function openSavedPrediction(predictionId: string) {
    setHistoryError(null)
    try {
      setResult(await api.savedPrediction(predictionId))
    } catch (cause) {
      setHistoryError(cause instanceof Error ? cause.message : 'Could not open saved identification')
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
          setError(null)
        }} disabled={!activeModel || running} />
      </label>
      <p className="muted-copy">{files.length} selected · maximum 12 images and 100 MiB combined per request (backend configurable). Results and reduced previews are saved locally; original uploads are never retained.</p>
      {error && <div className="inline-alert" role="alert">{error}</div>}
      <button className="button-primary" type="button" onClick={() => void identify()} disabled={!activeModel || !files.length || running}>
        {running ? <LoaderCircle className="spin" size={15} /> : <Activity size={15} />}
        {running ? 'Analyzing…' : 'Identify images'}
      </button>
    </section>
    <section className="panel vision-panel">
      <div className="panel-title">
        <span>SAVED IDENTIFICATIONS · {history.length}</span>
        {history.length > 0 && <a className="button-secondary" href={api.predictionHistoryCsvUrl()} download>
          <Download size={13} /> Export history CSV
        </a>}
      </div>
      <p className="muted-copy">Your results and reduced image previews stay on this computer under the project artifacts. You can reopen them here; original uploads are not stored.</p>
      {historyError && <div className="inline-alert" role="alert">{historyError}</div>}
      {historyLoading ? <p className="muted-copy">Loading saved identifications…</p> : history.length === 0
        ? <p className="muted-copy">No saved identifications yet. Results will appear here after the first successful run.</p>
        : <div className="prediction-history-list">{history.map(entry => <button
          className={`prediction-history-item${result?.prediction_id === entry.prediction_id ? ' active' : ''}`}
          key={entry.prediction_id}
          type="button"
          onClick={() => void openSavedPrediction(entry.prediction_id)}
        >
          <span><b>{new Date(entry.generated_at).toLocaleString()}</b><small>{entry.backbone_name} · {entry.image_count} image{entry.image_count === 1 ? '' : 's'}</small></span>
          <span className="history-labels">{entry.predicted_labels.join(', ')}</span>
        </button>)}</div>}
    </section>
    {result && <section className="panel vision-panel prediction-report" id="prediction-report">
      <div className="print-report-header">
        <span>NACREAI · IDENTIFICATION REPORT</span>
        <h1>Image analysis</h1>
        <p>{result.backbone_name} · {new Date(result.generated_at).toLocaleString()}</p>
        <small>Report ID: {result.prediction_id}</small>
      </div>
      <div className="panel-title">
        <span>RESULTS · {result.backbone_name}</span>
        <div className="prediction-export-actions">
          <button className="button-secondary print-action" type="button" onClick={() => window.print()}>
            <Printer size={13} /> Export PDF
          </button>
          <Link to="/explainability">Open explainability</Link>
        </div>
      </div>
      <p className="science-note">This saved report includes reduced local previews, model scores, and nearest-specimen comparisons. Original uploads are never stored.</p>
      <div className="classification-results">{result.items.map((item, index) => <article className="classification-card" key={`${item.sha256}-${item.filename}`}>
        <div className="prediction-result-layout">
          <PredictionPreview predictionId={result.prediction_id} imageIndex={index} filename={item.filename} className="prediction-preview" />
          <div className="prediction-result-content">
            <div className="classification-header"><div><b>{item.filename}</b><small>{item.width} × {item.height} · {item.format}</small></div><div className="prediction-label"><span>{item.predicted_label}</span><small>{(item.confidence * 100).toFixed(1)}% uncalibrated score</small></div></div>
            <div className="probability-list">{Object.entries(item.class_probabilities).sort((a, b) => b[1] - a[1]).map(([label, probability]) => <div key={label}><span>{label}</span><span>{(probability * 100).toFixed(1)}%</span><div className="probability-track"><i style={{ width: `${Math.min(100, probability * 100)}%` }} /></div></div>)}</div>
          </div>
        </div>
        <details><summary>Nearest labeled specimens</summary><ul className="similarity-list">{item.nearest_specimens.map(specimen => <li key={`${specimen.specimen_id}-${specimen.image_path}`}><span><b>{specimen.label}</b> · {specimen.specimen_id}<small>{specimen.image_path}</small></span><span>{specimen.cosine_similarity.toFixed(3)}</span></li>)}</ul></details>
      </article>)}</div>
      <p className="science-note print-report-note">{result.scientific_note}</p>
    </section>}
  </div>
}

function PredictionPreview({
  predictionId,
  imageIndex,
  filename,
  className,
}: {
  predictionId: string
  imageIndex: number
  filename: string
  className: string
}) {
  const [unavailable, setUnavailable] = useState(false)
  if (unavailable) {
    return <div className={`${className} prediction-preview-unavailable`} role="img" aria-label={`Preview unavailable for ${filename}`}>
      Preview unavailable
    </div>
  }
  return <img
    className={className}
    src={api.predictionPreviewUrl(predictionId, imageIndex)}
    alt={`Reduced preview of ${filename}`}
    onError={() => setUnavailable(true)}
  />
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
    <div className="page-intro"><div className="eyebrow">EXAMPLE-BASED EXPLANATION</div><h1>Explainability</h1><p>Review the latest model prediction, its class scores, the input preview, and the closest labeled training specimens. These are comparison aids, not causal evidence.</p></div>
    {loading && <section className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading the latest explanation…</section>}
    {error && <section className="panel empty-route"><h2>No explanation available</h2><p>{error}</p><Link className="button-primary" to="/identification">Run AI identification</Link></section>}
    {result && <section className="panel vision-panel">
      <div className="panel-title"><span>{result.backbone_name} · {new Date(result.generated_at).toLocaleString()}</span><Link to="/identification">New identification</Link></div>
      <div className="explanation-flow" aria-label="How the prediction is produced">
        <div><small>01 · INPUT</small><b>Image</b><span>Reduced preview of the analyzed file</span></div>
        <div><small>02 · REPRESENTATION</small><b>Frozen backbone</b><span>Converts pixels into visual features</span></div>
        <div><small>03 · CLASSIFICATION</small><b>Logistic-regression head</b><span>Ranks the reviewed manifest labels</span></div>
        <div><small>04 · COMPARISON</small><b>Nearest specimens</b><span>Cosine similarity in feature space</span></div>
      </div>
      <div className="science-note explanation-boundary">
        This view exposes the model output and example-based evidence. It does not show which pixels caused the prediction: no saliency map or causal explanation is computed.
      </div>
      {result.items.map((item, index) => {
        const scores = Object.entries(item.class_probabilities).sort((a, b) => b[1] - a[1])
        return <article className="explanation-item-card" key={`${item.sha256}-${item.filename}`}>
          <div className="explanation-result-layout">
            <figure className="explanation-preview">
              <PredictionPreview predictionId={result.prediction_id} imageIndex={index} filename={item.filename} className="explanation-preview-image" />
              <figcaption>{item.filename} · {item.width} × {item.height} · {item.format}<br />Reduced preview only; original is not retained. If unavailable, run identification again.</figcaption>
            </figure>
            <div className="explanation-verdict">
              <span className="verdict-kicker">MODEL PREDICTION · REVIEW REQUIRED</span>
              <h2>{item.predicted_label}</h2>
              <div className="verdict-score">{(item.confidence * 100).toFixed(1)}<small>% model score</small></div>
              <p>The highest classifier score selects this label. It is not a calibrated probability that the biological identification is correct.</p>
              <div className="explanation-metadata">
                <span>Model<b>{result.backbone_name}</b></span>
                <span>Analyzed<b>{new Date(result.generated_at).toLocaleString()}</b></span>
              </div>
            </div>
          </div>
          <div className="explanation-evidence-grid">
            <section className="explanation-evidence">
              <div className="evidence-heading"><h3>Scores for each class</h3><span>Higher score → model preference</span></div>
              <div className="explanation-score-list">{scores.map(([label, score]) => (
                <div className="explanation-score-row" key={label}>
                  <div><span>{label}{label === item.predicted_label && <b className="predicted-tag">PREDICTED</b>}</span><strong>{(score * 100).toFixed(1)}%</strong></div>
                  <div className="explanation-score-track" role="meter" aria-label={`${label} classifier score`} aria-valuemin={0} aria-valuemax={1} aria-valuenow={score}>
                    <i style={{ width: `${Math.min(100, Math.max(0, score * 100))}%` }} />
                  </div>
                </div>
              ))}</div>
              <p className="evidence-caption">These logistic-regression scores are uncalibrated. A high score is not a guarantee of correctness.</p>
            </section>
            <section className="explanation-evidence">
              <div className="evidence-heading"><h3>Closest labeled specimens</h3><span>Top {item.nearest_specimens.length} by cosine similarity</span></div>
              <p className="evidence-caption">The label comes from the training manifest. Similarity describes closeness in this backbone’s feature space, not certainty.</p>
              <div className="nearest-specimen-list">{item.nearest_specimens.map((specimen, referenceIndex) => {
                const marker = Math.max(0, Math.min(100, ((specimen.cosine_similarity + 1) / 2) * 100))
                return <article className="nearest-specimen-card" key={`${specimen.specimen_id}-${specimen.image_path}`}>
                  <div className="nearest-specimen-heading">
                    <span className="reference-number">REFERENCE {referenceIndex + 1}</span>
                    <strong>{specimen.cosine_similarity.toFixed(3)}</strong>
                  </div>
                  <b>{specimen.label}{specimen.label === item.predicted_label && <span className="predicted-tag">MATCHES PREDICTION</span>}</b>
                  <span className="specimen-id">{specimen.specimen_id}</span>
                  <div className="cosine-meter" role="meter" aria-label={`Cosine similarity to ${specimen.specimen_id}`} aria-valuemin={-1} aria-valuemax={1} aria-valuenow={specimen.cosine_similarity}>
                    <i style={{ left: `${marker}%` }} />
                  </div>
                  <div className="cosine-scale"><span>−1</span><span>0</span><span>+1</span></div>
                  <small className="table-subtext">{specimen.image_path}</small>
                </article>
              })}</div>
            </section>
          </div>
        </article>
      })}
      <div className="explanation-limits">
        <h3>How to use this result</h3>
        <ul>
          <li>Compare the prediction with the class scores and the labels of its nearest training specimens.</li>
          <li>Review the original image, acquisition conditions, and annotation before drawing a conclusion.</li>
          <li>Disagreement between the predicted class and nearest examples is a reason for extra review, not a model verdict.</li>
        </ul>
      </div>
      <p className="science-note">{result.scientific_note} A reduced preview is retained for the latest prediction when generated; original uploaded files are not retained.</p>
    </section>}
  </div>
}

function formatBytes(bytes: number | null): string {
  if (bytes === null) return 'Not measured'
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GiB`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(0)} KiB`
  return `${(bytes / 1024 ** 2).toFixed(0)} MiB`
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds.toFixed(1)} s`
  const minutes = Math.floor(seconds / 60)
  const remaining = Math.round(seconds % 60)
  return `${minutes} min ${remaining} s`
}

function formatEnergy(energyWh: number | null): string {
  if (energyWh === null) return 'Not measured'
  if (energyWh > 0 && energyWh < 0.0001) return '<0.0001 Wh'
  return `${energyWh.toFixed(4)} Wh`
}

function maximumOf(values: Array<number | null>): number | null {
  const measured = values.filter((value): value is number => value !== null)
  return measured.length ? Math.max(...measured) : null
}

function ResourceStat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <article className="resource-stat">
    <span>{label}</span>
    <strong>{value}</strong>
    <small>{detail}</small>
  </article>
}

function ResourceComparison({
  title,
  description,
  runs,
  activeModelId,
  getValue,
  formatValue,
  unavailableText,
}: {
  title: string
  description: string
  runs: EnvironmentalSummary['runs']
  activeModelId: string | null
  getValue: (metrics: EnvironmentalSummary['runs'][number]['metrics']) => number | null
  formatValue: (value: number | null) => string
  unavailableText: string
}) {
  const values = runs.map(run => getValue(run.metrics))
  const maximum = maximumOf(values)
  return <section className="resource-chart">
    <div className="resource-chart-heading"><h3>{title}</h3><span>{description}</span></div>
    <div className="resource-chart-rows">
      {runs.map(run => {
        const value = getValue(run.metrics)
        const width = value === null || !maximum ? 0 : (value / maximum) * 100
        const reason = run.metrics.gpu_energy_unavailable_reason
        return <div className={`resource-chart-row${run.model_id === activeModelId ? ' active' : ''}`} key={run.model_id}>
          <div className="resource-chart-label">
            <span>{run.model_name}{run.model_id === activeModelId && <b className="active-model-tag">ACTIVE</b>}</span>
            <strong title={value === null ? reason ?? unavailableText : undefined}>{formatValue(value)}</strong>
          </div>
          {value === null
            ? <small className="resource-unavailable">{title === 'GPU energy' && reason ? reason : unavailableText}</small>
            : <div className="resource-track" role="meter" aria-label={`${run.model_name} ${title}`} aria-valuemin={0} aria-valuemax={maximum || 1} aria-valuenow={value}>
              <i style={{ width: `${width}%` }} />
            </div>}
        </div>
      })}
    </div>
  </section>
}

function formatEnergyPerImage(value: number | null): string {
  if (value === null) return 'Not measured'
  return value < 0.0001
    ? `${value.toExponential(2)} Wh/image`
    : `${value.toFixed(5)} Wh/image`
}

function InferenceValueBar({
  modelName,
  label,
  value,
  maximum,
  display,
}: {
  modelName: string
  label: string
  value: number | null
  maximum: number
  display: string
}) {
  const width = value === null || maximum <= 0 ? 0 : Math.min(100, (value / maximum) * 100)
  return <div className="resource-chart-row">
    <div className="resource-chart-label"><span>{label}</span><strong>{display}</strong></div>
    {value === null
      ? <small className="resource-unavailable">Not measured</small>
      : <div className="resource-track" role="meter" aria-label={`${modelName} ${label}`} aria-valuemin={0} aria-valuemax={maximum} aria-valuenow={value}>
        <i style={{ width: `${width}%` }} />
      </div>}
  </div>
}

export function GreenAIPage() {
  const [summary, setSummary] = useState<EnvironmentalSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [inferenceJobId, setInferenceJobId] = useState('')
  const [inferenceStatus, setInferenceStatus] = useState('')
  const [startingInference, setStartingInference] = useState(false)

  useEffect(() => {
    let active = true
    api.environmentalSummary()
      .then(data => { if (active) setSummary(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load resource measurements') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!inferenceJobId) return
    let active = true
    const poll = async () => {
      try {
        const job = await api.inferenceResourceBenchmarkJob(inferenceJobId)
        if (!active) return
        setInferenceStatus(job.status)
        if (job.status === 'completed') {
          setInferenceJobId('')
          const result = job.result
          if (result) {
            setSummary(current => current ? { ...current, latest_inference_benchmark: result } : current)
          }
        } else if (job.status === 'failed') {
          setInferenceJobId('')
          setError(job.error ?? 'Inference resource comparison failed')
        }
      } catch (cause) {
        if (!active) return
        setInferenceJobId('')
        setError(cause instanceof Error ? cause.message : 'Could not read inference resource comparison status')
      }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 1500)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [inferenceJobId])

  async function startInferenceComparison() {
    setError(null)
    setStartingInference(true)
    try {
      const job = await api.startInferenceResourceBenchmark()
      setInferenceStatus(job.status)
      setInferenceJobId(job.job_id)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start inference resource comparison')
    } finally {
      setStartingInference(false)
    }
  }

  const runs = summary?.runs ?? []
  const inference = summary?.latest_inference_benchmark ?? null
  const inferenceModels = inference?.models ?? []
  const maxInferenceLatency = maximumOf(inferenceModels.map(model => model.median_ms_per_image)) ?? 0
  const maxInferenceEnergy = maximumOf(inferenceModels.map(model => model.median_gpu_energy_wh_per_image)) ?? 0
  const totalDuration = runs.reduce((total, run) => total + run.metrics.duration_seconds, 0)
  const measuredEnergy = runs
    .map(run => run.metrics.gpu_energy_wh)
    .filter((value): value is number => value !== null)
  const totalEnergy = measuredEnergy.length
    ? measuredEnergy.reduce((total, value) => total + value, 0)
    : null
  const peakProcessMemory = maximumOf(runs.map(run => run.metrics.peak_process_memory_bytes))
  const peakGpuMemory = maximumOf(runs.map(run => run.metrics.peak_gpu_memory_bytes))
  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">MEASURED RESOURCES</div><h1>Green AI</h1><p>Compare one-time benchmark resources separately from repeated inference cost per image. GPU energy is shown only when sampled successfully; missing environmental data is never estimated.</p></div>
    {loading && <section className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading resource measurements…</section>}
    {error && <div className="inline-alert" role="alert">{error}</div>}
    {summary && <section className="panel vision-panel">
      <div className="panel-title"><span>RESOURCE PROFILE · {runs.length} MODEL RUNS</span><span>{summary.measurements_available ? 'RECORDED' : 'NO RUNS'}</span></div>
      <p className="muted-copy">{summary.message}</p>
      {!summary.measurements_available && <div className="vision-empty"><p>No benchmark resource record is available yet. Run a pretrained comparison from Model benchmark.</p><Link className="button-primary" to="/benchmark">Open Model benchmark</Link></div>}
      {!!runs.length && <>
        <div className="resource-stat-grid">
          <ResourceStat label="RECORDED RUNS" value={String(runs.length)} detail="One entry per saved backbone result" />
          <ResourceStat label="CUMULATIVE BENCHMARK TIME" value={formatDuration(totalDuration)} detail="Sum of the listed model runtimes" />
          <ResourceStat label="HIGHEST PROCESS RAM" value={formatBytes(peakProcessMemory)} detail="Peak resident memory across listed runs" />
          <ResourceStat label="HIGHEST GPU MEMORY" value={formatBytes(peakGpuMemory)} detail="Peak PyTorch allocation; unavailable for CPU runs" />
          <ResourceStat label="MEASURED GPU ENERGY" value={formatEnergy(totalEnergy)} detail={`${measuredEnergy.length} of ${runs.length} runs have energy readings`} />
        </div>
        <div className="resource-chart-grid">
          <ResourceComparison
            title="Runtime"
            description="Wall-clock seconds; shorter bars mean less time."
            runs={runs}
            activeModelId={summary.active_model_id}
            getValue={metrics => metrics.duration_seconds}
            formatValue={value => value === null ? 'Not measured' : formatDuration(value)}
            unavailableText="Runtime was not recorded"
          />
          <ResourceComparison
            title="Process RAM peak"
            description="Peak resident memory of the NacreAI backend process."
            runs={runs}
            activeModelId={summary.active_model_id}
            getValue={metrics => metrics.peak_process_memory_bytes}
            formatValue={formatBytes}
            unavailableText="Process memory was not recorded"
          />
          <ResourceComparison
            title="GPU memory peak"
            description="Peak memory allocated by PyTorch on the GPU."
            runs={runs}
            activeModelId={summary.active_model_id}
            getValue={metrics => metrics.peak_gpu_memory_bytes}
            formatValue={formatBytes}
            unavailableText="No CUDA allocation was recorded"
          />
          <ResourceComparison
            title="GPU energy"
            description="NVML power samples integrated over the benchmark."
            runs={runs}
            activeModelId={summary.active_model_id}
            getValue={metrics => metrics.gpu_energy_wh}
            formatValue={formatEnergy}
            unavailableText="GPU energy was unavailable"
          />
        </div>
        <div className="resource-method-grid">
          <article><b>Benchmark measurement</b><p>Elapsed time and process RAM are sampled during model comparison. GPU memory is the peak PyTorch allocation. GPU energy integrates NVML device-power samples when available.</p></article>
          <article><b>What is not measured</b><p>CPU energy, whole-system electricity, carbon emissions, water use, and hardware manufacturing impact are not measured or estimated here.</p></article>
          <article><b>How to compare</b><p>Benchmark totals and inference-per-image values have different workloads and are not directly interchangeable. Compare like-for-like runs on the same hardware and software.</p></article>
        </div>
      </>}
      <section className="inference-resource-section">
        <div className="inference-section-heading">
          <div><h2>Inference cost per image</h2><p>Repeated pass over the same reviewed images for every backbone in the active benchmark.</p></div>
          <button
            type="button"
            className="button-primary"
            onClick={() => void startInferenceComparison()}
            disabled={!summary.active_model_id || startingInference || Boolean(inferenceJobId)}
          >
            {startingInference || inferenceJobId ? <LoaderCircle className="spin" size={14} /> : <Play size={14} />}
            {startingInference || inferenceJobId ? `Measuring${inferenceStatus ? ` · ${inferenceStatus}` : '…'}` : 'Measure inference cost'}
          </button>
        </div>
        {!summary.active_model_id && <div className="vision-empty">
          <p>Select a model from a completed benchmark to enable a fair, same-experiment comparison.</p>
          <Link className="button-primary" to="/benchmark">Open Model benchmark</Link>
        </div>}
        {inference && <>
          <div className="inference-run-meta">
            <span>{inference.sample_count} images · {inference.specimen_count} specimens · {inference.repetitions} measured passes · {inference.device} · experiment {inference.experiment_id.slice(0, 8)} · sample {inference.sample_sha256.slice(0, 12)}</span>
            <span>{new Date(inference.generated_at).toLocaleString()}</span>
          </div>
          <p className="muted-copy">{inference.sample_policy} One warm-up batch per model; values below use the median of measured passes.</p>
          <small className="resource-unavailable">Resource bars are scaled to the highest model value in this run (shorter means lower resource use); macro-F1 is scaled to 1 (higher is better).</small>
          <div className="inference-model-grid">
            {inferenceModels.map(model => {
              const energyRange = model.gpu_energy_wh_per_image_range
              return <article className="inference-model-card" key={model.model_id}>
                <div className="inference-model-title">
                  <h3>{model.model_name}</h3>
                  {model.model_id === summary.active_model_id && <b className="active-model-tag">ACTIVE</b>}
                </div>
                <InferenceValueBar
                  modelName={model.model_name}
                  label="Specimen macro-F1 · benchmark quality"
                  value={model.specimen_macro_f1}
                  maximum={1}
                  display={model.specimen_macro_f1.toFixed(3)}
                />
                <InferenceValueBar
                  modelName={model.model_name}
                  label="Median latency per image"
                  value={model.median_ms_per_image}
                  maximum={maxInferenceLatency}
                  display={`${model.median_ms_per_image.toFixed(1)} ms/image · ${model.ms_per_image_range[0].toFixed(1)}–${model.ms_per_image_range[1].toFixed(1)} range`}
                />
                <InferenceValueBar
                  modelName={model.model_name}
                  label="Median GPU energy per image"
                  value={model.median_gpu_energy_wh_per_image}
                  maximum={maxInferenceEnergy}
                  display={formatEnergyPerImage(model.median_gpu_energy_wh_per_image)}
                />
                <div className="inference-memory-stats">
                  <span>Peak process RAM <b>{formatBytes(model.peak_process_memory_bytes)}</b></span>
                  <span>Peak PyTorch GPU memory <b>{formatBytes(model.peak_gpu_memory_bytes)}</b></span>
                </div>
                {energyRange && <small className="resource-unavailable">
                  GPU energy range across {model.energy_measured_repeats} passes: {formatEnergyPerImage(energyRange[0])} – {formatEnergyPerImage(energyRange[1])}
                </small>}
                {!energyRange && <small className="resource-unavailable">{model.gpu_energy_unavailable_reason ?? model.gpu_energy_measurement}</small>}
              </article>
            })}
          </div>
          <div className="resource-method-grid">
            <article><b>Consistent workload</b><p>{inference.sample_policy} Preprocessing, feature extraction, and classifier scoring are included. One warm-up batch is excluded from reported timings.</p></article>
            <article><b>Energy reading limits</b><p>Wh/image is derived from NVML GPU-board power across each measured pass. It is not isolated to this process and can include other GPU activity; CPU and whole-system energy are excluded.</p></article>
            <article><b>Quality is separate</b><p>Macro-F1 is the specimen-level holdout score from the model benchmark. It is shown for context, not combined with time or energy into a “best” score.</p></article>
          </div>
        </>}
      </section>
    </section>}
  </div>
}
