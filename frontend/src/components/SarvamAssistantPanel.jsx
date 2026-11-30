import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bot,
  Mic,
  MicOff,
  Send,
  Volume2,
  ShieldAlert,
  CheckCircle2,
  Sparkles,
  Radio,
} from 'lucide-react';
import { api } from '../lib/api';
import { LANGUAGES } from '../lib/i18n';
import {
  VoiceActivityRecorder,
  playBase64Audio,
  speakWithBrowserFallback,
} from '../lib/audioRecorder';

export default function SarvamAssistantPanel({ token, language }) {
  const langMeta = LANGUAGES.find((l) => l.code === language) || LANGUAGES[5];
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: 'Hello! Ask me anything in any language, or say "I want to pay 200 rupees to my friend." to try the simulated UPI flow.',
    },
  ]);
  const [input, setInput] = useState('');
  const [status, setStatus] = useState('idle'); // idle | listening | hearing | thinking | speaking
  const [handsFree, setHandsFree] = useState(true);
  const [audioLevel, setAudioLevel] = useState(0);
  const [error, setError] = useState('');
  const [includeTts, setIncludeTts] = useState(true);
  const [paymentSim, setPaymentSim] = useState(null);

  const recorderRef = useRef(null);
  const handsFreeRef = useRef(handsFree);
  const sendVoiceRef = useRef(null);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    handsFreeRef.current = handsFree;
  }, [handsFree]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    return () => {
      recorderRef.current?.stop().catch(() => {});
    };
  }, []);

  const startListening = useCallback(async () => {
    if (recorderRef.current && !recorderRef.current.stopped) return;
    setError('');
    try {
      const rec = new VoiceActivityRecorder({
        patientMode: true,
        onLevel: (lvl) => setAudioLevel(lvl),
        onSpeechStart: () => setStatus('hearing'),
        onAutoStop: async (blob) => {
          setAudioLevel(0);
          if (blob && blob.size > 600) {
            await sendVoiceRef.current?.(blob);
          } else if (handsFreeRef.current) {
            await startListening();
          } else {
            setStatus('idle');
          }
        },
      });
      recorderRef.current = rec;
      await rec.start();
      setStatus('listening');
    } catch {
      setStatus('idle');
    }
  }, []);

  const playReplyAudio = useCallback(
    async (audioB64, replyText) => {
      if (recorderRef.current && !recorderRef.current.stopped) {
        await recorderRef.current.stop().catch(() => {});
      }
      if (includeTts) {
        setStatus('speaking');
        if (audioB64) {
          const ok = await playBase64Audio(audioB64, 'audio/mpeg');
          if (!ok) await speakWithBrowserFallback(replyText, langMeta.speechLang);
        } else {
          await speakWithBrowserFallback(replyText, langMeta.speechLang);
        }
      }
      setStatus('idle');
      if (handsFreeRef.current) {
        await startListening();
      }
    },
    [includeTts, langMeta.speechLang, startListening]
  );

  const sendTextMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setError('');
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setStatus('thinking');
    try {
      const res = await api.assistantChat(token, {
        message: trimmed,
        session_id: sessionId,
        language,
        include_tts: includeTts,
      });
      setSessionId(res.session_id);
      setPaymentSim(res.payment_simulation || null);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.reply_text,
          audioB64: res.audio_base64,
        },
      ]);
      await playReplyAudio(res.audio_base64, res.reply_text);
    } catch (err) {
      setError(err.message || 'Assistant request failed');
      setStatus('idle');
    }
  };

  const sendVoiceAudio = useCallback(
    async (blob) => {
      setError('');
      setStatus('thinking');
      try {
        const res = await api.assistantVoice(token, {
          audioBlob: blob,
          sessionId,
          language,
        });
        if (!res.transcript?.trim()) {
          if (handsFreeRef.current) await startListening();
          else setStatus('idle');
          return;
        }
        setSessionId(res.session_id);
        setPaymentSim(res.payment_simulation || null);
        setMessages((prev) => [
          ...prev,
          { role: 'user', text: res.transcript },
          {
            role: 'assistant',
            text: res.reply_text,
            audioB64: res.audio_base64,
          },
        ]);
        await playReplyAudio(res.audio_base64, res.reply_text);
      } catch (err) {
        setError(err.message || 'Voice turn failed');
        setStatus('idle');
      }
    },
    [language, playReplyAudio, sessionId, startListening, token]
  );

  useEffect(() => {
    sendVoiceRef.current = sendVoiceAudio;
  }, [sendVoiceAudio]);

  const toggleMic = async () => {
    if (status === 'listening' || status === 'hearing') {
      const heard = recorderRef.current?.heardSpeech;
      const blob = await recorderRef.current?.stop();
      setAudioLevel(0);
      if (heard && blob && blob.size > 600) {
        await sendVoiceAudio(blob);
      } else {
        setHandsFree(false);
        setStatus('idle');
      }
      return;
    }
    if (status === 'thinking' || status === 'speaking') return;
    setHandsFree(true);
    await startListening();
  };

  const isListeningState = status === 'listening' || status === 'hearing';

  return (
    <div className="space-y-4">
      <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-5 sm:p-6 space-y-4 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-400/15 border border-amber-400/40 flex items-center justify-center text-amber-400">
              <Bot className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-base font-extrabold text-white">
                Sarvam AI Conversational Assistant
              </h2>
              <p className="text-xs text-slate-400">
                Truthful Q&A · Any Language · Patient Continuous Voice Dialogue
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => {
                const next = !handsFree;
                setHandsFree(next);
                if (next && status === 'idle') startListening();
                if (!next && isListeningState) {
                  recorderRef.current?.stop();
                  setStatus('idle');
                }
              }}
              className={`px-3 py-1.5 rounded-xl border text-xs font-bold flex items-center gap-1.5 cursor-pointer transition ${
                handsFree
                  ? 'bg-emerald-500/15 border-emerald-400/50 text-emerald-300'
                  : 'bg-slate-800 border-white/10 text-slate-300'
              }`}
            >
              <Radio className={`w-3.5 h-3.5 ${handsFree ? 'animate-pulse' : ''}`} />
              Auto-Listen: {handsFree ? 'ON' : 'OFF'}
            </button>

            <label className="flex items-center gap-2 text-xs font-bold text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeTts}
                onChange={(e) => setIncludeTts(e.target.checked)}
                className="accent-amber-400 w-4 h-4"
              />
              Speak Replies
            </label>
          </div>
        </div>

        <div className="p-3 rounded-2xl bg-sky-950/40 border border-sky-400/30 text-xs text-sky-100 flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
          <span>
            UPI payment interactions here are strictly <strong>simulated</strong> — no real money or external bank transaction is ever executed.
          </span>
        </div>

        {paymentSim?.status === 'SIMULATED_SUCCESS' && (
          <div className="p-3.5 rounded-2xl bg-emerald-950/60 border border-emerald-500/60 text-emerald-200 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            <span>
              <strong>Simulated Confirmation:</strong> Payment of ₹{paymentSim.amount} to{' '}
              <strong>{paymentSim.upi_id}</strong> successful.
            </span>
          </div>
        )}

        <div className="bg-slate-950/75 border border-white/10 rounded-2xl p-4 space-y-3 max-h-80 overflow-y-auto">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed space-y-1.5 ${
                  m.role === 'user'
                    ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 font-bold'
                    : 'bg-slate-900/90 border border-white/10 text-slate-100'
                }`}
              >
                <p className="whitespace-pre-wrap">{m.text}</p>
                {m.audioB64 && (
                  <button
                    type="button"
                    onClick={() => playBase64Audio(m.audioB64, 'audio/mpeg')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-amber-300 text-[11px] font-bold cursor-pointer"
                  >
                    <Volume2 className="w-3.5 h-3.5" />
                    Play [TTS output]
                  </button>
                )}
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] text-slate-400 flex items-center gap-1">
            <Sparkles className="w-3 h-3 text-amber-400" /> Try:
          </span>
          {[
            'I want to pay 200 rupees to my friend.',
            'friend@upi, 1111',
            'Explain how Indian Railway PNR works in 2 lines.',
          ].map((phrase) => (
            <button
              key={phrase}
              type="button"
              onClick={() => sendTextMessage(phrase)}
              className="px-3 py-1.5 rounded-xl bg-slate-950/70 hover:bg-slate-800 border border-white/10 text-xs font-semibold text-slate-200 cursor-pointer transition"
            >
              {phrase}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendTextMessage(input);
          }}
          className="flex gap-2 items-center"
        >
          <button
            type="button"
            onClick={toggleMic}
            disabled={status === 'thinking' || status === 'speaking'}
            className={`px-4 py-3 rounded-2xl font-extrabold text-sm flex items-center gap-1.5 cursor-pointer transition ${
              status === 'hearing'
                ? 'bg-emerald-400 text-slate-950'
                : status === 'listening'
                ? 'bg-cyan-400 text-slate-950'
                : 'bg-slate-800 hover:bg-slate-700 text-amber-400 border border-white/10'
            }`}
            title="Start/Pause patient hands-free listening"
          >
            {isListeningState ? <Mic className="w-4 h-4" /> : <MicOff className="w-4 h-4" />}
            {status === 'hearing'
              ? 'Hearing...'
              : status === 'listening'
              ? `Listening${audioLevel > 0.1 ? '...' : ''}`
              : 'Listen'}
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              status === 'thinking'
                ? 'Thinking...'
                : status === 'speaking'
                ? 'AI is speaking...'
                : isListeningState
                ? 'Listening patiently — speak whenever ready, or type...'
                : 'Ask anything in any language, or request a simulated UPI payment...'
            }
            className="flex-1 px-4 py-3 rounded-2xl bg-slate-950/80 border border-white/10 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-amber-400 transition"
          />

          <button
            type="submit"
            disabled={status === 'thinking'}
            className="px-5 py-3 rounded-2xl bg-gradient-to-r from-amber-300 to-amber-400 hover:brightness-105 text-slate-950 font-extrabold text-sm flex items-center gap-1.5 cursor-pointer disabled:opacity-60 transition"
          >
            <Send className="w-4 h-4" />
            Send
          </button>
        </form>

        {error && (
          <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-500/60 text-rose-200 text-xs">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
