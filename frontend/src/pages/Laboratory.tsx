import { useEffect, useRef, useState } from 'react'
import type { DragEvent, PointerEvent, WheelEvent } from 'react'
import { FileImage, Fullscreen, LoaderCircle, Minus, Plus, ScanSearch, Upload, X } from 'lucide-react'
import ReactEChartsCore from 'echarts-for-react/lib/core'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { useSearchParams } from 'react-router-dom'
import { api } from '../services/api'
import type { AnalysisResult } from '../types'

echarts.use([LineChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

type FeatureTab = 'color' | 'texture' | 'frequency'
type DisplayMode = 'original' | 'grayscale' | 'contrast' | 'saturation'
const MAX_UPLOAD_BYTES = 20 * 1024 * 1024
const ACCEPTED_TYPES = new Set(['image/jpeg', 'image/png', 'image/tiff', 'image/webp', 'image/bmp'])
const ACCEPTED_EXTENSIONS = new Set(['jpg', 'jpeg', 'png', 'tif', 'tiff', 'webp', 'bmp'])
const DISPLAY_FILTERS: Record<DisplayMode, string> = {
  original: 'none',
  grayscale: 'grayscale(1)',
  contrast: 'contrast(1.35)',
  saturation: 'saturate(1.5)',
}

function histogramSeries(result: AnalysisResult, suffix: string, dashed = false) {
  const colors = ['#dc8580', '#8cc99a', '#84b7e5']
  return ['R', 'G', 'B'].map((channel, index) => {
    const values = result.features.color.rgb_histogram[index]
    const sum = values.reduce((total, value) => total + value, 0)
    return {
      name: `${channel} · ${suffix}`,
      type: 'line' as const,
      smooth: true,
      showSymbol: false,
      data: values.map(value => sum ? value / sum : 0),
      lineStyle: { width: 1.7, color: colors[index], type: dashed ? 'dashed' as const : 'solid' as const, opacity: dashed ? 0.62 : 1 },
      areaStyle: { opacity: dashed ? 0 : 0.035 },
    }
  })
}

function ImageDropTarget({
  preview,
  name,
  label,
  displayFilter,
  zoom,
  offset,
  inputRef,
  onSelect,
  onDrop,
  onWheel,
  onPointerDown,
  onPointerMove,
  onPointerUp,
}: {
  preview: string | null
  name: string | null
  label: string
  displayFilter: string
  zoom: number
  offset: { x: number; y: number }
  inputRef: React.RefObject<HTMLInputElement | null>
  onSelect: (file: File | undefined) => void
  onDrop: (event: DragEvent<HTMLDivElement>) => void
  onWheel: (event: WheelEvent<HTMLDivElement>) => void
  onPointerDown: (event: PointerEvent<HTMLDivElement>) => void
  onPointerMove: (event: PointerEvent<HTMLDivElement>) => void
  onPointerUp: (event: PointerEvent<HTMLDivElement>) => void
}) {
  return <div
    className={`drop-zone image-canvas${preview ? ' has-image' : ''}${zoom > 1 ? ' can-pan' : ''}`}
    onDragOver={event => event.preventDefault()}
    onDrop={onDrop}
    onWheel={onWheel}
    onPointerDown={onPointerDown}
    onPointerMove={onPointerMove}
    onPointerUp={onPointerUp}
    onPointerCancel={onPointerUp}
    aria-label={label}
  >
    <input
      ref={inputRef}
      className="visually-hidden"
      type="file"
      accept="image/jpeg,image/png,image/tiff,image/webp,image/bmp"
      onChange={event => {
        onSelect(event.target.files?.[0])
        event.currentTarget.value = ''
      }}
      aria-label={`Choose ${label.toLowerCase()}`}
    />
    {preview
      ? <img src={preview} alt={name ? `Preview of ${name}` : label} draggable={false} style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})`, filter: displayFilter }} />
      : <div className="drop-prompt"><div className="empty-icon"><FileImage size={20} /></div><b>Drop an image or browse files</b><span>JPEG · PNG · TIFF · WEBP · BMP</span><small>Maximum 20 MB · analyzed locally</small><button className="button-secondary" type="button" onClick={() => inputRef.current?.click()}><Upload size={14} />Choose image</button></div>}
  </div>
}

function Measurement({ label, value }: { label: string; value: string }) {
  return <div className="measurement"><small>{label}</small><b>{value}</b></div>
}

export function Laboratory() {
  const [searchParams, setSearchParams] = useSearchParams()
  const datasetImageId = searchParams.get('image')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const [compareFile, setCompareFile] = useState<File | null>(null)
  const [comparePreview, setComparePreview] = useState<string | null>(null)
  const [compareResult, setCompareResult] = useState<AnalysisResult | null>(null)
  const [compareMode, setCompareMode] = useState(false)
  const [tab, setTab] = useState<FeatureTab>('color')
  const [displayMode, setDisplayMode] = useState<DisplayMode>('original')
  const [zoom, setZoom] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const mainInput = useRef<HTMLInputElement>(null)
  const compareInput = useRef<HTMLInputElement>(null)
  const viewerRef = useRef<HTMLElement>(null)
  const dragRef = useRef<{ x: number; y: number; offsetX: number; offsetY: number } | null>(null)

  useEffect(() => {
    if (!preview?.startsWith('blob:')) return
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  useEffect(() => {
    if (!comparePreview?.startsWith('blob:')) return
    return () => URL.revokeObjectURL(comparePreview)
  }, [comparePreview])

  useEffect(() => {
    if (!datasetImageId) return
    let active = true
    setFile(null)
    setPreview(api.datasetImagePreviewUrl(datasetImageId))
    setResult(null)
    setError(null)
    setBusy(true)
    setZoom(1)
    setOffset({ x: 0, y: 0 })
    api.datasetImageFeatures(datasetImageId)
      .then(data => { if (active) setResult(data) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load dataset image analysis') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [datasetImageId])

  function validateImage(next: File): boolean {
    if (next.size > MAX_UPLOAD_BYTES) {
      setError('Image exceeds the 20 MB upload limit.')
      return false
    }
    const extension = next.name.split('.').pop()?.toLowerCase() ?? ''
    if (!ACCEPTED_TYPES.has(next.type) && !ACCEPTED_EXTENSIONS.has(extension)) {
      setError('Choose a supported JPEG, PNG, TIFF, WEBP, or BMP image.')
      return false
    }
    setError(null)
    return true
  }

  function selectMainFile(next: File | undefined) {
    if (!next || !validateImage(next)) return
    setFile(next)
    setPreview(URL.createObjectURL(next))
    setResult(null)
    setCompareResult(null)
    if (datasetImageId) setSearchParams(params => { params.delete('image'); return params }, { replace: true })
  }

  function selectCompareFile(next: File | undefined) {
    if (!next || !validateImage(next)) return
    setCompareFile(next)
    setComparePreview(URL.createObjectURL(next))
    setCompareResult(null)
  }

  function dropHandler(select: (next: File | undefined) => void) {
    return (event: DragEvent<HTMLDivElement>) => {
      event.preventDefault()
      select(event.dataTransfer.files[0])
    }
  }

  async function analyze() {
    if (!file && !datasetImageId) return
    if (compareMode && !compareFile) {
      setError('Choose a second image before comparing.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const primaryRequest = file ? api.analyze(file) : api.datasetImageFeatures(datasetImageId!)
      const [primary, secondary] = await Promise.all([
        primaryRequest,
        compareMode && compareFile ? api.analyze(compareFile) : Promise.resolve(null),
      ])
      setResult(primary)
      setCompareResult(secondary)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Analysis failed')
    } finally {
      setBusy(false)
    }
  }

  function changeZoom(next: number) {
    const bounded = Math.min(5, Math.max(0.5, next))
    setZoom(bounded)
    if (bounded <= 1) setOffset({ x: 0, y: 0 })
  }

  function onWheel(event: WheelEvent<HTMLDivElement>) {
    if (!preview) return
    event.preventDefault()
    changeZoom(zoom + (event.deltaY < 0 ? 0.15 : -0.15))
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (zoom <= 1 || event.button !== 0) return
    event.currentTarget.setPointerCapture(event.pointerId)
    dragRef.current = { x: event.clientX, y: event.clientY, offsetX: offset.x, offsetY: offset.y }
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return
    setOffset({
      x: dragRef.current.offsetX + event.clientX - dragRef.current.x,
      y: dragRef.current.offsetY + event.clientY - dragRef.current.y,
    })
  }

  function onPointerUp() {
    dragRef.current = null
  }

  async function toggleFullscreen() {
    if (!viewerRef.current) return
    try {
      if (!document.fullscreenElement) await viewerRef.current.requestFullscreen()
      else await document.exitFullscreen()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Fullscreen is unavailable')
    }
  }

  useEffect(() => {
    const handleFullscreen = () => setFullscreen(document.fullscreenElement === viewerRef.current)
    document.addEventListener('fullscreenchange', handleFullscreen)
    return () => document.removeEventListener('fullscreenchange', handleFullscreen)
  }, [])

  const mainName = file?.name ?? (datasetImageId ? `Dataset image ${datasetImageId.slice(0, 8)}` : null)
  const chartResults = result ? [
    ...histogramSeries(result, 'A'),
    ...(compareResult ? histogramSeries(compareResult, 'B', true) : []),
  ] : []
  const chartOption = result ? {
    animation: false,
    aria: { enabled: true },
    tooltip: { trigger: 'axis' },
    legend: { show: Boolean(compareResult), textStyle: { color: '#aab6bb', fontSize: 9 }, top: 0 },
    grid: { left: 36, right: 12, top: compareResult ? 28 : 12, bottom: 24 },
    xAxis: { type: 'category', data: Array.from({ length: 16 }, (_, index) => String(index)), axisLabel: { color: '#83929b', fontSize: 8 }, axisLine: { lineStyle: { color: '#34414a' } } },
    yAxis: { type: 'value', axisLabel: { color: '#83929b', fontSize: 8, formatter: (value: number) => `${Math.round(value * 100)}%` }, splitLine: { lineStyle: { color: 'rgba(198,219,232,.08)' } } },
    series: chartResults,
  } : null
  const comparisonMetrics: [string, number, number][] = compareResult && result ? (tab === 'color'
    ? [
      ['Mean brightness', result.features.color.brightness_mean, compareResult.features.color.brightness_mean],
      ['Mean saturation', result.features.color.saturation_mean, compareResult.features.color.saturation_mean],
    ]
    : tab === 'texture'
      ? Object.keys(result.features.texture.glcm).map(key => [
        `GLCM ${key}`,
        result.features.texture.glcm[key],
        compareResult.features.texture.glcm[key],
      ] as [string, number, number])
      : Object.keys(result.features.frequency).map(key => [
        key.replaceAll('_', ' '),
        result.features.frequency[key],
        compareResult.features.frequency[key],
      ] as [string, number, number])) : []

  return (
    <div className="page-stack">
      <div className="page-intro"><div className="eyebrow">IMAGE LABORATORY</div><h1>Inspect an image</h1><p>Measure descriptive color, texture and frequency features locally. These measurements do not identify biological origin.</p></div>
      <section className={`panel viewer-panel${fullscreen ? ' fullscreen-viewer' : ''}`} ref={viewerRef}>
        <div className="panel-title"><span>IMAGE VIEWER</span><span className="file-name">{mainName ?? 'No image selected'}</span></div>
        <div className={`viewer-panes${compareMode ? ' comparing' : ''}`}>
          <div className="viewer-pane">
            {compareMode && <div className="pane-label">IMAGE A</div>}
            <ImageDropTarget
              preview={preview}
              name={mainName}
              label="Primary image"
              displayFilter={DISPLAY_FILTERS[displayMode]}
              zoom={zoom}
              offset={offset}
              inputRef={mainInput}
              onSelect={selectMainFile}
              onDrop={dropHandler(selectMainFile)}
              onWheel={onWheel}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
            />
            {preview && <button className="replace-image" onClick={() => mainInput.current?.click()}>Replace image</button>}
          </div>
          {compareMode && <div className="viewer-pane">
            <div className="pane-label">IMAGE B {compareFile ? `· ${compareFile.name}` : ''}</div>
            <ImageDropTarget
              preview={comparePreview}
              name={compareFile?.name ?? null}
              label="Comparison image"
              displayFilter={DISPLAY_FILTERS[displayMode]}
              zoom={zoom}
              offset={offset}
              inputRef={compareInput}
              onSelect={selectCompareFile}
              onDrop={dropHandler(selectCompareFile)}
              onWheel={onWheel}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
            />
            {comparePreview && <button className="replace-image" onClick={() => compareInput.current?.click()}>Replace comparison</button>}
          </div>}
        </div>
        <div className="viewer-toolbar">
          <div className="zoom-controls" aria-label="Image zoom controls">
            <button onClick={() => changeZoom(zoom - 0.25)} disabled={!preview || zoom <= 0.5} aria-label="Zoom out"><Minus size={14} /></button>
            <span>{Math.round(zoom * 100)}%</span>
            <button onClick={() => changeZoom(zoom + 0.25)} disabled={!preview || zoom >= 5} aria-label="Zoom in"><Plus size={14} /></button>
            <button onClick={() => { changeZoom(1); setOffset({ x: 0, y: 0 }) }} disabled={!preview} aria-label="Fit image">Fit</button>
            <button onClick={toggleFullscreen} disabled={!preview} aria-label={fullscreen ? 'Exit fullscreen' : 'View fullscreen'}><Fullscreen size={14} /></button>
          </div>
          <label className="display-mode">Preview
            <select value={displayMode} onChange={event => setDisplayMode(event.target.value as DisplayMode)} aria-label="Image display mode">
              <option value="original">Original</option>
              <option value="grayscale">Grayscale</option>
              <option value="contrast">High contrast</option>
              <option value="saturation">Enhanced saturation</option>
            </select>
          </label>
          <button className={`compare-toggle${compareMode ? ' enabled' : ''}`} onClick={() => { setCompareMode(value => !value); setCompareResult(null) }} aria-pressed={compareMode}>
            {compareMode ? <X size={14} /> : <Plus size={14} />}{compareMode ? 'Close comparison' : 'Compare image'}
          </button>
          <button className="button-primary" onClick={analyze} disabled={(!file && !datasetImageId) || busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ScanSearch size={16} />}{busy ? 'Analyzing…' : compareMode ? 'Analyze both' : 'Analyze image'}</button>
        </div>
        {zoom > 1 && <div className="viewer-hint">Drag the image to pan · scroll or use + / − to zoom</div>}
        {displayMode !== 'original' && <div className="viewer-hint">Display filter only · scientific features are still measured from the original image</div>}
        {error && <div className="inline-alert" role="alert">{error}</div>}
      </section>

      <section className="panel analysis-panel analysis-wide">
        <div className="panel-title"><span>ANALYSIS OUTPUT</span><span className={`pill ${result ? 'success' : 'muted'}`}>{result ? compareResult ? 'A / B MEASURED' : 'MEASURED' : 'AWAITING INPUT'}</span></div>
        {!result ? <div className="empty-content compact"><div className="empty-icon"><Upload size={19} /></div><h3>Measurements appear here</h3><p>Choose an image and run the local feature analysis. Results remain descriptive; no biological classification is implied.</p></div> : <>
          <div className="feature-tabs" role="tablist" aria-label="Feature groups">
            {(['color', 'texture', 'frequency'] as const).map(item =>             <button key={item} id={`feature-tab-${item}`} role="tab" aria-controls="feature-panel" aria-selected={tab === item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>{item[0].toUpperCase() + item.slice(1)}</button>)}
          </div>
          <div className="analysis-grid" id="feature-panel" role="tabpanel" aria-labelledby={`feature-tab-${tab}`}>
            <div className="feature-results">
              <div className="measurement"><small>IMAGE A · DIMENSIONS</small><b>{result.metadata.width} × {result.metadata.height} px</b></div>
              {tab === 'color' && <>
                <Measurement label="MEAN BRIGHTNESS" value={result.features.color.brightness_mean.toFixed(4)} />
                <Measurement label="MEAN SATURATION" value={result.features.color.saturation_mean.toFixed(4)} />
                {compareResult && <Measurement label="IMAGE B · DIMENSIONS" value={`${compareResult.metadata.width} × ${compareResult.metadata.height} px`} />}
                <div className="histogram-wrap">
                  <div className="histogram-title">NORMALIZED RGB INTENSITY DISTRIBUTION <span>{compareResult ? 'A solid · B dashed · 16 bins' : 'Relative frequency · 16 bins'}</span></div>
                  {chartOption && <ReactEChartsCore echarts={echarts} option={chartOption} style={{ height: 205 }} notMerge />}
                </div>
              </>}
              {tab === 'texture' && <>
                {Object.entries(result.features.texture.glcm).map(([name, value]) => <Measurement key={name} label={`GLCM · ${name.toUpperCase()}`} value={value.toFixed(5)} />)}
                <Measurement label="LBP UNIFORM PATTERN BINS" value={String(result.features.texture.lbp_histogram.length)} />
                <Measurement label="QUANTIZED GRAYSCALE ENTROPY" value={`${result.features.texture.entropy_bits.toFixed(5)} bits`} />
              </>}
              {tab === 'frequency' && Object.entries(result.features.frequency).map(([name, value]) => <Measurement key={name} label={name.replaceAll('_', ' ').toUpperCase()} value={value.toFixed(5)} />)}
              {compareResult && <div className="comparison-table-wrap">
                <div className="histogram-title">DESCRIPTIVE FEATURE COMPARISON <span>Δ = B − A</span></div>
                <table className="comparison-table"><thead><tr><th>FEATURE</th><th>A</th><th>B</th><th>Δ</th></tr></thead><tbody>
                  {comparisonMetrics.map(([name, valueA, valueB]) => <tr key={name}><td>{name}</td><td>{valueA.toFixed(5)}</td><td>{valueB.toFixed(5)}</td><td>{(valueB - valueA).toFixed(5)}</td></tr>)}
                </tbody></table>
              </div>}
            </div>
            <aside className="feature-side">
              <h3>Acquisition context</h3>
              <p>Photographic color and texture can vary with illumination, angle, exposure, camera and processing. The measurements summarize these image files only.</p>
              <div className="feature-side-row"><span>FORMAT</span><b>{result.metadata.format}</b></div>
              <div className="feature-side-row"><span>SHA-256</span><b title={result.metadata.sha256}>{result.metadata.sha256.slice(0, 12)}…</b></div>
              {compareResult && <div className="compare-note"><b>Comparison is descriptive</b><span>Acquisition conditions may differ; this overlay is not a controlled scientific comparison.</span></div>}
            </aside>
          </div>
          <div className="science-note">{result.interpretation}</div>
        </>}
      </section>
    </div>
  )
}
