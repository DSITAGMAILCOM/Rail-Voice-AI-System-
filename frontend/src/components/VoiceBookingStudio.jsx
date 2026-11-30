import { useCallback, useEffect, useRef, useState } from 'react';
import {
  MapPin,
  Volume2,
  Send,
  RotateCcw,
  AlertTriangle,
  TrainFront,
  Clock,
  CheckCircle2,
  UserCheck,
  Navigation,
  Sparkles,
  PhoneCall,
  MicOff,
  Mic,
} from 'lucide-react';
import { api } from '../lib/api';
import { COACH_CLASSES, LANGUAGES, TIME_SLOTS, UI_COPY } from '../lib/i18n';
import { cacheStaticAudio, getCachedAudio } from '../lib/offlineDb';
import {
  BargeInWatcher,
  VoiceActivityRecorder,
  playBase64Audio,
  prewarmMicStream,
  speakWithBrowserFallback,
  stopAllAiAudio,
} from '../lib/audioRecorder';

const STEPS = [
  { id: 'INTENT_GATE', label: 'Start' },
  { id: 'DESTINATION', label: 'Details' },
  { id: 'TIME_SLOT', label: 'Time Slot' },
  { id: 'TRAIN', label: 'Train' },
  { id: 'COACH', label: 'Coach' },
  { id: 'PAYMENT', label: 'UPI Pay' },
];

const INTENT_GREETING_FALLBACK = {
  en: 'Do you want to book a ticket, or do you want to see your ticket?',
  hi: 'क्या आप टिकट बुक करना चाहते हैं, या अपना टिकट देखना चाहते हैं?',
  pa: 'ਕੀ ਤੁਸੀਂ ਟਿਕਟ ਬੁੱਕ ਕਰਨਾ ਚਾਹੁੰਦੇ ਹੋ, ਜਾਂ ਆਪਣੀ ਟਿਕਟ ਦੇਖਣਾ ਚਾਹੁੰਦੇ ਹੋ?',
  mr: 'तुम्हाला तिकीट बुक करायचे आहे का, की तुमचे तिकीट पहायचे आहे?',
  ta: 'நீங்கள் டிக்கெட் முன்பதிவு செய்ய விரும்புகிறீர்களா, அல்லது உங்கள் டிக்கெட்டை பார்க்க விரும்புகிறீர்களா?',
  bn: 'আপনি কি টিকিট বুক করতে চান, নাকি আপনার টিকিট দেখতে চান?',
};

const GPS_PRESETS = [
  { label: 'Phagwara (LPU)', lat: 31.2536, lng: 75.7037 },
  { label: 'New Delhi', lat: 28.6429, lng: 77.2191 },
  { label: 'Mumbai CST', lat: 18.9398, lng: 72.8355 },
  { label: 'Varanasi', lat: 25.327, lng: 82.9866 },
];

const BAR_WEIGHTS = [
  0.32, 0.5, 0.72, 0.9, 0.65, 1, 0.85, 0.55, 0.88, 0.75, 0.48, 0.82, 0.95, 0.68, 0.45, 0.35, 0.6,
  0.85, 0.5, 0.32,
];

export default function VoiceBookingStudio({
  token,
  user,
  language,
  passengers,
  onOpenUpiModal,
  onRedirectToTickets,
}) {
  const copy = UI_COPY[language] || UI_COPY.hi;
  const langMeta = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];

  const [nearest, setNearest] = useState(null);
  const [detectingGps, setDetectingGps] = useState(true);
  const [sessionId, setSessionId] = useState(null);
  const [currentStep, setCurrentStep] = useState('INTENT_GATE');
  const [stateData, setStateData] = useState({});
  const [candidateTrains, setCandidateTrains] = useState([]);
  const [availability, setAvailability] = useState(null);
  const [bookingSummary, setBookingSummary] = useState(null);
  const [selectedPassengerId, setSelectedPassengerId] = useState(
    passengers.find((p) => p.is_self)?.id || passengers[0]?.id || null
  );

  const [messages, setMessages] = useState([]);
  const [lastAudioB64, setLastAudioB64] = useState(null);
  const [textInput, setTextInput] = useState('');
  const [voiceStatus, setVoiceStatus] = useState('connecting'); // connecting | speaking | listening | hearing | thinking | muted | needs_mic
  const [micMuted, setMicMuted] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const [error, setError] = useState('');
  const [staticPromptLatency, setStaticPromptLatency] = useState(null);

  const recorderRef = useRef(null);
  const bargeInRef = useRef(null);
  const micMutedRef = useRef(micMuted);
  const submitVoiceTurnRef = useRef(null);
  const stepRef = useRef(currentStep);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    micMutedRef.current = micMuted;
  }, [micMuted]);

  useEffect(() => {
    stepRef.current = currentStep;
  }, [currentStep]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    return () => {
      bargeInRef.current?.stop();
      recorderRef.current?.stop().catch(() => { });
      stopAllAiAudio();
    };
  }, []);

  useEffect(() => {
    if (passengers.length === 0) {
      if (selectedPassengerId !== null) setSelectedPassengerId(null);
      return;
    }
    const isValid = passengers.some((p) => p.id === selectedPassengerId);
    if (!isValid) {
      setSelectedPassengerId(passengers.find((p) => p.is_self)?.id || passengers[0].id);
    }
  }, [passengers, selectedPassengerId]);

  const startListening = useCallback(async ({ startHot = false } = {}) => {
    if (micMutedRef.current) {
      setVoiceStatus('muted');
      return;
    }
    if (recorderRef.current && !recorderRef.current.stopped) return;
    setError('');
    try {
      const rec = new VoiceActivityRecorder({
        patientMode: true,
        startHot,
        onLevel: (lvl) => setAudioLevel(lvl),
        onSpeechStart: () => setVoiceStatus('hearing'),
        onAutoStop: async (blob) => {
          setAudioLevel(0);
          if (blob && blob.size > 600) {
            await submitVoiceTurnRef.current?.({ audioBlob: blob });
          } else if (!micMutedRef.current && stepRef.current !== 'VIEW_TICKETS') {
            await startListening();
          }
        },
      });
      recorderRef.current = rec;
      await rec.start();
      setVoiceStatus(startHot ? 'hearing' : 'listening');
    } catch {
      setVoiceStatus('needs_mic');
    }
  }, []);

  const playAssistantAudio = useCallback(
    async (b64, textFallback, { autoListenAfter = true } = {}) => {
      bargeInRef.current?.stop();
      if (recorderRef.current && !recorderRef.current.stopped) {
        await recorderRef.current.stop().catch(() => { });
      }

      setVoiceStatus('speaking');
      let wasInterrupted = false;

      // Start full-duplex barge-in watcher so user can interrupt AI naturally at any moment
      if (!micMutedRef.current && autoListenAfter) {
        const watcher = new BargeInWatcher({
          onInterrupt: () => {
            wasInterrupted = true;
            startListening({ startHot: true });
          },
        });
        bargeInRef.current = watcher;
        watcher.start();
      }

      if (b64) {
        setLastAudioB64(b64);
        const res = await playBase64Audio(b64, 'audio/mpeg');
        if (res.blocked) {
          // Never degrade to robotic OS speechSynthesis when Chrome merely needs one gesture to unlock HD Neural Audio!
          bargeInRef.current?.stop();
          setVoiceStatus('needs_mic');
          return;
        }
      } else {
        await speakWithBrowserFallback(textFallback, langMeta.speechLang);
      }

      bargeInRef.current?.stop();
      if (wasInterrupted) return;

      if (autoListenAfter && !micMutedRef.current && stepRef.current !== 'VIEW_TICKETS') {
        await startListening();
      } else if (micMutedRef.current) {
        setVoiceStatus('muted');
      }
    },
    [langMeta.speechLang, startListening]
  );

  const initSessionForOrigin = useCallback(
    async (originCode) => {
      try {
        const cacheKey = `static_intent_gate_${language}`;
        const localGreeting =
          INTENT_GREETING_FALLBACK[language] || INTENT_GREETING_FALLBACK.hi;
        const t0 = performance.now();
        const cached = await getCachedAudio(cacheKey);
        if (cached?.audio_base64) {
          setStaticPromptLatency(Math.round(performance.now() - t0));
          setMessages([{ role: 'assistant', text: cached.text || localGreeting }]);
          playAssistantAudio(cached.audio_base64, cached.text || localGreeting);
        }

        const sess = await api.startVoiceSession(token, {
          origin_code: originCode,
          language,
        });
        setSessionId(sess.session_id);
        setCurrentStep(sess.current_step);
        setStateData(sess.state_data);
        setCandidateTrains([]);
        setAvailability(null);
        setBookingSummary(null);
        setMessages([{ role: 'assistant', text: sess.reply_text }]);

        if (!cached?.audio_base64) {
          if (sess.audio_base64) {
            cacheStaticAudio(cacheKey, {
              text: sess.reply_text,
              audio_base64: sess.audio_base64,
              audio_mime: sess.audio_mime || 'audio/mpeg',
            }).catch(() => { });
            await playAssistantAudio(sess.audio_base64, sess.reply_text);
          } else {
            await playAssistantAudio(null, sess.reply_text);
          }
        }
      } catch (err) {
        setError(err.message);
      }
    },
    [language, playAssistantAudio, token]
  );

  const resolveGpsLocation = useCallback(
    async (lat, lng) => {
      setDetectingGps(true);
      setError('');
      try {
        const res = await api.nearestStation(token, { lat, lng, language });
        setNearest(res);
        await initSessionForOrigin(res.code);
      } catch (err) {
        setError(err.message);
      } finally {
        setDetectingGps(false);
      }
    },
    [initSessionForOrigin, language, token]
  );

  useEffect(() => {
    let mounted = true;
    if ('geolocation' in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          if (mounted) resolveGpsLocation(pos.coords.latitude, pos.coords.longitude);
        },
        () => {
          if (mounted) resolveGpsLocation(31.2536, 75.7037);
        },
        { timeout: 3500 }
      );
    } else {
      resolveGpsLocation(31.2536, 75.7037);
    }
    return () => {
      mounted = false;
    };
  }, [resolveGpsLocation]);

  const handleTriggerPayment = useCallback(
    async (summaryOverride = null) => {
      const summary = summaryOverride || bookingSummary;
      if (!summary) return;
      setError('');
      const resolvedPassengerId = passengers.some((p) => p.id === selectedPassengerId)
        ? selectedPassengerId
        : passengers.find((p) => p.is_self)?.id || passengers[0]?.id || null;
      const basePayload = {
        train_number: summary.train_number,
        train_name: summary.train_name,
        origin_code: summary.origin_code || stateData.origin_code,
        destination_code: summary.destination_code || stateData.dest_code,
        travel_date: summary.travel_date || stateData.travel_date,
        coach_class: summary.coach_class || stateData.coach,
        passenger_id: resolvedPassengerId,
        session_id: sessionId,
      };
      try {
        let order;
        try {
          order = await api.initiateBooking(token, basePayload);
        } catch (err) {
          if (
            basePayload.passenger_id != null &&
            /profile not found/i.test(err?.message || '')
          ) {
            order = await api.initiateBooking(token, { ...basePayload, passenger_id: null });
          } else {
            throw err;
          }
        }
        onOpenUpiModal(order);
      } catch (err) {
        setError(err.message);
      }
    },
    [bookingSummary, onOpenUpiModal, passengers, selectedPassengerId, sessionId, stateData, token]
  );

  const submitVoiceTurn = useCallback(
    async ({ audioBlob = null, textOverride = null }) => {
      if (!sessionId) return;
      setError('');
      setVoiceStatus('thinking');
      if (textOverride) {
        setMessages((prev) => [...prev, { role: 'user', text: textOverride }]);
      }
      try {
        const res = await api.sendVoiceTurn(token, {
          sessionId,
          audioBlob,
          textOverride,
          language,
        });

        if (!textOverride && !res.transcript?.trim()) {
          if (!micMutedRef.current) await startListening();
          else setVoiceStatus('muted');
          return;
        }

        if (!textOverride && res.transcript) {
          setMessages((prev) => [...prev, { role: 'user', text: res.transcript }]);
        }
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: res.reply_text,
            trains: res.trains || [],
            route: res.trains?.length
              ? {
                  from: res.state_data?.origin_code,
                  to: res.state_data?.dest_code,
                }
              : null,
            bookingSummary: res.booking_summary || null,
          },
        ]);

        setCurrentStep(res.current_step);
        setStateData(res.state_data || {});
        if (res.trains?.length) setCandidateTrains(res.trains);
        if (res.availability) setAvailability(res.availability);
        if (res.booking_summary) setBookingSummary(res.booking_summary);

        const suppressAutoListen =
          res.action_required === 'REDIRECT_TO_TICKETS' ||
          res.action_required === 'INITIATE_UPI_PAYMENT';

        await playAssistantAudio(res.audio_base64, res.reply_text, {
          autoListenAfter: !suppressAutoListen,
        });

        if (res.action_required === 'REDIRECT_TO_TICKETS') {
          onRedirectToTickets?.();
          return;
        }
        if (res.action_required === 'INITIATE_UPI_PAYMENT') {
          await handleTriggerPayment(res.booking_summary);
        }
      } catch (err) {
        setError(err.message || 'Voice processing error');
        if (!micMutedRef.current) await startListening();
        else setVoiceStatus('muted');
      }
    },
    [handleTriggerPayment, language, onRedirectToTickets, playAssistantAudio, sessionId, startListening, token]
  );

  useEffect(() => {
    submitVoiceTurnRef.current = submitVoiceTurn;
  }, [submitVoiceTurn]);

  const handleToggleMute = async () => {
    if (!micMuted) {
      setMicMuted(true);
      bargeInRef.current?.stop();
      await recorderRef.current?.stop().catch(() => { });
      setVoiceStatus('muted');
    } else {
      setMicMuted(false);
      await prewarmMicStream().catch(() => { });
      await startListening();
    }
  };

  const handleEnableMicOnce = async () => {
    try {
      await prewarmMicStream();
      setMicMuted(false);
      if (lastAudioB64 && messages.length <= 2) {
        await playAssistantAudio(lastAudioB64, messages[messages.length - 1]?.text);
      } else {
        await startListening();
      }
    } catch {
      setError('Please allow microphone permission in your browser address bar for hands-free dialogue.');
    }
  };

  const handleTextSubmit = async (e) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    const txt = textInput.trim();
    setTextInput('');
    await submitVoiceTurn({ textOverride: txt });
  };

  const stepIdx = STEPS.findIndex((s) => s.id === currentStep);

  return (
    <div className="space-y-5">
      {/* GPS Origin Card */}
      <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-4 sm:p-5 flex flex-wrap items-center justify-between gap-3 shadow-lg">
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-amber-400/20 to-orange-500/20 border border-amber-400/40 flex items-center justify-center text-amber-400 shrink-0">
            <MapPin className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-amber-400">
                {copy.nearestStation}
              </span>
              {staticPromptLatency !== null && (
                <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-400/30 text-emerald-300 text-[10px] font-bold">
                  0ms Cache ({staticPromptLatency}ms)
                </span>
              )}
            </div>
            {detectingGps ? (
              <p className="text-sm font-semibold text-slate-300">{copy.detectingGps}</p>
            ) : nearest ? (
              <p className="text-base font-extrabold text-white">
                {nearest.name} ({nearest.code}) ·{' '}
                <span className="text-amber-300">{nearest.distance_km} km</span>
                {nearest.area_name ? ` · ${nearest.area_name}` : ''}
              </p>
            ) : (
              <p className="text-sm text-slate-400">Detecting station...</p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-slate-400 mr-1 flex items-center gap-1">
            <Navigation className="w-3 h-3" /> GPS:
          </span>
          {GPS_PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => resolveGpsLocation(p.lat, p.lng)}
              className="px-2.5 py-1 rounded-xl bg-slate-950/70 hover:bg-slate-800 border border-white/10 text-[11px] font-semibold text-slate-300 cursor-pointer transition"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Stepper Bar */}
      <div className="bg-slate-900/70 backdrop-blur-xl border border-white/10 rounded-2xl p-2.5 flex items-center justify-between gap-1 overflow-x-auto">
        {STEPS.map((st, idx) => {
          const isDone = idx < stepIdx;
          const isActive = st.id === currentStep;
          return (
            <div
              key={st.id}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap transition ${isActive
                ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 shadow'
                : isDone
                  ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                  : 'text-slate-400'
                }`}
            >
              {isDone ? <CheckCircle2 className="w-3.5 h-3.5" /> : <span>{idx + 1}.</span>}
              <span>{st.label}</span>
            </div>
          );
        })}
      </div>

      {/* Pure 1-to-1 Full-Duplex Voice Conversation Stage (NO Tap-to-Speak button!) */}
      <div
        className={`relative overflow-hidden bg-slate-900/80 backdrop-blur-2xl rounded-3xl p-5 sm:p-6 space-y-5 shadow-2xl border transition-colors duration-500 ${voiceStatus === 'hearing'
          ? 'border-emerald-400/60 shadow-emerald-500/10'
          : voiceStatus === 'listening'
            ? 'border-cyan-400/40 shadow-cyan-500/10'
            : voiceStatus === 'speaking'
              ? 'border-amber-400/50 shadow-amber-500/10'
              : 'border-white/10'
          }`}
      >
        {/* Top Live Call Strip */}
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-white/10">
          <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-300">
              <PhoneCall className="w-3.5 h-3.5 animate-pulse" />
              1-on-1 Live Voice
            </span>
            <span className="px-3 py-1.5 rounded-xl bg-slate-950/80 border border-white/10 text-white">
              From: <span className="text-amber-400">{stateData.origin_code || nearest?.code || '---'}</span>
            </span>
            <span className="text-slate-500">→</span>
            <span className="px-3 py-1.5 rounded-xl bg-slate-950/80 border border-white/10 text-white">
              To: <span className="text-amber-400">{stateData.dest_code || '???'}</span>
            </span>
            {stateData.time_slot && (
              <span className="px-3 py-1.5 rounded-xl bg-sky-500/15 border border-sky-400/30 text-sky-300">
                {stateData.time_slot}
              </span>
            )}
            {stateData.train_no && (
              <span className="px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-300">
                Train {stateData.train_no}
              </span>
            )}
            {stateData.coach && (
              <span className="px-3 py-1.5 rounded-xl bg-purple-500/15 border border-purple-400/30 text-purple-300">
                Coach {stateData.coach}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleToggleMute}
              className={`px-3 py-1.5 rounded-xl border text-xs font-bold flex items-center gap-1.5 cursor-pointer transition ${micMuted
                ? 'bg-rose-500/20 border-rose-400/50 text-rose-300'
                : 'bg-slate-800/80 border-white/10 text-slate-200 hover:border-white/25'
                }`}
            >
              {micMuted ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5 text-emerald-400" />}
              {micMuted ? 'Mic Muted' : 'Mic Live'}
            </button>

            <button
              type="button"
              onClick={() => initSessionForOrigin(nearest?.code || stateData.origin_code || 'PGW')}
              className="px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-700 border border-white/10 text-slate-300 text-xs font-bold flex items-center gap-1.5 cursor-pointer transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              New Call
            </button>
          </div>
        </div>

        {/* Non-clickable Ambient AI Presence Visualizer (Zero Tap-to-Speak!) */}
        <div className="flex flex-col items-center text-center py-4 space-y-4">
          <div className="relative flex items-center justify-center w-28 h-28">
            {(voiceStatus === 'listening' || voiceStatus === 'hearing' || voiceStatus === 'speaking') && (
              <span
                className={`absolute inset-0 rounded-full animate-pulse-ring ${voiceStatus === 'hearing'
                  ? 'bg-emerald-400/35'
                  : voiceStatus === 'speaking'
                    ? 'bg-amber-400/30'
                    : 'bg-cyan-400/25'
                  }`}
                style={{ transform: `scale(${1 + audioLevel * 0.45})` }}
              />
            )}
            <div
              className={`relative z-10 w-24 h-24 rounded-full flex items-center justify-center shadow-2xl transition-all duration-300 ${voiceStatus === 'hearing'
                ? 'bg-gradient-to-br from-emerald-400 to-teal-500 text-slate-950 ring-4 ring-emerald-400/40'
                : voiceStatus === 'listening'
                  ? 'bg-gradient-to-br from-cyan-400 to-sky-500 text-slate-950 ring-4 ring-cyan-400/30'
                  : voiceStatus === 'thinking'
                    ? 'bg-gradient-to-br from-indigo-400 to-sky-500 text-slate-950 animate-pulse'
                    : voiceStatus === 'speaking'
                      ? 'bg-gradient-to-br from-amber-300 to-orange-400 text-slate-950 ring-4 ring-amber-400/30'
                      : 'bg-slate-800 text-slate-300 ring-2 ring-white/15'
                }`}
            >
              <TrainFront className="w-10 h-10" />
            </div>
          </div>

          {/* 20-Bar Full-Duplex Waveform */}
          <div className="flex items-center justify-center gap-1 h-9">
            {BAR_WEIGHTS.map((w, idx) => {
              const heightPct =
                voiceStatus === 'hearing'
                  ? Math.max(22, Math.min(100, Math.round(audioLevel * 130 * w)))
                  : voiceStatus === 'listening'
                    ? Math.max(16, Math.min(55, Math.round((0.18 + audioLevel * 0.8) * 100 * w)))
                    : voiceStatus === 'speaking'
                      ? Math.round(w * 95)
                      : 16;
              return (
                <span
                  key={idx}
                  style={{
                    height: `${heightPct}%`,
                    animationDelay: `${idx * 55}ms`,
                  }}
                  className={`w-1.5 rounded-full transition-all duration-100 ${voiceStatus === 'hearing'
                    ? 'bg-emerald-400'
                    : voiceStatus === 'listening'
                      ? 'bg-cyan-400/75'
                      : voiceStatus === 'speaking'
                        ? 'bg-amber-400 animate-speak-wave'
                        : voiceStatus === 'thinking'
                          ? 'bg-sky-400 animate-pulse'
                          : 'bg-slate-700'
                    }`}
                />
              );
            })}
          </div>

          <div className="space-y-1.5 max-w-lg">
            <p className="text-base sm:text-lg font-extrabold text-white">
              {voiceStatus === 'speaking'
                ? 'AI is speaking — interrupt or reply naturally anytime'
                : voiceStatus === 'hearing'
                  ? 'Hearing you... keep speaking'
                  : voiceStatus === 'listening'
                    ? 'Listening continuously — just speak whenever you are ready'
                    : voiceStatus === 'thinking'
                      ? 'Understanding your voice & responding...'
                      : voiceStatus === 'muted'
                        ? 'Microphone is muted — unmute to continue talking'
                        : voiceStatus === 'needs_mic'
                          ? 'Browser needs one-time mic access to start the 1-on-1 call'
                          : 'Connecting live 1-on-1 voice call...'}
            </p>
            <p className="text-xs text-slate-400">
              No tap-to-speak needed · Natural full-duplex conversation in {langMeta.label} ({langMeta.english}) or any Indian language.
            </p>
            {voiceStatus === 'needs_mic' && (
              <button
                type="button"
                onClick={handleEnableMicOnce}
                className="mt-2 px-5 py-2.5 rounded-2xl bg-gradient-to-r from-emerald-400 to-teal-400 text-slate-950 font-black text-xs cursor-pointer shadow-lg shadow-emerald-500/20"
              >
                Allow Mic &amp; Connect Call
              </button>
            )}
          </div>
        </div>

        {/* Conversation Transcript Bubbles */}
        <div className="bg-slate-950/75 border border-white/10 rounded-2xl p-4 space-y-3 max-h-[26rem] overflow-y-auto">
          {messages.map((m, idx) => {
            const hasTrains = Array.isArray(m.trains) && m.trains.length > 0;
            return (
              <div
                key={idx}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`${
                    hasTrains ? 'w-full sm:max-w-[96%]' : 'max-w-[85%]'
                  } rounded-2xl px-4 py-2.5 text-sm leading-relaxed shadow-sm ${
                    m.role === 'user'
                      ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 font-bold'
                      : 'bg-slate-900/90 border border-white/10 text-slate-100'
                  }`}
                >
                  <p>{m.text}</p>

                  {hasTrains && (
                    <div className="mt-3 overflow-x-auto rounded-xl border border-white/10 bg-slate-950/85">
                      <table className="w-full text-left border-collapse text-xs">
                        <thead>
                          <tr className="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[10px]">
                            <th className="py-2 px-2.5">#</th>
                            <th className="py-2 px-2.5">Train No.</th>
                            <th className="py-2 px-2.5">Train Name</th>
                            <th className="py-2 px-2.5">Dep → Arr</th>
                            <th className="py-2 px-2.5">Duration</th>
                            <th className="py-2 px-2.5">Classes &amp; Fare</th>
                            <th className="py-2 px-2.5 text-right">Select</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-white/5">
                          {m.trains.map((t, tIdx) => {
                            const isSelected = stateData.train_no === t.train_number;
                            return (
                              <tr
                                key={t.train_number || tIdx}
                                onClick={() => submitVoiceTurn({ textOverride: t.train_number })}
                                className={`cursor-pointer transition-colors ${
                                  isSelected ? 'bg-amber-400/15' : 'hover:bg-white/[0.04]'
                                }`}
                              >
                                <td className="py-2 px-2.5 font-mono text-slate-400">{tIdx + 1}</td>
                                <td className="py-2 px-2.5 font-mono font-bold text-amber-300 whitespace-nowrap">
                                  #{t.train_number}
                                </td>
                                <td className="py-2 px-2.5 font-semibold text-white">
                                  <div>{t.train_name}</div>
                                  <div className="text-[10px] font-mono text-slate-400">
                                    {t.origin_code || m.route?.from || 'ORG'} → {t.destination_code || m.route?.to || 'DST'}
                                  </div>
                                </td>
                                <td className="py-2 px-2.5 font-mono text-slate-200 whitespace-nowrap">
                                  {t.departure_time} → {t.arrival_time}
                                </td>
                                <td className="py-2 px-2.5 text-slate-300 whitespace-nowrap">
                                  {t.duration || '—'}
                                </td>
                                <td className="py-2 px-2.5">
                                  <div className="flex flex-wrap gap-1">
                                    {(t.classes || []).map((c) => {
                                      const fare = t.fares?.[c];
                                      return (
                                        <span
                                          key={c}
                                          className="text-[10px] font-mono bg-white/5 border border-white/10 rounded px-1.5 py-0.5 text-slate-200"
                                        >
                                          {c}
                                          {fare ? ` ₹${fare}` : ''}
                                        </span>
                                      );
                                    })}
                                  </div>
                                </td>
                                <td className="py-2 px-2.5 text-right whitespace-nowrap">
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      submitVoiceTurn({ textOverride: t.train_number });
                                    }}
                                    className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                                      isSelected
                                        ? 'bg-amber-400 text-slate-950'
                                        : 'bg-white/10 hover:bg-amber-400/20 text-amber-200 border border-amber-400/30'
                                    }`}
                                  >
                                    {isSelected ? 'Selected' : 'Choose'}
                                  </button>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          <div ref={messagesEndRef} />
        </div>

        {lastAudioB64 && (
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => playAssistantAudio(lastAudioB64, messages[messages.length - 1]?.text)}
              className="px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-700 border border-white/10 text-amber-300 text-xs font-bold flex items-center gap-1.5 cursor-pointer transition"
            >
              <Volume2 className="w-3.5 h-3.5" />
              Replay Reply
            </button>
          </div>
        )}

        {/* Text Accessibility Input */}
        <form onSubmit={handleTextSubmit} className="flex gap-2">
          <input
            type="text"
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder={copy.typeOrTapHint}
            className="flex-1 px-4 py-3 rounded-2xl bg-slate-950/80 border border-white/10 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-amber-400 transition"
          />
          <button
            type="submit"
            disabled={voiceStatus === 'thinking'}
            className="px-5 py-3 rounded-2xl bg-gradient-to-r from-amber-300 to-amber-400 hover:brightness-105 text-slate-950 font-extrabold text-sm flex items-center gap-1.5 cursor-pointer disabled:opacity-60 transition"
          >
            <Send className="w-4 h-4" />
            Send
          </button>
        </form>

        {error && (
          <div className="p-3 rounded-2xl bg-rose-950/70 border border-rose-500/60 text-rose-200 text-xs">
            {error}
          </div>
        )}
      </div>

      {/* Synchronized Visual Confirmation Cards */}
      {currentStep === 'INTENT_GATE' && (
        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 space-y-3">
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
            <Sparkles className="w-4 h-4" />
            Quick Intent Options (Or Just Speak)
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => submitVoiceTurn({ textOverride: 'I want to book the ticket.' })}
              className="p-4 rounded-2xl bg-gradient-to-r from-amber-300 to-amber-400 hover:brightness-105 text-slate-950 font-black text-left transition cursor-pointer shadow-lg shadow-amber-500/15"
            >
              <p className="text-base">Book My Tickets</p>
              <p className="text-xs font-semibold opacity-80 mt-0.5">
                Uses your saved profile automatically — no name re-entry
              </p>
            </button>
            <button
              type="button"
              onClick={() => submitVoiceTurn({ textOverride: 'View the ticket.' })}
              className="p-4 rounded-2xl bg-slate-950/75 hover:bg-slate-800 border border-white/10 hover:border-amber-400 text-white font-black text-left transition cursor-pointer"
            >
              <p className="text-base">Get / View My Tickets</p>
              <p className="text-xs font-semibold text-slate-400 mt-0.5">
                Opens your offline ticket wallet &amp; QR codes
              </p>
            </button>
          </div>
        </div>
      )}

      {currentStep === 'DESTINATION' && (
        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 space-y-3">
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
            <Sparkles className="w-4 h-4" />
            Popular Destinations (Speak or Tap)
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {[
              { label: 'New Delhi (दिल्ली)', phrase: 'New Delhi' },
              { label: 'Banaras / BSB (बनारस)', phrase: 'Banaras' },
              { label: 'Bombay / CSMT (मुंबई)', phrase: 'Bombay' },
              { label: 'Amritsar (अमृतसर)', phrase: 'Amritsar' },
            ].map((d) => (
              <button
                key={d.phrase}
                type="button"
                onClick={() => submitVoiceTurn({ textOverride: d.phrase })}
                className="p-3.5 rounded-2xl bg-slate-950/70 hover:bg-slate-800 border border-white/10 hover:border-amber-400 text-left transition cursor-pointer"
              >
                <p className="font-bold text-white text-sm">{d.label}</p>
              </button>
            ))}
          </div>
        </div>
      )}

      {currentStep === 'TIME_SLOT' && (
        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 space-y-3">
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
            <Clock className="w-4 h-4" />
            Select Preferred Departure Time Slot
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            {TIME_SLOTS.map((slot) => (
              <button
                key={slot.id}
                type="button"
                onClick={() => submitVoiceTurn({ textOverride: slot.label })}
                className="p-3.5 rounded-2xl bg-slate-950/70 hover:bg-slate-800 border border-white/10 hover:border-amber-400 text-left transition cursor-pointer"
              >
                <span className="text-xl">{slot.icon}</span>
                <p className="font-extrabold text-white text-sm mt-1">{slot.label}</p>
                <p className="text-[11px] text-amber-300">{slot.hi}</p>
                <p className="text-[11px] text-slate-400 mt-0.5">{slot.range}</p>
              </button>
            ))}
          </div>
        </div>
      )}

      {candidateTrains.length > 0 && ['TRAIN', 'COACH', 'PAYMENT'].includes(currentStep) && (
        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 space-y-3 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-bold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
              <TrainFront className="w-4 h-4" />
              Available Trains ({candidateTrains.length}) — {stateData.origin_code || ''} → {stateData.dest_code || ''}
            </p>
            <span className="text-[11px] text-slate-400">
              Speak train number/name or click a row to select
            </span>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-white/10 bg-slate-950/70">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-white/10 bg-slate-900/90 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  <th className="py-3 px-3">#</th>
                  <th className="py-3 px-3">Train No.</th>
                  <th className="py-3 px-3">Train Name</th>
                  <th className="py-3 px-3">Dep → Arr</th>
                  <th className="py-3 px-3">Duration</th>
                  <th className="py-3 px-3">Classes &amp; Starting Fare</th>
                  <th className="py-3 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {candidateTrains.map((t, idx) => {
                  const isSelected = stateData.train_no === t.train_number;
                  const fareEntries = Object.entries(t.fares || {});
                  const minFare =
                    fareEntries.length > 0
                      ? Math.min(...fareEntries.map(([, v]) => Number(v)))
                      : null;
                  return (
                    <tr
                      key={t.train_number}
                      onClick={() => submitVoiceTurn({ textOverride: t.train_number })}
                      className={`cursor-pointer transition ${
                        isSelected
                          ? 'bg-emerald-500/15 text-white'
                          : 'hover:bg-slate-800/70 text-slate-200'
                      }`}
                    >
                      <td className="py-3.5 px-3 font-black text-amber-400">{idx + 1}</td>
                      <td className="py-3.5 px-3 font-mono font-extrabold text-amber-300">
                        {t.train_number}
                      </td>
                      <td className="py-3.5 px-3 font-bold text-white">{t.train_name}</td>
                      <td className="py-3.5 px-3 font-semibold whitespace-nowrap">
                        {t.departure_time} → {t.arrival_time}
                      </td>
                      <td className="py-3.5 px-3 text-emerald-300 font-semibold whitespace-nowrap">
                        {t.duration}
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="flex flex-wrap items-center gap-1">
                          {(t.classes || []).map((cls) => (
                            <span
                              key={cls}
                              className="px-2 py-0.5 rounded-md bg-slate-900 border border-white/10 text-[11px] font-bold text-slate-200"
                            >
                              {cls}
                              {t.fares?.[cls] ? ` ₹${t.fares[cls]}` : ''}
                            </span>
                          ))}
                          {!t.classes?.length && minFare && (
                            <span className="text-xs text-slate-300">From ₹{minFare}</span>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-3 text-right">
                        <span
                          className={`inline-block px-3 py-1 rounded-xl text-xs font-extrabold ${
                            isSelected
                              ? 'bg-emerald-400 text-slate-950'
                              : 'bg-amber-400/20 border border-amber-400/40 text-amber-300'
                          }`}
                        >
                          {isSelected ? 'Selected' : 'Select'}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {currentStep === 'COACH' && (
        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 space-y-3">
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400">
            Select Reserved Coach Class (General / UTS Unavailable in v1)
          </p>
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5">
            {COACH_CLASSES.map((c) => (
              <button
                key={c.code}
                type="button"
                onClick={() => submitVoiceTurn({ textOverride: c.code })}
                className="p-3 rounded-2xl bg-slate-950/70 hover:bg-slate-800 border border-white/10 hover:border-amber-400 text-center transition cursor-pointer"
              >
                <p className="text-lg font-black text-amber-400">{c.code}</p>
                <p className="text-xs font-bold text-white">{c.name}</p>
                <p className="text-[11px] text-slate-400">{c.hi}</p>
              </button>
            ))}
          </div>
        </div>
      )}

      {currentStep === 'PAYMENT' && bookingSummary && (
        <div className="bg-slate-900/85 backdrop-blur-xl border-2 border-amber-400/70 rounded-3xl p-5 space-y-4 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-amber-400">
                Final Booking Confirmation
              </p>
              <h3 className="text-xl font-black text-white mt-0.5">
                {bookingSummary.train_number} · {bookingSummary.train_name}
              </h3>
              <p className="text-sm text-slate-300">
                {bookingSummary.origin_code} → {bookingSummary.destination_code} ·{' '}
                {bookingSummary.travel_date} · Coach {bookingSummary.coach_class}
              </p>
            </div>
            <div className="text-right">
              <p className="text-3xl font-black text-amber-400">
                ₹{Number(bookingSummary.fare_amount).toFixed(0)}
              </p>
              <span
                className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-bold ${availability?.status === 'AVAILABLE'
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : availability?.status === 'RAC'
                    ? 'bg-amber-500/20 text-amber-300'
                    : 'bg-rose-500/20 text-rose-300'
                  }`}
              >
                {bookingSummary.status_label}
              </span>
            </div>
          </div>

          {bookingSummary.warning_message && (
            <div className="p-3.5 rounded-2xl bg-amber-950/70 border border-amber-500/60 text-amber-200 text-xs flex gap-2.5">
              <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
              <span>{bookingSummary.warning_message}</span>
            </div>
          )}

          {passengers.length > 0 && (
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-slate-400 flex items-center gap-1.5">
                <UserCheck className="w-4 h-4 text-amber-400" />
                Saved Passenger (Zero Spelling Required)
              </label>
              <div className="flex flex-wrap gap-2">
                {passengers.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setSelectedPassengerId(p.id)}
                    className={`px-3.5 py-2 rounded-xl border text-xs font-bold cursor-pointer transition ${selectedPassengerId === p.id
                      ? 'bg-amber-400/20 border-amber-400 text-amber-300'
                      : 'bg-slate-950/70 border-white/10 text-slate-300'
                      }`}
                  >
                    {p.full_name} ({p.age} {p.gender[0]})
                  </button>
                ))}
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => handleTriggerPayment(bookingSummary)}
            className="w-full py-4 rounded-2xl bg-gradient-to-r from-emerald-400 to-teal-400 hover:brightness-105 text-slate-950 font-black text-base transition cursor-pointer shadow-lg shadow-emerald-500/20"
          >
            {copy.payViaUpi} (₹{Number(bookingSummary.fare_amount).toFixed(0)})
          </button>
        </div>
      )}
    </div>
  );
}
