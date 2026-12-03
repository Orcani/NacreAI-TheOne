import { BarChart3, BookOpenCheck, Gauge, Settings2, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'

const definitions: Record<string, { icon: ReactNode; title: string; description: string }> = {
  identification: { icon: <Sparkles />, title: 'AI identification', description: 'No trained model or authorized label table is available. The workspace will not display a biological prediction until a valid specimen-level experiment exists.' },
  benchmark: { icon: <BarChart3 />, title: 'Model benchmark', description: 'Model comparisons will appear here only after reproducible, specimen-grouped validation has been run.' },
  explainability: { icon: <BookOpenCheck />, title: 'Explainability', description: 'Feature explanations require a fitted model and evaluated data. No explanation is fabricated in this empty state.' },
  'green-ai': { icon: <Gauge />, title: 'Green AI', description: 'Energy and resource results are unavailable until measurements have been collected. No estimates are presented as measurements.' },
  settings: { icon: <Settings2 />, title: 'Settings', description: 'Backend connection and local workspace configuration.' },
}

export function EmptyPage({ page }: { page: string }) {
  const content = definitions[page]
  return <div className="page-stack"><div className="page-intro"><div className="eyebrow">NACREAI WORKSPACE</div><h1>{content.title}</h1><p>{content.description}</p></div><section className="panel empty-route"><div className="empty-icon">{content.icon}</div><h2>No results available</h2><p>{content.description}</p></section></div>
}

