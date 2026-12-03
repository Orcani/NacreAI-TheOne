import { useEffect, useState } from 'react'
import { FlaskConical, LoaderCircle } from 'lucide-react'
import { api } from '../services/api'
import type { ExperimentResult, ExperimentSummary } from '../types'

export function Experiments({ benchmark = false }: { benchmark?: boolean }) {
  const [items, setItems] = useState<ExperimentSummary[]>([])
  const [selected, setSelected] = useState<ExperimentResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    api.experiments()
      .then(async ({ items: records }) => {
        if (!active) return
        setItems(records)
        if (records[0]) {
          const result = await api.experiment(records[0].experiment_id)
          if (active) setSelected(result)
        }
      })
      .catch(cause => {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load experiment results')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  async function selectExperiment(item: ExperimentSummary) {
    setError(null)
    setSelected(null)
    setLoading(true)
    try { setSelected(await api.experiment(item.experiment_id)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load experiment details') }
    finally { setLoading(false) }
  }

  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">{benchmark ? 'MODEL EVALUATION' : 'REPRODUCIBILITY'}</div><h1>{benchmark ? 'Model benchmark' : 'Experiments'}</h1><p>{benchmark ? 'Compare measured baseline results from specimen-grouped holdout experiments.' : 'Review saved configurations, validation protocols, and measured model outputs.'}</p></div>
    {error && <div className="inline-alert" role="alert">{error}</div>}
    {loading && <div className="panel loading-state" role="status"><LoaderCircle className="spin" size={15} /> Loading saved experiments…</div>}
    {!loading && !error && items.length === 0 && <section className="panel empty-route"><div className="empty-icon"><FlaskConical size={19} /></div><h2>No experiments recorded</h2><p>Create a reviewed manifest and run <code>experiments/run_baselines.py</code>. This workspace will list only saved, measured experiment outputs.</p></section>}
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

