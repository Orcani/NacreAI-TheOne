import { useEffect, useState } from 'react'
import { Database, FileSpreadsheet, LoaderCircle, Play, Search } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'
import type { ChallengeImportStatus, DatasetImage, DatasetSummary } from '../types'

function TaskProgress({ label, status }: { label: string; status: string }) {
  const detail = status || 'Starting…'
  return <div className="task-progress" role="status" aria-live="polite">
    <div className="task-progress-label"><span>{label}</span><span>{detail}</span></div>
    <div className="task-progress-track" role="progressbar" aria-label={label} aria-valuetext={detail}>
      <span className="task-progress-indicator" />
    </div>
  </div>
}

export function Dataset({ summary, onSummary }: { summary: DatasetSummary | null; onSummary: (data: DatasetSummary) => void }) {
  const [jobId, setJobId] = useState<string | null>(null)
  const [status, setStatus] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [images, setImages] = useState<DatasetImage[]>([])
  const [imageTotal, setImageTotal] = useState(0)
  const [imagesLoading, setImagesLoading] = useState(false)
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [duplicatesOnly, setDuplicatesOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const [refreshKey, setRefreshKey] = useState(0)
  const [challengeStatus, setChallengeStatus] = useState<ChallengeImportStatus | null>(null)
  const [challengeJobId, setChallengeJobId] = useState<string | null>(null)
  const [challengeJobStatus, setChallengeJobStatus] = useState('')
  const [challengeError, setChallengeError] = useState<string | null>(null)
  const pageSize = 24

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query.trim())
      setOffset(0)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [query])

  useEffect(() => {
    let active = true
    setImagesLoading(true)
    api.datasetImages({ q: debouncedQuery, duplicatesOnly, offset, limit: pageSize })
      .then(result => {
        if (active) {
          setImages(result.items)
          setImageTotal(result.total)
        }
      })
      .catch(cause => {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load dataset images')
      })
      .finally(() => { if (active) setImagesLoading(false) })
    return () => { active = false }
  }, [debouncedQuery, duplicatesOnly, offset, refreshKey])

  useEffect(() => {
    let active = true
    api.challengeImportStatus()
      .then(result => { if (active) setChallengeStatus(result) })
      .catch(cause => {
        if (active) setChallengeError(cause instanceof Error ? cause.message : 'Could not load challenge import status')
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!jobId) return
    const timer = window.setInterval(async () => {
      try {
        const job = await api.auditStatus(jobId)
        setStatus(`${job.status}${job.stage ? ` · ${job.stage}` : ''}`)
        if (job.status === 'completed') {
          if (job.result) onSummary(job.result)
          setRefreshKey(key => key + 1)
          setJobId(null)
        } else if (job.status === 'failed') {
          setError(job.error ?? 'Audit failed')
          setJobId(null)
        }
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : 'Could not read audit status')
        setJobId(null)
      }
    }, 800)
    return () => window.clearInterval(timer)
  }, [jobId, onSummary])

  useEffect(() => {
    if (!challengeJobId) return
    const timer = window.setInterval(async () => {
      try {
        const job = await api.challengeImportJob(challengeJobId)
        setChallengeJobStatus(`${job.status}${job.stage ? ` · ${job.stage}` : ''}`)
        if (job.status === 'completed') {
          setChallengeStatus(await api.challengeImportStatus())
          setChallengeJobId(null)
        } else if (job.status === 'failed') {
          setChallengeError(job.error ?? 'Challenge import failed')
          setChallengeJobId(null)
        }
      } catch (cause) {
        setChallengeError(cause instanceof Error ? cause.message : 'Could not read challenge import status')
        setChallengeJobId(null)
      }
    }, 800)
    return () => window.clearInterval(timer)
  }, [challengeJobId])

  async function runAudit() {
    setError(null)
    try {
      const job = await api.startAudit()
      setJobId(job.job_id)
      setStatus(job.status)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not start audit') }
  }

  async function importChallenge() {
    setChallengeError(null)
    try {
      const job = await api.startChallengeImport()
      setChallengeJobId(job.job_id)
      setChallengeJobStatus(job.status)
    } catch (cause) {
      setChallengeError(cause instanceof Error ? cause.message : 'Could not start challenge import')
    }
  }

  return <div className="page-stack">
    <div className="page-intro"><div className="eyebrow">DATA GOVERNANCE</div><h1>Dataset explorer</h1><p>Audit authorized local image files before interpreting annotations or training any model.</p></div>
    <section className="panel dataset-intro">
      <div className="empty-icon"><Database size={20} /></div>
      <div>
        <h2>{summary?.image_count ? 'Latest audit' : 'No audited dataset'}</h2>
        <p>{summary?.message ?? 'By default, the audit scans data/raw/DataChallenge_Nacre/dataset_etudiants, not the jury split. It does not modify source images; reports are saved under data/reports.'}</p>
        {jobId && <TaskProgress label="Dataset audit" status={status} />}
      </div>
      <button className="button-primary" onClick={runAudit} disabled={!!jobId}>{jobId ? <LoaderCircle className="spin" size={16} /> : <Play size={15} />}{jobId ? status || 'Starting…' : 'Run local audit'}</button>
    </section>
    {error && <div className="inline-alert" role="alert">{error}</div>}
    <section className="panel dataset-intro">
      <div className="empty-icon"><FileSpreadsheet size={20} /></div>
      <div>
        <h2>{challengeStatus?.status === 'completed' ? 'Challenge annotations imported' : 'Import challenge annotations'}</h2>
        <p>{challengeStatus?.status === 'completed'
          ? `${challengeStatus.matched_row_count ?? 0} of ${challengeStatus.annotation_row_count ?? 0} annotation rows matched; ${challengeStatus.ambiguous_row_count ?? 0} ambiguous, ${challengeStatus.image_read_error_count ?? 0} unreadable.`
          : challengeStatus?.message ?? 'The importer reads the organizer CSV and its local micro/macro image folders; uncertain matches remain unresolved for review.'}</p>
        {challengeStatus?.status !== 'completed' && <small className="muted-copy">Default: data/raw/DataChallenge_Nacre/dataset_etudiants/dataset_nacre_train.csv</small>}
        {challengeJobId && <TaskProgress label="Annotation import" status={challengeJobStatus} />}
      </div>
      <button
        className="button-primary"
        onClick={importChallenge}
        disabled={!!challengeJobId || !challengeStatus?.annotations_available || !challengeStatus.image_root_available}
      >
        {challengeJobId ? <LoaderCircle className="spin" size={16} /> : <FileSpreadsheet size={15} />}
        {challengeJobId ? challengeJobStatus || 'Importing…' : 'Import annotations'}
      </button>
    </section>
    {challengeError && <div className="inline-alert" role="alert">{challengeError}</div>}
    <section className="kpi-grid">
      {[
        ['Image files', summary?.image_count ?? 0],
        ['Specimens', summary?.specimen_count ?? 0],
        ['Taxonomic classes', summary?.class_count ?? 0],
        ['Unreadable files', summary?.corrupt_count ?? 0],
        ['Exact duplicates', summary?.exact_duplicate_count ?? 0],
        ['Near-duplicate candidates', summary?.near_duplicate_count ?? 0],
      ].map(([label, count]) => <article className="panel kpi-card" key={label as string}><div className="kpi-head">{label}</div><strong>{count}</strong><small>{count === 0 ? 'Not available' : 'Reported by audit'}</small></article>)}
    </section>
    <section className="panel gallery-panel">
      <div className="gallery-toolbar">
        <div><div className="panel-title">IMAGE CATALOG</div><small>{imageTotal} audited image{imageTotal === 1 ? '' : 's'}</small></div>
        <label className="catalog-search"><Search size={15} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search filename or image ID" aria-label="Search images" /><kbd>FILTER</kbd></label>
        <label className="duplicate-filter"><input type="checkbox" checked={duplicatesOnly} onChange={event => { setDuplicatesOnly(event.target.checked); setOffset(0) }} /><span>Show duplicate candidates</span></label>
      </div>
      {imagesLoading ? <div className="catalog-state" role="status"><LoaderCircle className="spin" size={16} /> Loading image catalog…</div>
        : images.length ? <>
          <div className="image-grid">
            {images.map(image => <article className="image-card" key={image.relative_path}>
              <Link className="image-thumb" to={`/laboratory?image=${encodeURIComponent(image.image_id)}`} aria-label={`Open ${image.relative_path} in image laboratory`} title={`Inspect ${image.relative_path}`}>
                <img src={api.datasetImageThumbnailUrl(image.image_id)} loading="lazy" alt="" />
                <span className="inspect-overlay">Open in laboratory ↗</span>
              </Link>
              <div className="image-card-info"><b title={image.relative_path}>{image.relative_path}</b><small>{image.width} × {image.height} · {(image.size_bytes / 1024 / 1024).toFixed(2)} MB</small></div>
              {image.duplicate_of
                ? <span className="duplicate-badge" title={`Exact duplicate of ${image.duplicate_of}`}>EXACT DUPLICATE</span>
                : image.near_duplicate_of && <span className="duplicate-badge near" title={`Screening candidate of ${image.near_duplicate_of}; Hamming distance ${image.near_duplicate_hamming_distance}`}>SIMILARITY CANDIDATE · d={image.near_duplicate_hamming_distance}</span>}
            </article>)}
          </div>
          <div className="gallery-pagination">
            <span>Showing {offset + 1}–{Math.min(offset + images.length, imageTotal)} of {imageTotal}</span>
            <div><button className="button-secondary" disabled={offset === 0 || imagesLoading} onClick={() => setOffset(value => Math.max(0, value - pageSize))}>Previous</button><button className="button-secondary" disabled={offset + pageSize >= imageTotal || imagesLoading} onClick={() => setOffset(value => value + pageSize)}>Next</button></div>
          </div>
        </> : <div className="catalog-state"><div className="empty-icon"><Database size={18} /></div><b>{imageTotal ? 'No matching images' : 'No images in the catalog yet'}</b><span>{imageTotal ? 'Try another filename or clear the duplicate filter.' : 'Add authorized image files under data/raw, then run the local audit.'}</span></div>}
    </section>
    <section className="panel integrity-panel"><div className="panel-title"><span>ANNOTATION STATUS</span></div><p className="annotation-state">{summary?.annotations_status ?? 'not_available'}</p><p className="muted-copy">Taxonomic fields are intentionally not inferred. Add an organizer-provided annotation mapping before any supervised analysis.</p></section>
  </div>
}

