/*
 * Project SENTINEL — F12-B Stage 2: KINETIC MATTER
 * Unified spatial website experience connecting the approved KSC-01 Spindle Core
 * and S-01 Monolith 5X directly to SENTINEL's operational pages.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Gauge, Menu, Pause, Play, RotateCcw, Tag, X } from 'lucide-react'
import { useLive } from '../../live/store'
import { value } from '../../ui/format'
import {
  CAPABILITIES, CHAPTERS, OPERATIONAL_LINKS, SUBJECTS,
  type CameraShot, type ChapterSpec, type SubjectId,
} from './data'
import type { VisualMode } from './materials'
import { KineticViewport, type KineticStats, type ProjectedAnnotation } from './viewport'
import './kinetic.css'

function supportsWebGL2() {
  try {
    const probe = document.createElement('canvas').getContext('webgl2')
    if (!probe) return false
    probe.getExtension('WEBGL_lose_context')?.loseContext()
    return true
  } catch {
    return false
  }
}

function useMedia(query: string) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setMatches(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [query])
  return matches
}

const MODES: ReadonlyArray<{ id: VisualMode; label: string }> = [
  { id: 'solid', label: 'Solid' },
  { id: 'cutaway', label: 'Cutaway' },
  { id: 'blueprint', label: 'Blueprint' },
]

export default function KineticStudioPage() {
  const [webgl] = useState(supportsWebGL2)
  const [subject, setSubject] = useState<SubjectId>('core')
  const [mode, setMode] = useState<VisualMode>('solid')
  const [explode, setExplode] = useState(0)
  const [activeShotId, setActiveShotId] = useState('hero')
  const [shotKey, setShotKey] = useState(0)
  const [activeChapterId, setActiveChapterId] = useState<string | null>(CHAPTERS[0]!.id)
  const [menuOpen, setMenuOpen] = useState(false)
  const [showAnnotations, setShowAnnotations] = useState(false)
  const [previewSpin, setPreviewSpin] = useState(true)
  const [loadStatus, setLoadStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [errorMessage, setErrorMessage] = useState('')
  const [annotations, setAnnotations] = useState<ProjectedAnnotation[]>([])
  const [profileTrigger, setProfileTrigger] = useState(0)
  const [stats, setStats] = useState<KineticStats | null>(null)
  const [entered, setEntered] = useState(false)
  const pointerRef = useRef({ x: 0, y: 0 })

  const compact = useMedia('(max-width: 860px)')
  const reduced = useMedia('(prefers-reduced-motion: reduce)')

  // Observe real backend telemetry (if connected); never fabricate readings
  const connection = useLive(s => s.connection)
  const livePlaying = useLive(s => s.state?.scheduler.playing)
  const liveRpm = useLive(s => s.state?.machines[0]?.actual_rpm)
  const isBackendLive = connection === 'live' && liveRpm !== undefined

  const spec = SUBJECTS[subject]
  const activeShot: CameraShot = spec.shots.find(s => s.id === activeShotId) ?? spec.shots[0]!
  const activeChapter: ChapterSpec | null = activeChapterId
    ? (CHAPTERS.find(c => c.id === activeChapterId) ?? null)
    : null

  // Restrained editorial reveal synchronized with the ~1.2s camera settle
  useEffect(() => {
    if (reduced) {
      setEntered(true)
      return
    }
    const id = window.requestAnimationFrame(() => setEntered(true))
    return () => window.cancelAnimationFrame(id)
  }, [reduced])

  const switchSubject = useCallback((next: SubjectId) => {
    setSubject(next)
    setActiveChapterId(null)
    setActiveShotId(SUBJECTS[next].shots[0]!.id)
    setMode(SUBJECTS[next].defaultMode)
    setExplode(0)
    setShotKey(k => k + 1)
    setAnnotations([])
    setStats(null)
    setProfileTrigger(0)
  }, [])

  const applyChapter = useCallback((chapter: ChapterSpec) => {
    setActiveChapterId(chapter.id)
    setSubject(chapter.subject)
    setActiveShotId(chapter.shotId)
    setMode(chapter.mode)
    setExplode(chapter.explode)
    setShowAnnotations(Boolean(chapter.showAnnotations))
    setShotKey(k => k + 1)
    if (chapter.subject !== subject) {
      setAnnotations([])
      setStats(null)
    }
  }, [subject])

  const selectShot = useCallback((shot: CameraShot) => {
    setActiveChapterId(null)
    setActiveShotId(shot.id)
    if (shot.mode) setMode(shot.mode)
    if (shot.explode !== undefined) setExplode(shot.explode)
    setShotKey(k => k + 1)
  }, [])

  const resetView = useCallback(() => {
    const hero = SUBJECTS[subject].shots[0]!
    setActiveShotId(hero.id)
    setMode(SUBJECTS[subject].defaultMode)
    setExplode(0)
    setShotKey(k => k + 1)
  }, [subject])

  const handleUserInteract = useCallback(() => {
    // User drag/zoom immediately takes priority over active chapter choreography
    setActiveChapterId(prev => (prev ? null : prev))
  }, [])

  const onLoadState = useCallback((status: 'loading' | 'ready' | 'failed', message?: string) => {
    setLoadStatus(status)
    if (message) setErrorMessage(message)
  }, [])

  const onFailure = useCallback((message: string) => {
    setLoadStatus('failed')
    setErrorMessage(message)
  }, [])

  const handlePointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    pointerRef.current.x = (e.clientX / window.innerWidth - 0.5) * 2
    pointerRef.current.y = (0.5 - e.clientY / window.innerHeight) * 2
  }, [])

  const onKeyDown = useCallback((e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape' && menuOpen) setMenuOpen(false)
  }, [menuOpen])

  const eyebrowText = activeChapter
    ? activeChapter.eyebrow
    : `${spec.code} · ${mode === 'blueprint' ? 'BLUEPRINT STUDY' : mode === 'cutaway' ? 'ILLUSTRATIVE CUTAWAY' : 'MECHANICAL SCULPTURE'}`

  const headlineText = activeChapter ? activeChapter.headline : spec.name
  const subtitleText = activeChapter ? activeChapter.copy : spec.subtitle
  const isChapter04 = activeChapter?.id === 'intelligence'

  return (
    <div
      className={`km-root ${entered ? 'is-entered' : ''}`}
      data-subject={subject}
      onPointerMove={handlePointerMove}
      onKeyDown={onKeyDown}
    >
      {/* Monumental layered background typography */}
      <div className="km-hero-wordmark" aria-hidden="true">
        <span>{subject === 'core' ? 'KINETIC' : 'MONOLITH'}</span>
        <span>{subject === 'core' ? 'MATTER' : 'SERIES 01'}</span>
      </div>

      {/* Full-viewport 3D sculpture stage */}
      <div className="km-canvas-wrap">
        {webgl && loadStatus !== 'failed' && (
          <KineticViewport
            subject={subject}
            mode={mode}
            explode={explode}
            previewSpin={previewSpin}
            compact={compact}
            reduced={reduced}
            shot={activeShot}
            shotKey={shotKey}
            showAnnotations={showAnnotations}
            profileTrigger={profileTrigger}
            onAnnotations={setAnnotations}
            onStats={setStats}
            onLoadState={onLoadState}
            onUserInteract={handleUserInteract}
            onFailure={onFailure}
            pointerRef={pointerRef}
          />
        )}
      </div>

      {/* Atmospheric vignette + editorial legibility scrim */}
      <div className="km-vignette" aria-hidden="true" />
      <div className="km-editorial-scrim" aria-hidden="true" />

      {/* Unified editorial top bar */}
      <header className="km-topbar">
        <div className="km-topbar-left">
          <Link to="/" className="km-brand" aria-label="Open SENTINEL factory workspace">
            <strong>SENTINEL</strong>
            <span>KINETIC MATTER</span>
          </Link>
        </div>

        <nav className="km-nav-pills" aria-label="Mechanical subject switcher">
          <button
            type="button"
            aria-pressed={subject === 'core'}
            onClick={() => switchSubject('core')}
          >
            KSC-01 Core
          </button>
          <button
            type="button"
            aria-pressed={subject === 'machine'}
            onClick={() => switchSubject('machine')}
          >
            S-01 Monolith
          </button>
          <Link to="/" className="km-console-link">
            Factory <ArrowUpRight size={12} aria-hidden="true" />
          </Link>
          <button
            type="button"
            className="km-menu-btn"
            aria-expanded={menuOpen}
            aria-controls="km-ops-drawer"
            aria-label={menuOpen ? 'Close workspace navigation' : 'Open workspace navigation'}
            onClick={() => setMenuOpen(v => !v)}
          >
            {menuOpen ? <X size={14} aria-hidden="true" /> : <Menu size={14} aria-hidden="true" />}
            <span>Routes</span>
          </button>
        </nav>
      </header>

      {/* Slide-down unified workspace navigation drawer */}
      {menuOpen && (
        <nav id="km-ops-drawer" className="km-ops-drawer" aria-label="Operational destinations">
          <div className="km-ops-drawer-head">
            <span>SENTINEL WORKSPACE</span>
            <small>Direct operational access</small>
          </div>
          <div className="km-ops-grid">
            {OPERATIONAL_LINKS.map(item => (
              <Link
                key={item.to}
                to={item.to}
                className="km-ops-link"
                onClick={() => setMenuOpen(false)}
              >
                <span>{item.label}</span>
                <ArrowUpRight size={13} aria-hidden="true" />
              </Link>
            ))}
          </div>
        </nav>
      )}

      {/* Asymmetrical editorial hero / chapter block */}
      <section className="km-editorial" aria-label="Mechanical narrative and identity">
        <span className="km-eyebrow">{eyebrowText}</span>
        <h1 className="km-title">{headlineText}</h1>
        <p className="km-subtitle">{subtitleText}</p>
        <p className="km-spec">{spec.specLine}</p>

        <div className="km-hero-actions">
          <Link to="/" className="km-cta-primary">
            Open Factory <ArrowUpRight size={13} aria-hidden="true" />
          </Link>
          <button
            type="button"
            className="km-cta-secondary"
            onClick={() => {
              const idx = activeChapter ? CHAPTERS.findIndex(c => c.id === activeChapter.id) : -1
              const next = CHAPTERS[(idx + 1) % CHAPTERS.length]!
              applyChapter(next)
            }}
          >
            {activeChapter?.id === 'intelligence' ? 'Restart story' : activeChapter ? 'Next chapter' : 'Explore story'}
          </button>
        </div>
      </section>

      {/* Optional, interruptible chapter rail */}
      <nav className="km-chapters" aria-label="Narrative chapters">
        {CHAPTERS.map(ch => {
          const active = activeChapterId === ch.id
          return (
            <button
              key={ch.id}
              type="button"
              className="km-chapter-btn"
              aria-current={active ? 'step' : undefined}
              onClick={() => applyChapter(ch)}
            >
              <span className="km-chapter-idx">{ch.index}</span>
              <span className="km-chapter-label">{ch.label}</span>
            </button>
          )
        })}
      </nav>

      {/* Chapter 04 operational capabilities strip (no fabricated ML results) */}
      {isChapter04 && (
        <section className="km-capabilities" aria-label="SENTINEL operational capabilities">
          {CAPABILITIES.map(cap => (
            <Link key={cap.label} to={cap.to} className="km-cap-item">
              <strong>{cap.label} <ArrowUpRight size={12} aria-hidden="true" /></strong>
              <span>{cap.detail}</span>
            </Link>
          ))}
        </section>
      )}

      {/* Honest live vs illustrative status indicator */}
      <aside className="km-status-corner" aria-label="Motion source indicator">
        <span className="km-status-pill">
          <span className={'km-dot ' + (isBackendLive && livePlaying ? 'live' : '')} aria-hidden="true" />
          {isBackendLive
            ? (livePlaying ? 'Live Backend RPM' : 'Backend Paused')
            : 'Illustrative Preview'}
        </span>
        {isBackendLive && (
          <div className="km-rpm-readout">
            {value(liveRpm)}<small>RPM</small>
          </div>
        )}
      </aside>

      {/* 3D-projected engineering annotations */}
      {showAnnotations && annotations.length > 0 && (
        <div className="km-annotations" aria-label="Engineering annotations">
          {annotations.map(a => a.visible && (
            <div
              key={a.id}
              className={`km-callout km-callout-${a.align}`}
              style={{ left: `${a.x}px`, top: `${a.y}px` }}
            >
              <span className="km-callout-tag">{a.tag}</span>
              <strong>{a.title}</strong>
              <p>{a.detail}</p>
            </div>
          ))}
        </div>
      )}

      {/* Optional live GPU performance readout */}
      {stats && (
        <output className="km-stats" aria-label="Measured rendering performance">
          <strong>{stats.fps} FPS OBSERVED · {stats.frames} FRAMES</strong>
          <span>{stats.calls} draw calls · {value(stats.triangles)} triangles</span>
          <span>{stats.geometries} geometries · {stats.textures} textures</span>
          <span>{value(stats.assetKiB)} KiB GLB · {stats.loadMs} ms ({stats.cached ? 'cached' : 'fetch'})</span>
          <span>{stats.renderer}</span>
        </output>
      )}

      {/* Floating bottom precision inspection dock */}
      {webgl && loadStatus !== 'failed' && (
        <div className="km-dock" role="toolbar" aria-label="Mechanical inspection controls">
          <div className="km-dock-group" role="group" aria-label="Camera presets">
            {spec.shots.map(shot => (
              <button
                key={shot.id}
                type="button"
                aria-pressed={activeShotId === shot.id}
                onClick={() => selectShot(shot)}
              >
                {shot.label}
              </button>
            ))}
          </div>

          <span className="km-dock-sep" aria-hidden="true" />

          <div className="km-dock-group" role="group" aria-label="Render modes">
            {MODES.map(m => (
              <button
                key={m.id}
                type="button"
                aria-pressed={mode === m.id}
                onClick={() => setMode(m.id)}
              >
                {m.label}
              </button>
            ))}
          </div>

          <span className="km-dock-sep" aria-hidden="true" />

          <label className="km-slider-wrap">
            <span>Explode</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={explode}
              aria-label="Exploded assembly separation"
              onChange={e => setExplode(Number(e.target.value))}
            />
            <span className="km-slider-val">{Math.round(explode * 100)}%</span>
          </label>

          <span className="km-dock-sep" aria-hidden="true" />

          <div className="km-dock-group">
            <button
              type="button"
              aria-pressed={showAnnotations}
              aria-label="Toggle engineering annotations"
              title="Engineering annotations"
              onClick={() => setShowAnnotations(v => !v)}
            >
              <Tag size={13} aria-hidden="true" /> Notes
            </button>
            <button
              type="button"
              aria-label="Reset camera and assembly view"
              title="Reset view"
              onClick={resetView}
            >
              <RotateCcw size={13} aria-hidden="true" />
            </button>
            {!isBackendLive && (
              <button
                type="button"
                aria-pressed={previewSpin}
                aria-label={previewSpin ? 'Pause preview spin' : 'Play preview spin'}
                title="Toggle illustrative spin preview"
                onClick={() => setPreviewSpin(v => !v)}
              >
                {previewSpin ? <Pause size={13} aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
              </button>
            )}
            <button
              type="button"
              aria-label="Measure rendering performance"
              title="Measure render"
              onClick={() => { setStats(null); setProfileTrigger(n => n + 1) }}
            >
              <Gauge size={13} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {/* Loading & WebGL Fallback Overlay */}
      {(!webgl || loadStatus !== 'ready') && (
        <div className="km-overlay" role="status">
          <h2>{!webgl ? 'WebGL 2 unavailable' : loadStatus === 'failed' ? 'Studio view unavailable' : `Loading ${spec.code}`}</h2>
          <p>
            {!webgl
              ? 'This device could not initialize WebGL 2. The operational console remains available.'
              : loadStatus === 'failed'
                ? errorMessage
                : 'Preparing procedural PBR materials, softbox reflections and precision geometry.'}
          </p>
          {(!webgl || loadStatus === 'failed') && (
            <Link to="/machines" className="button">Open machine inspector <ArrowUpRight size={14} /></Link>
          )}
        </div>
      )}
    </div>
  )
}
