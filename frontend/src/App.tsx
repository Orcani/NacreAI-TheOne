import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { MotionConfig } from 'motion/react'
import { Shell } from './components/Shell'
import { api } from './services/api'
import type { DatasetSummary } from './types'

const Dataset = lazy(() => import('./pages/Dataset').then(module => ({ default: module.Dataset })))
const EmptyPage = lazy(() => import('./pages/EmptyPages').then(module => ({ default: module.EmptyPage })))
const Experiments = lazy(() => import('./pages/Experiments').then(module => ({ default: module.Experiments })))
const Laboratory = lazy(() => import('./pages/Laboratory').then(module => ({ default: module.Laboratory })))
const Overview = lazy(() => import('./pages/Overview').then(module => ({ default: module.Overview })))
const IdentificationPage = lazy(() => import('./pages/VisionPages').then(module => ({ default: module.IdentificationPage })))
const ExplainabilityPage = lazy(() => import('./pages/VisionPages').then(module => ({ default: module.ExplainabilityPage })))
const GreenAIPage = lazy(() => import('./pages/VisionPages').then(module => ({ default: module.GreenAIPage })))

export default function App() {
  const [backend, setBackend] = useState<'online' | 'offline' | 'checking'>('checking')
  const [summary, setSummary] = useState<DatasetSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const updateSummary = useCallback((data: DatasetSummary) => setSummary(data), [])

  useEffect(() => {
    let active = true
    Promise.all([api.health(), api.summary()])
      .then(([, data]) => { if (active) { setBackend('online'); setSummary(data); setError(null) } })
      .catch(cause => { if (active) { setBackend('offline'); setError(cause instanceof Error ? cause.message : 'Connection failed') } })
    return () => { active = false }
  }, [])

  return <MotionConfig reducedMotion="user"><Shell backend={backend}><Suspense fallback={<div className="panel loading-state" role="status">Loading workspace…</div>}>
    <Routes>
      <Route path="/" element={<Overview summary={summary} error={backend === 'offline' ? error : null} />} />
      <Route path="/dataset" element={<Dataset summary={summary} onSummary={updateSummary} />} />
      <Route path="/laboratory" element={<Laboratory />} />
      <Route path="/identification" element={<IdentificationPage />} />
      <Route path="/benchmark" element={<Experiments benchmark />} />
      <Route path="/explainability" element={<ExplainabilityPage />} />
      <Route path="/green-ai" element={<GreenAIPage />} />
      <Route path="/experiments" element={<Experiments />} />
      <Route path="/settings" element={<EmptyPage page="settings" />} />
    </Routes>
  </Suspense></Shell></MotionConfig>
}

