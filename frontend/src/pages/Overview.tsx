import { useRef, type PointerEvent } from 'react'
import { motion } from 'motion/react'
import { ArrowUpRight, Database, FlaskConical, Image, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { BrandMark } from '../components/BrandMark'
import type { DatasetSummary } from '../types'

const kpis = [
  { title: 'IMAGES AUDITED', key: 'image_count' as const, icon: Image },
  { title: 'SPECIMENS', key: 'specimen_count' as const, icon: Database },
  { title: 'TAXONOMIC CLASSES', key: 'class_count' as const, icon: FlaskConical },
]

export function Overview({ summary, error }: { summary: DatasetSummary | null; error: string | null }) {
  const heroPanel = useRef<HTMLElement>(null)

  function tiltHero(event: PointerEvent<HTMLElement>) {
    if (event.pointerType === 'touch' || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const bounds = event.currentTarget.getBoundingClientRect()
    if (!bounds.width || !bounds.height) return
    const x = (event.clientX - bounds.left) / bounds.width - 0.5
    const y = (event.clientY - bounds.top) / bounds.height - 0.5
    event.currentTarget.style.setProperty('--hero-tilt-x', `${x * 8}deg`)
    event.currentTarget.style.setProperty('--hero-tilt-y', `${-y * 8}deg`)
  }

  function resetHeroTilt() {
    heroPanel.current?.style.setProperty('--hero-tilt-x', '0deg')
    heroPanel.current?.style.setProperty('--hero-tilt-y', '0deg')
  }

  return (
    <motion.div className="page-stack" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <section className="hero-panel" ref={heroPanel} onPointerMove={tiltHero} onPointerLeave={resetHeroTilt}>
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> HERITAGE MATERIALS · COMPUTER VISION</div>
          <h1>Read the <em>structure</em><br />behind the shimmer.</h1>
          <p>A local-first scientific workspace for exploring visual signatures in nacre. Every result is traceable; every limitation is explicit.</p>
          <div className="hero-actions"><Link className="button-primary" to="/laboratory">Open image laboratory <ArrowUpRight size={16} /></Link><Link className="button-quiet" to="/dataset">Explore dataset</Link></div>
        </div>
        <div className="hero-art" aria-hidden="true"><div className="orbital orbital-one" /><div className="orbital orbital-two" /><div className="hero-core"><BrandMark className="hero-mark" /></div><div className="art-label art-top">VISUAL SIGNATURES</div><div className="art-label art-bottom">OBSERVE · MEASURE · QUESTION</div></div>
      </section>

      <div className="section-heading"><div><div className="eyebrow">LIVE WORKSPACE</div><h2>Research overview</h2></div><span className="as-of">Values loaded from the local API</span></div>
      {error && <div className="inline-alert" role="status">Backend unavailable: {error}. Start the API to load workspace data.</div>}
      <section className="kpi-grid" aria-label="Dataset summary">
        {kpis.map(({ title, key, icon: Icon }, index) => (
          <motion.article className="panel kpi-card" key={key} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.06 }}>
            <div className="kpi-head"><span>{title}</span><Icon size={17} /></div>
            <strong>{summary?.[key] ?? '—'}</strong>
            <small>{summary && summary[key] === 0 ? 'No audited data yet' : 'From the current audit'}</small>
          </motion.article>
        ))}
      </section>
      <section className="lower-grid">
        <article className="panel empty-panel">
          <div className="panel-title"><span>DATASET STATUS</span><span className="pill muted">NOT CONFIGURED</span></div>
          <div className="empty-content"><div className="empty-icon"><Database size={20} /></div><h3>{summary?.image_count ? 'Audit summary available' : 'Your dataset starts here'}</h3><p>{summary?.message ?? 'Add authorized challenge images locally, then run an audit. No example specimens or labels are included.'}</p><Link to="/dataset" className="text-link">Open dataset explorer <ArrowUpRight size={14} /></Link></div>
        </article>
        <article className="panel integrity-panel">
          <div className="panel-title"><span>SCIENTIFIC INTEGRITY</span><ShieldCheck size={17} /></div>
          <ul className="integrity-list">
            <li><span className="check-mark">✓</span><div><b>No invented results</b><small>Empty states stay empty until measured.</small></div></li>
            <li><span className="check-mark">✓</span><div><b>Local image handling</b><small>Uploads remain on this machine.</small></div></li>
            <li><span className="check-mark">✓</span><div><b>Specimen-level validation</b><small>Required before any model claims.</small></div></li>
          </ul>
        </article>
      </section>
    </motion.div>
  )
}

