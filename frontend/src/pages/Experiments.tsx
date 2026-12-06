import { useEffect, useState } from 'react'
import { FlaskConical, LoaderCircle, Play } from 'lucide-react'
import { api } from '../services/api'
import { PretrainedBenchmarkPanel } from './VisionPages'
import type { BaselineFeatureFamily, ExperimentJob, ExperimentModality, ExperimentResult, ExperimentSummary } from '../types'

const RUN_JOB_STORAGE_KEY = 'nacreai:baseline-job'

export function Experiments({ benchmark = false }: { benchmark?: boolean }) {
  const [items, setItems] = useState<ExperimentSummary[]>([])
  const [selected, setSelected] = useState<ExperimentResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [featureFamily, setFeatureFamily] = useState<BaselineFeatureFamily>('fusion')
  const [modality, setModality] = useState<ExperimentModality>('micro')
  const [manifestReviewed, setManifestReviewed] = useState(false)
  const [starting, setStarting] = useState(false)
  const [runJobId, setRunJobId] = useState(() => window.sessionStorage.getItem(RUN_JOB_STORAGE_KEY) ?? '')
  const [runStatus, setRunStatus] = useState('')
  const [runStage, setRunStage] = useState('')
  const [runElapsed, setRunElapsed] = useState(0)
  const [runError, setRunError] = useState<string | null>(null)
  const [runNotice, setRunNotice] = useState<string | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [preferredExperimentId, setPreferredExperimentId] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    api.experiments()
      .then(async ({ items: records }) => {
        if (!active) return
        setItems(records)
        const preferred = records.find(item => item.experiment_id === preferredExperimentId) ?? records[0]
        if (preferred) {
          const result = await api.experiment(preferred.experiment_id)
          if (active) setSelected(result)
        } else if (active) setSelected(null)
      })
      .catch(cause => {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load experiment results')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [preferredExperimentId, refreshKey])

  useEffect(() => {
    if (!runJobId) return
    let active = true
    const poll = async () => {
      try {
        const job: ExperimentJob = await api.experimentJob(runJobId)
        if (!active) return
        setRunStatus(job.status)
        setRunStage(job.stage)
        setRunElapsed(job.elapsed_seconds)
        if (job.status === 'completed') {
          window.sessionStorage.removeItem(RUN_JOB_STORAGE_KEY)
          setRunJobId('')
          setPreferredExperimentId(job.result?.experiment_id ?? null)
          setRefreshKey(key => key + 1)
          setRunNotice('Baseline completed. The saved metrics are shown below.')
        } else if (job.status === 'failed') {
          window.sessionStorage.removeItem(RUN_JOB_STORAGE_KEY)
          setRunError(job.error ?? 'Baseline experiment failed')
          setRunJobId('')
        }
      } catch (cause) {
        if (!active) return
        window.sessionStorage.removeItem(RUN_JOB_STORAGE_KEY)
        setRunError(cause instanceof Error ? cause.message : 'Could not read baseline status')
        setRunJobId('')
      }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 1000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [runJobId])

  async function startBaseline() {
    setRunError(null)
    setRunNotice(null)
    setStarting(true)
    try {
      const job = await api.startBaseline({
        family: featureFamily,
        modality,
        confirm_reviewed_manifest: manifestReviewed,
      })
      window.sessionStorage.setItem(RUN_JOB_STORAGE_KEY, job.job_id)
      setRunStatus(job.status)
      setRunStage(job.stage)
      setRunElapsed(job.elapsed_seconds)
      setRunJobId(job.job_id)
    } catch (cause) {
      setRunError(cause instanceof Error ? cause.message : 'Could not start baseline experiment')
    } finally {
      setStarting(false)
    }
  }

  async function selectExperiment(item: ExperimentSummary) {
    setError(null)
    setSelected(null)
    setLoading(true)
    try { setSelected(await api.experiment(item.experiment_id)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load experiment details') }
    finally { setLoading(false) }
  }

  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">{benchmark ? 'MODEL EVALUATION' : 'REPRODUCIBILITY'}</div><h1>{benchmark ? 'Model benchmark' : 'Experiments'}</h1><p>{benchmark ? 'Compare classic baselines with pretrained image features using specimen-grouped holdout and cross-validation.' : 'Review saved configurations, validation protocols, and measured model outputs.'}</p></div>
    {benchmark && <section className="panel baseline-run-panel">
      <div className="panel-title"><span>RUN A LOCAL BASELINE</span></div>
      <p className="muted-copy">Uses the local class-manifest draft and configured student image directory. The jury split is not used. Results are saved under <code>artifacts/experiments</code>.</p>
      <div className="baseline-run-controls">
        <label>Feature family
          <select value={featureFamily} onChange={event => setFeatureFamily(event.target.value as BaselineFeatureFamily)} disabled={!!runJobId || starting}>
            <option value="fusion">Fusion (color + texture + frequency)</option>
            <option value="color">Color</option>
            <option value="texture">Texture</option>
            <option value="frequency">Frequency</option>
            <option value="micro_patch" disabled={modality !== 'micro'}>Micro patches (micro only)</option>
          </select>
        </label>
        <label>Image modality
          <select value={modality} onChange={event => {
            const nextModality = event.target.value as ExperimentModality
            setModality(nextModality)
            if (nextModality !== 'micro' && featureFamily === 'micro_patch') setFeatureFamily('fusion')
          }} disabled={!!runJobId || starting}>
            <option value="micro">Micro</option>
            <option value="macro">Macro</option>
            <option value="all">All modalities</option>
          </select>
        </label>
      </div>
      <label className="baseline-review">
        <input type="checkbox" checked={manifestReviewed} onChange={event => setManifestReviewed(event.target.checked)} disabled={!!runJobId || starting} />
        <span>I reviewed <code>data/manifests/nacre_class_manifest_draft.csv</code> and confirm it is suitable for this exploratory baseline.</span>
      </label>
      {runJobId && <div className="task-progress" role="status" aria-live="polite">
        <div className="task-progress-label"><span>Baseline experiment</span><span>{runStatus || 'connecting'} · {runStage || 'starting'} · {Math.floor(runElapsed)} s</span></div>
        <div className="task-progress-track" role="progressbar" aria-label="Baseline experiment" aria-valuetext={`${runStatus || 'connecting'} · ${runStage || 'starting'}`}>
          <span className="task-progress-indicator" />
        </div>
        <small className="muted-copy">Image decoding and feature extraction can take several minutes. Progress is indeterminate; no percentage is estimated.</small>
      </div>}
      {runError && <div className="inline-alert" role="alert">{runError}</div>}
      {runNotice && <p className="baseline-run-notice" role="status">{runNotice}</p>}
      <div className="baseline-run-footer">
        <small className="muted-copy">This compares baseline classifiers and saves metrics; it does not save a reusable prediction model.</small>
        <button className="button-primary" type="button" onClick={startBaseline} disabled={!manifestReviewed || !!runJobId || starting}>
          {starting || runJobId ? <LoaderCircle className="spin" size={15} /> : <Play size={15} />}
          {starting ? 'Starting…' : runJobId ? 'Baseline running…' : 'Run baseline'}
        </button>
      </div>
    </section>}
    {benchmark && <PretrainedBenchmarkPanel />}
    {error && <div className="inline-alert" role="alert">{error}</div>}
    {loading && <div className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading saved experiments…</div>}
    {!loading && !error && items.length === 0 && <section className="panel empty-route"><div className="empty-icon"><FlaskConical size={19} /></div><h2>No baseline experiments recorded</h2><p>{benchmark ? 'Run a reviewed baseline or pretrained comparison above. Saved baseline metrics will appear here.' : <>Run <code>experiments/run_baselines.py</code> or use Model benchmark to create a saved result. This page lists recorded experiment outputs only.</>}</p></section>}
    {items.length > 0 && <>
      <section className="panel experiment-list">
        <div className="panel-title"><span>SAVED RUNS · {items.length}</span></div>
        {items.map(item => <button className={`experiment-row${selected?.experiment_id === item.experiment_id ? ' selected' : ''}`} key={item.experiment_id} onClick={() => selectExperiment(item)}>
          <span className="experiment-glyph"><FlaskConical size={16} /></span>
          <span className="experiment-meta"><b>{item.feature_family.toUpperCase()} · {(item.modality_filter ?? 'all').toUpperCase()} · {item.models.length} MODELS</b><small>{new Date(item.created_at).toLocaleString()} · {item.specimen_count} specimens · {item.image_count} images</small></span>
          <span className="experiment-seed">ID {item.experiment_id.slice(0, 8)}</span>
        </button>)}
      </section>
      {selected && <section className="panel result-panel">
        <div className="panel-title"><span>{benchmark ? 'MEASURED HOLDOUT + GROUPED CV' : 'EXPERIMENT DETAILS'}</span><div className="experiment-protocol"><span className="pill success">{selected.split.method}</span><span className={`pill ${selected.cross_validation?.status === 'complete' ? 'success' : 'muted'}`}>{selected.cross_validation?.status === 'complete' ? `${selected.cross_validation.method} · ${selected.cross_validation.fold_count} folds` : selected.cross_validation?.status === 'skipped' ? 'CV skipped' : 'CV not recorded'}</span></div></div>
        <div className="experiment-facts"><span>FEATURES <b>{selected.feature_count}</b></span><span>SEED <b>{selected.seed}</b></span><span>TRAIN SPECIMENS <b>{selected.split.train_specimen_count}</b></span><span>TEST SPECIMENS <b>{selected.split.test_specimen_count}</b></span><span>GROUP OVERLAP <b>{selected.split.specimen_overlap_count}</b></span></div>
        <div className="table-scroll"><table className="metrics-table"><thead><tr><th>MODEL</th><th>HOLDOUT SPECIMEN F1</th><th>CV SPECIMEN F1</th><th>HOLDOUT SPECIMEN ACC.</th><th>TIME (S)</th></tr></thead><tbody>
          {Object.entries(selected.models).map(([name, model]) => <tr key={name}><td>{name.replaceAll('_', ' ')}</td><td>{model.specimen_level.macro_f1.toFixed(3)}</td><td>{model.cross_validation?.specimen_level?.macro_f1.toFixed(3) ?? '—'}</td><td>{model.specimen_level.accuracy.toFixed(3)}</td><td>{model.elapsed_seconds.toFixed(3)}</td></tr>)}
        </tbody></table></div>
        {selected.cross_validation?.status === 'skipped' && selected.cross_validation.reason && <p className="muted-copy cv-reason">Cross-validation not run: {selected.cross_validation.reason}</p>}
        <p className="science-note">{selected.scientific_note}</p>
        {!benchmark && <p className="muted-copy experiment-hash">Manifest SHA-256: {selected.manifest_sha256}</p>}
      </section>}
    </>}
  </div>
}

