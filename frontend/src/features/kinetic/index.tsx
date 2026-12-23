/*
 * Project SENTINEL — F12-B Stage 1: KINETIC MATTER
 * Full-viewport creative showcase demonstrating the new artistic identity,
 * sculpted KSC-01 Spindle Core & S-01 Monolith 5-Axis Machining Center.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Gauge, Pause, Play, Tag } from 'lucide-react'
import { useLive } from '../../live/store'
import { value } from '../../ui/format'
import { SUBJECTS, type CameraShot, type SubjectId } from './data'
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
  const [showAnnotations, setShowAnnotations] = useState(false)
  const [previewSpin, setPreviewSpin] = useState(true)
  const [loadStatus, setLoadStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [errorMessage, setErrorMessage] = useState('')
  const [annotations, setAnnotations] = useState<ProjectedAnnotation[]>([])
  const [profileTrigger, setProfileTrigger] = useState(0)
  const [stats, setStats] = useState<KineticStats | null>(null)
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

  const switchSubject = useCallback((next: SubjectId) => {
    setSubject(next)
    setActiveShotId(SUBJECTS[next].shots[0]!.id)
    setMode(SUBJECTS[next].defaultMode)
    setExplode(0)
    setShotKey(k => k + 1)
    setAnnotations([])
    setStats(null)
    setProfileTrigger(0)
  }, [])

  const selectShot = useCallback((shot: CameraShot) => {
    setActiveShotId(shot.id)
    if (shot.mode) setMode(shot.mode)
    if (shot.explode !== undefined) setExplode(shot.explode)
    setShotKey(k => k + 1)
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

  return (
    <div className="km-root" onPointerMove={handlePointerMove}>
      {/* Monumental layered background typography */}
      <div className="km-hero-wordmark" aria-hidden="true">
        <span>KINETIC</span>
        <span>MATTER</span>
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
            onFailure={onFailure}
            pointerRef={pointerRef}
          />
        )}
      </div>

      <div className="km-vignette" aria-hidden="true" />

      {/* Minimal spatial top bar */}
      <header className="km-topbar">
        <Link to="/" className="km-brand" aria-label="Return to SENTINEL operations console">
          <strong>SENTINEL</strong>
          <span>STAGE 01</span>
        </Link>

        <nav className="km-nav-pills" aria-label="Creative showcase switcher">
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
            Console <ArrowUpRight size={12} aria-hidden="true" />
          </Link>
        </nav>
      </header>

      {/* Asymmetrical editorial title block */}
      <section className="km-editorial" aria-label="Mechanical asset introduction">
        <span className="km-eyebrow">{spec.code} · {mode === 'blueprint' ? 'BLUEPRINT STUDY' : mode === 'cutaway' ? 'ILLUSTRATIVE CUTAWAY' : 'MECHANICAL SCULPTURE'}</span>
        <h1 className="km-title">{spec.name}</h1>
        <p className="km-subtitle">{spec.subtitle}</p>
        <p className="km-spec">{spec.specLine}</p>
      </section>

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
          <span>{value(stats.assetKiB)} KiB GLB · {stats.loadMs} ms load</span>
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
