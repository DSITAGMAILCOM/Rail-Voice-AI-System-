const API_ROOT = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');
const API_BASE = `${API_ROOT}/api/v1`;

async function request(path, { method = 'GET', token, body, isFormData = false } = {}) {
  const headers = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;
  if (!isFormData && body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: isFormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) return null;

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  signup: (payload) => request('/auth/signup', { method: 'POST', body: payload }),
  login: (payload) => request('/auth/login', { method: 'POST', body: payload }),
  me: (token) => request('/auth/me', { token }),

  listPassengers: (token) => request('/passengers', { token }),
  addPassenger: (token, payload) => request('/passengers', { method: 'POST', token, body: payload }),
  deletePassenger: (token, id) => request(`/passengers/${id}`, { method: 'DELETE', token }),

  nearestStation: (token, payload) =>
    request('/location/nearest-station', { method: 'POST', token, body: payload }),
  listStations: (q = '') =>
    request(`/stations${q ? `?q=${encodeURIComponent(q)}` : ''}`),

  getStaticPrompt: (lang, kind = 'intent_gate') =>
    request(`/voice/static-prompts?lang=${encodeURIComponent(lang)}&kind=${encodeURIComponent(kind)}`),
  startVoiceSession: (token, payload) =>
    request('/voice/session/start', { method: 'POST', token, body: payload }),
  sendVoiceTurn: (token, { sessionId, audioBlob, textOverride, language }) => {
    const form = new FormData();
    form.append('session_id', sessionId);
    if (audioBlob) {
      form.append('audio', audioBlob, 'voice.webm');
    }
    if (textOverride) {
      form.append('text_override', textOverride);
    }
    if (language) {
      form.append('language', language);
    }
    return request('/voice/turn', { method: 'POST', token, body: form, isFormData: true });
  },

  searchTrains: (token, { from, to, date, timeSlot }) => {
    const params = new URLSearchParams({ from, to, date });
    if (timeSlot) params.set('time_slot', timeSlot);
    return request(`/trains/search?${params.toString()}`, { token });
  },
  checkAvailability: (token, { trainNo, from, to, date, coach }) => {
    const params = new URLSearchParams({ train_no: trainNo, from, to, date, coach });
    return request(`/trains/availability?${params.toString()}`, { token });
  },

  initiateBooking: (token, payload) =>
    request('/bookings/initiate', { method: 'POST', token, body: payload }),
  verifyPayment: (token, payload) =>
    request('/payments/verify', { method: 'POST', token, body: payload }),
  myTickets: (token) => request('/bookings/my-tickets', { token }),
  cancelTicket: (token, pnr) =>
    request(`/bookings/${encodeURIComponent(pnr)}/cancel`, { method: 'POST', token }),

  assistantChat: (token, payload) =>
    request('/assistant/chat', { method: 'POST', token, body: payload }),
  assistantVoice: (token, { audioBlob, sessionId, language }) => {
    const form = new FormData();
    form.append('audio', audioBlob, 'voice.webm');
    if (sessionId) form.append('session_id', sessionId);
    if (language) form.append('language', language);
    return request('/assistant/voice', { method: 'POST', token, body: form, isFormData: true });
  },
};
