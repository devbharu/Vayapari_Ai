import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import { useVoiceRecorder } from '../hooks/useVoiceRecorder'

const VyapariContext = createContext(null)

function makeId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

export function VyapariProvider({ children }) {
  const [activeView, setActiveView] = useState('desk')
  const [mode, setMode] = useState('assistant')
  const [inputLanguage, setInputLanguage] = useState('auto')
  const [replyLanguage, setReplyLanguage] = useState('same')
  const [languages, setLanguages] = useState([])
  const [health, setHealth] = useState({ status: 'loading', speech: false })

  const [sessionId, setSessionId] = useState(() => makeId('sess'))
  const userId = 'shopkeeper'

  const [overview, setOverview] = useState(null)
  const [inventory, setInventory] = useState(null)
  const [credits, setCredits] = useState(null)
  const [transactions, setTransactions] = useState(null)
  const [connectors, setConnectors] = useState([])

  const [turns, setTurns] = useState([])
  const [selectedArtifact, setSelectedArtifact] = useState(null)
  const [voicePhase, setVoicePhase] = useState('idle') // idle | listening | processing | speaking
  const [playingTurnId, setPlayingTurnId] = useState(null)
  const [error, setError] = useState(null)

  const audioRef = useRef(null)
  const recorder = useVoiceRecorder()

  const refreshDashboard = useCallback(async () => {
    try {
      const [ov, inv, cred, tx] = await Promise.all([
        api.dashboardOverview(),
        api.dashboardInventory(),
        api.dashboardCredits(),
        api.dashboardTransactions(),
      ])
      setOverview(ov)
      setInventory(inv)
      setCredits(cred)
      setTransactions(tx)
    } catch {
      // handled via health indicator if backend is offline
    }
  }, [])

  const refreshConnectors = useCallback(async () => {
    try {
      const res = await api.listConnectors(userId)
      setConnectors(res.connectors || [])
    } catch {
      // ignore if backend not reachable yet
    }
  }, [userId])

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: 'offline', speech: false }))
    api.languages().then(setLanguages).catch(() => {})
    refreshDashboard()
    refreshConnectors()
  }, [refreshDashboard, refreshConnectors])

  useEffect(() => {
    const onMessage = (event) => {
      if (event.data?.type === 'vyapari_oauth') {
        refreshConnectors()
      }
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [refreshConnectors])

  const stopAudio = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current = null
    }
    setPlayingTurnId(null)
    setVoicePhase((prev) => (prev === 'speaking' ? 'idle' : prev))
  }, [])

  const playAudioClip = useCallback((turnId, base64Data, mimeType) => {
    if (!base64Data) return
    stopAudio()
    const audio = new Audio(`data:${mimeType || 'audio/wav'};base64,${base64Data}`)
    audioRef.current = audio
    setPlayingTurnId(turnId)
    setVoicePhase('speaking')
    audio.onended = () => {
      setPlayingTurnId(null)
      setVoicePhase('idle')
    }
    audio.onerror = () => {
      setPlayingTurnId(null)
      setVoicePhase('idle')
    }
    audio.play().catch(() => {
      setPlayingTurnId(null)
      setVoicePhase('idle')
    })
  }, [stopAudio])

  const toggleRecording = useCallback(async () => {
    setError(null)
    if (!recorder.isRecording) {
      stopAudio()
      try {
        await recorder.start()
        setVoicePhase('listening')
      } catch (err) {
        setError(err.message || 'Could not start microphone.')
        setVoicePhase('idle')
      }
      return
    }

    setVoicePhase('processing')
    try {
      const { blob, filename } = await recorder.stop()
      const res = await api.voiceTurn({
        audioBlob: blob,
        filename,
        mode,
        sessionId,
        userId,
        inputLanguage,
        replyLanguage,
      })
      const turnId = makeId('turn')
      const entry = {
        id: turnId,
        transcript: res.transcript,
        detectedLanguage: res.detected_language,
        replyText: res.text,
        replyLanguage: res.language,
        mode: res.mode,
        kind: res.kind,
        artifacts: res.artifacts || [],
        sql: res.sql || [],
        audio: res.audio,
        audioMime: res.audio_mime,
        ok: res.ok,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }
      setTurns((prev) => [...prev, entry])
      if (entry.artifacts.length > 0) {
        setSelectedArtifact({ turnId, index: 0, artifact: entry.artifacts[0], sql: entry.sql })
      }
      if (res.kind === 'write') {
        refreshDashboard()
      }
      if (res.kind === 'tool') {
        refreshConnectors()
      }
      if (res.audio && mode === 'assistant') {
        playAudioClip(turnId, res.audio, res.audioMime)
      } else {
        setVoicePhase('idle')
      }
    } catch (err) {
      setError(err.message || 'Voice request failed.')
      setVoicePhase('idle')
    }
  }, [
    recorder,
    stopAudio,
    mode,
    sessionId,
    userId,
    inputLanguage,
    replyLanguage,
    refreshDashboard,
    refreshConnectors,
    playAudioClip,
  ])

  const connectApp = useCallback(async (slug) => {
    setError(null)
    try {
      const res = await api.connectConnector(slug, userId)
      if (res.auth_url) {
        window.open(res.auth_url, 'vyapari_oauth', 'width=520,height=640')
      } else if (res.connected) {
        await refreshConnectors()
      }
      return res
    } catch (err) {
      setError(err.message)
      return null
    }
  }, [userId, refreshConnectors])

  const disconnectApp = useCallback(async (slug) => {
    setError(null)
    try {
      await api.disconnectConnector(slug, userId)
      await refreshConnectors()
    } catch (err) {
      setError(err.message)
    }
  }, [userId, refreshConnectors])

  const executeConnectorAction = useCallback(async (slug, action, params) => {
    setError(null)
    const res = await api.executeConnector(slug, userId, action, params)
    await refreshConnectors()
    return res
  }, [userId, refreshConnectors])

  const clearConversation = useCallback(() => {
    stopAudio()
    setTurns([])
    setSelectedArtifact(null)
    setSessionId(makeId('sess'))
    setError(null)
  }, [stopAudio])

  const languageMap = useMemo(() => {
    const map = {}
    for (const l of languages) map[l.code] = l
    return map
  }, [languages])

  const value = {
    activeView,
    setActiveView,
    mode,
    setMode,
    inputLanguage,
    setInputLanguage,
    replyLanguage,
    setReplyLanguage,
    languages,
    languageMap,
    health,
    overview,
    inventory,
    credits,
    transactions,
    connectors,
    turns,
    selectedArtifact,
    setSelectedArtifact,
    voicePhase,
    playingTurnId,
    elapsedSeconds: recorder.elapsedSeconds,
    audioLevel: recorder.audioLevel,
    error,
    setError,
    toggleRecording,
    playAudioClip,
    stopAudio,
    clearConversation,
    refreshDashboard,
    refreshConnectors,
    connectApp,
    disconnectApp,
    executeConnectorAction,
  }

  return <VyapariContext.Provider value={value}>{children}</VyapariContext.Provider>
}

export function useVyapari() {
  const ctx = useContext(VyapariContext)
  if (!ctx) throw new Error('useVyapari must be used inside VyapariProvider')
  return ctx
}
