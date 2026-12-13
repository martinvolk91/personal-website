import { useCallback, useEffect, useRef, useState } from 'react'
import { LoadError, RedirectingToLogin, loadCatalogue } from './api'
import { useScrollTop } from './hooks'
import { buildRound } from './lib/round'
import { SETTINGS_KEY, type Settings, parseSettings, storage } from './lib/settings'
import { STATS_KEY, type Stats, addResults, emptyStats, parseStats } from './lib/stats'
import { GalleryScreen } from './screens/GalleryScreen'
import { QuizScreen } from './screens/QuizScreen'
import { StartScreen } from './screens/StartScreen'
import { ErrorScreen, LoadingScreen } from './screens/StatusScreens'
import { SummaryScreen } from './screens/SummaryScreen'
import type { AnswerResult, Catalogue, Mode, Question } from './types'

/** The app is a small state machine of screens (no router). */
type Screen =
  | { name: 'start' }
  | { name: 'gallery' }
  | { name: 'quiz'; mode: Mode; questions: Question[]; round: number }
  | { name: 'summary'; mode: Mode; results: AnswerResult[]; round: number }

type Load = { state: 'loading' } | { state: 'error'; message: string; detail?: string } | { state: 'ready'; catalogue: Catalogue }

export function App() {
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [screen, setScreen] = useState<Screen>({ name: 'start' })
  const [settings, setSettings] = useState<Settings>(() => parseSettings(storage.get(SETTINGS_KEY)))
  const [stats, setStats] = useState<Stats>(() => parseStats(storage.get(STATS_KEY)))
  const roundCounter = useRef(0)
  useScrollTop(screen.name === 'quiz' || screen.name === 'summary' ? `${screen.name}-${screen.round}` : screen.name)

  useEffect(() => {
    const ctrl = new AbortController()
    loadCatalogue(ctrl.signal)
      .then((catalogue) => setLoad({ state: 'ready', catalogue }))
      .catch((e: unknown) => {
        if (ctrl.signal.aborted || e instanceof RedirectingToLogin) return
        if (e instanceof LoadError) setLoad({ state: 'error', message: e.message, detail: e.detail })
        else setLoad({ state: 'error', message: 'Unerwarteter Fehler.', detail: String(e) })
      })
    return () => ctrl.abort()
  }, [])

  const updateSettings = useCallback((s: Settings) => {
    setSettings(s)
    storage.set(SETTINGS_KEY, JSON.stringify(s))
  }, [])

  if (load.state === 'loading') return <LoadingScreen />
  if (load.state === 'error') return <ErrorScreen message={load.message} detail={load.detail} />
  const { catalogue } = load

  const start = (mode: Mode) => {
    roundCounter.current += 1
    setScreen({ name: 'quiz', mode, questions: buildRound(catalogue, mode, settings.roundSize), round: roundCounter.current })
  }

  const finish = (mode: Mode, round: number, results: AnswerResult[]) => {
    if (results.length === 0) {
      setScreen({ name: 'start' })
      return
    }
    // Lifetime stats are updated exactly once per round, here.
    const next = addResults(stats, results)
    setStats(next)
    storage.set(STATS_KEY, JSON.stringify(next))
    setScreen({ name: 'summary', mode, results, round })
  }

  const resetStats = () => {
    const empty = emptyStats()
    setStats(empty)
    storage.remove(STATS_KEY)
  }

  switch (screen.name) {
    case 'quiz':
      return (
        <QuizScreen
          key={screen.round}
          catalogue={catalogue}
          mode={screen.mode}
          settings={settings}
          questions={screen.questions}
          onFinish={(results) => finish(screen.mode, screen.round, results)}
        />
      )
    case 'summary':
      return (
        <SummaryScreen
          catalogue={catalogue}
          mode={screen.mode}
          results={screen.results}
          onAgain={() => start(screen.mode)}
          onHome={() => setScreen({ name: 'start' })}
        />
      )
    case 'gallery':
      return <GalleryScreen catalogue={catalogue} onBack={() => setScreen({ name: 'start' })} />
    default:
      return (
        <StartScreen
          catalogue={catalogue}
          settings={settings}
          stats={stats}
          onSettings={updateSettings}
          onStart={start}
          onGallery={() => setScreen({ name: 'gallery' })}
          onResetStats={resetStats}
        />
      )
  }
}
