const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function requestJson(url, options = {}) {
  const resp = await fetch(url, options)
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    const message = data?.error?.message || data?.error || `Request failed (${resp.status})`
    const err = new Error(message)
    err.status = resp.status
    err.code = data?.error?.code
    err.payload = data
    throw err
  }
  return data
}

export const api = {
  health: () => requestJson('/api/health'),
  languages: () => requestJson('/api/languages'),

  voiceTurn: ({ audioBlob, filename = 'speech.webm', mode, sessionId, userId, inputLanguage, replyLanguage }) => {
    const form = new FormData()
    form.append('audio', audioBlob, filename)
    form.append('mode', mode)
    form.append('session_id', sessionId)
    form.append('user_id', userId)
    form.append('input_language', inputLanguage)
    form.append('reply_language', replyLanguage)
    return requestJson('/api/agent/voice-turn', { method: 'POST', body: form })
  },

  dashboardOverview: () => requestJson('/api/dashboard/overview'),
  dashboardInventory: () => requestJson('/api/dashboard/inventory'),
  dashboardCredits: () => requestJson('/api/dashboard/credits'),
  dashboardTransactions: () => requestJson('/api/dashboard/transactions'),

  listConnectors: (userId) => requestJson(`/api/connectors?user_id=${encodeURIComponent(userId)}`),
  connectConnector: (slug, userId) =>
    requestJson(`/api/connectors/${encodeURIComponent(slug)}/connect`, {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ user_id: userId }),
    }),
  disconnectConnector: (slug, userId) =>
    requestJson(`/api/connectors/${encodeURIComponent(slug)}/disconnect`, {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ user_id: userId }),
    }),
  executeConnector: (slug, userId, action, params) =>
    requestJson(`/api/connectors/${encodeURIComponent(slug)}/execute`, {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ user_id: userId, action, params }),
    }),
}
