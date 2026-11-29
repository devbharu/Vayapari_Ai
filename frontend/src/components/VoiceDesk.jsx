import {
  AudioWaveform,
  FileText,
  Languages,
  Loader2,
  Mic,
  Plug,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useVyapari } from '../context/VyapariContext'

const EXAMPLES = [
  { label: 'Record Sale', text: '"Sold 5 kg rice to Ramesh on credit at 60 rupees"' },
  { label: 'Check Stock', text: '"How much toor dal and sugar is left?"' },
  { label: 'Log Expense', text: '"Paid 450 rupees electricity bill today"' },
  { label: 'Gmail / Sheets', text: '"Email today sales summary to supplier"' },
]

function formatDuration(sec) {
  const m = String(Math.floor(sec / 60)).padStart(2, '0')
  const s = String(sec % 60).padStart(2, '0')
  return `${m}:${s}`
}

export function VoiceDesk() {
  const {
    mode,
    setMode,
    inputLanguage,
    setInputLanguage,
    replyLanguage,
    setReplyLanguage,
    languages,
    languageMap,
    turns,
    selectedArtifact,
    setSelectedArtifact,
    voicePhase,
    playingTurnId,
    elapsedSeconds,
    audioLevel,
    error,
    setError,
    toggleRecording,
    playAudioClip,
    stopAudio,
    clearConversation,
    connectApp,
  } = useVyapari()

  const feedEndRef = useRef(null)
  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns.length])

  const isListening = voicePhase === 'listening'
  const isProcessing = voicePhase === 'processing'
  const isSpeaking = voicePhase === 'speaking'

  const statusPrimary = isListening
    ? `Listening (${formatDuration(elapsedSeconds)})`
    : isProcessing
      ? 'Understanding & updating ledger...'
      : isSpeaking
        ? 'Speaking reply...'
        : 'Tap microphone to speak'

  const statusSub =
    mode === 'dictation'
      ? 'Dictation mode: logs silently with brief confirmation'
      : 'AI Assistant mode: conversational voice reply'

  return (
    <section className="voice-desk" aria-label="Voice assistant">
      <header className="desk-topbar">
        <div className="desk-title-group">
          <h1>Voice Shop Assistant</h1>
          <p>Speak naturally in Hindi, Kannada, Tamil, Telugu, or any supported language</p>
        </div>

        <div className="desk-controls">
          <div className="segmented" role="group" aria-label="Assistant mode">
            <button
              type="button"
              className={mode === 'assistant' ? 'active' : ''}
              onClick={() => setMode('assistant')}
            >
              <Volume2 size={14} />
              <span>AI Mode</span>
            </button>
            <button
              type="button"
              className={mode === 'dictation' ? 'active' : ''}
              onClick={() => setMode('dictation')}
            >
              <FileText size={14} />
              <span>Dictation</span>
            </button>
          </div>

          {turns.length > 0 && (
            <button type="button" className="btn-ghost" onClick={clearConversation} title="Clear session">
              <Trash2 size={14} />
              <span>New Session</span>
            </button>
          )}
        </div>
      </header>

      <div className="lang-bar">
        <div className="lang-select-wrap">
          <label htmlFor="input-lang">
            <Mic size={14} />
            <span>I Speak</span>
          </label>
          <select
            id="input-lang"
            className="select-field"
            value={inputLanguage}
            onChange={(e) => setInputLanguage(e.target.value)}
          >
            <option value="auto">Auto-Detect (Sarvam)</option>
            {languages.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.name} ({lang.native_name})
              </option>
            ))}
          </select>
        </div>

        <div className="lang-select-wrap">
          <label htmlFor="reply-lang">
            <Languages size={14} />
            <span>AI Replies In</span>
          </label>
          <select
            id="reply-lang"
            className="select-field"
            value={replyLanguage}
            onChange={(e) => setReplyLanguage(e.target.value)}
          >
            <option value="same">Same as I Spoke</option>
            {languages.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.name} ({lang.native_name})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="conversation-feed">
        {turns.length === 0 ? (
          <div className="empty-voice-state">
            <div className="empty-icon-box">
              <AudioWaveform size={24} />
            </div>
            <h2>Speak to manage your shop</h2>
            <p>
              No typing or menus needed while attending customers. Record sales, track udhaar,
              check stock, or sync reports to Gmail and Google Sheets using your voice.
            </p>
            <div className="spoken-examples">
              {EXAMPLES.map((ex) => (
                <div key={ex.label} className="spoken-example-card">
                  <strong>{ex.label}</strong>
                  <span>{ex.text}</span>
                </div>
              ))}
            </div>
          </div>
        ) : (
          turns.map((turn) => {
            const detectedName = languageMap[turn.detectedLanguage]?.name || turn.detectedLanguage
            return (
              <article key={turn.id} className="turn-card">
                <div className="turn-header">
                  <div className="turn-badges">
                    <span className="badge lang">{detectedName}</span>
                    <span className={`badge ${turn.ok ? turn.kind : 'error'}`}>
                      {turn.ok ? turn.kind.toUpperCase() : 'ERROR'}
                    </span>
                    <span className="badge">{turn.mode}</span>
                  </div>
                  <span>{turn.timestamp}</span>
                </div>

                <div className="turn-spoken">{turn.transcript}</div>
                <div className="turn-reply">{turn.replyText}</div>

                <div className="turn-actions">
                  {turn.audio && (
                    <button
                      type="button"
                      className="btn-ghost"
                      onClick={() =>
                        playingTurnId === turn.id
                          ? stopAudio()
                          : playAudioClip(turn.id, turn.audio, turn.audioMime)
                      }
                    >
                      {playingTurnId === turn.id ? <VolumeX size={14} /> : <Volume2 size={14} />}
                      <span>{playingTurnId === turn.id ? 'Stop Audio' : 'Play Reply'}</span>
                    </button>
                  )}

                  {turn.artifacts.map((art, idx) => {
                    const isSelected =
                      selectedArtifact?.turnId === turn.id && selectedArtifact?.index === idx
                    return (
                      <button
                        key={`${turn.id}-art-${idx}`}
                        type="button"
                        className={`artifact-chip ${isSelected ? 'selected' : ''}`}
                        onClick={() =>
                          setSelectedArtifact({ turnId: turn.id, index: idx, artifact: art, sql: turn.sql })
                        }
                      >
                        <span>{art.title || art.type}</span>
                      </button>
                    )
                  })}

                  {turn.artifacts.some((a) => a.type === 'connect_prompt' && a.auth_url) &&
                    turn.artifacts
                      .filter((a) => a.type === 'connect_prompt' && a.auth_url)
                      .map((a, i) => (
                        <button
                          key={`conn-${i}`}
                          type="button"
                          className="btn-primary"
                          onClick={() => connectApp(a.connector)}
                        >
                          <Plug size={14} />
                          <span>Connect {a.name}</span>
                        </button>
                      ))}
                </div>
              </article>
            )
          })
        )}
        <div ref={feedEndRef} />
      </div>

      {/* Strictly voice-only bottom dock: NO text input box */}
      <div className="voice-dock">
        {error && (
          <div className="error-banner" role="alert">
            <span>{error}</span>
            <button type="button" className="btn-ghost" onClick={() => setError(null)} aria-label="Dismiss error">
              <X size={13} />
            </button>
          </div>
        )}

        <div className="mic-stage">
          <button
            type="button"
            className={`mic-button ${isListening ? 'listening' : ''} ${isProcessing ? 'processing' : ''}`}
            onClick={toggleRecording}
            disabled={isProcessing}
            aria-label={isListening ? 'Stop recording and send' : 'Start voice recording'}
          >
            {isProcessing ? (
              <Loader2 size={26} className="spin" />
            ) : isListening ? (
              <Square size={22} fill="currentColor" />
            ) : (
              <Mic size={26} />
            )}
          </button>

          <div className="mic-status-text">
            <span className="mic-status-primary">{statusPrimary}</span>
            <span className="mic-status-sub">{statusSub}</span>
          </div>

          <div className="level-meter" aria-hidden="true">
            {[0.35, 0.7, 1, 0.8, 0.45].map((scale, i) => (
              <span
                key={i}
                className="level-bar"
                style={{
                  height: isListening ? `${Math.max(5, Math.round(24 * audioLevel * scale))}px` : '4px',
                  opacity: isListening ? 1 : 0.3,
                }}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
