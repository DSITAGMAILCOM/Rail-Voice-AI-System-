import { useState } from 'react';
import { Phone, Lock, User, Globe, TrainFront, Sparkles, ArrowRight, Mic } from 'lucide-react';
import { api } from '../lib/api';
import { LANGUAGES } from '../lib/i18n';
import { prewarmMicStream } from '../lib/audioRecorder';

export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState('signup');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [preferredLanguage, setPreferredLanguage] = useState('hi');
  const [age, setAge] = useState('26');
  const [gender, setGender] = useState('MALE');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    prewarmMicStream().catch(() => {});
    try {
      const res =
        mode === 'signup'
          ? await api.signup({
              name,
              phone,
              password,
              preferred_language: preferredLanguage,
              age: Number(age) || 26,
              gender,
            })
          : await api.login({ phone, password });
      onAuthenticated(res.access_token, res.user);
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = () => {
    const rand = Math.floor(1000 + Math.random() * 9000);
    setMode('signup');
    setName('Aditya Goyat');
    setPhone(`98765${rand}0`);
    setPassword('railvoice2026');
    setPreferredLanguage('hi');
    setAge('24');
    setGender('MALE');
  };

  return (
    <div className="min-h-screen bg-[#050814] relative overflow-hidden text-slate-50 flex flex-col justify-center px-4 py-10">
      <div className="pointer-events-none absolute -top-32 left-1/2 -translate-x-1/2 w-[620px] h-[420px] rounded-full bg-amber-500/10 blur-[120px]" />
      <div className="pointer-events-none absolute bottom-0 right-0 w-[420px] h-[360px] rounded-full bg-emerald-500/10 blur-[120px]" />

      <div className="relative z-10 max-w-md w-full mx-auto space-y-6">
        <div className="text-center space-y-2.5">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-amber-300 via-amber-400 to-orange-500 text-slate-950 shadow-xl shadow-amber-500/25 mb-1">
            <TrainFront className="w-8 h-8" />
          </div>
          <h1 className="text-3xl font-black tracking-tight text-white">
            RailVoice <span className="text-amber-400">AI</span>
          </h1>
          <p className="text-slate-300 text-sm">
            Hands-Free Regional Voice Assistant · Indian Railways
          </p>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-400/30 text-emerald-300 text-[11px] font-semibold">
            <Mic className="w-3.5 h-3.5" />
            Continuous AI Voice Conversation After Sign-In
          </div>
        </div>

        <div className="bg-slate-900/75 backdrop-blur-xl border border-white/10 rounded-3xl p-6 shadow-2xl space-y-5">
          <div className="grid grid-cols-2 gap-1.5 bg-slate-950/80 p-1.5 rounded-2xl border border-white/10">
            <button
              type="button"
              onClick={() => {
                setMode('signup');
                setError('');
              }}
              className={`py-2.5 rounded-xl font-bold text-sm transition cursor-pointer ${
                mode === 'signup'
                  ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 shadow'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              New Passenger
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError('');
              }}
              className={`py-2.5 rounded-xl font-bold text-sm transition cursor-pointer ${
                mode === 'login'
                  ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 shadow'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              Sign In
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Full Name (Saved Once — Never Asked Again)
                </label>
                <div className="relative">
                  <User className="w-5 h-5 text-slate-400 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Rajesh Kumar"
                    className="w-full pl-11 pr-4 py-3 rounded-2xl bg-slate-950/80 border border-slate-700/80 text-white placeholder-slate-500 focus:outline-none focus:border-amber-400 text-base transition"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Mobile Number (+91)
              </label>
              <div className="relative">
                <Phone className="w-5 h-5 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="9876543210"
                  className="w-full pl-11 pr-4 py-3 rounded-2xl bg-slate-950/80 border border-slate-700/80 text-white placeholder-slate-500 focus:outline-none focus:border-amber-400 text-base transition"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-5 h-5 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 6 characters"
                  className="w-full pl-11 pr-4 py-3 rounded-2xl bg-slate-950/80 border border-slate-700/80 text-white placeholder-slate-500 focus:outline-none focus:border-amber-400 text-base transition"
                />
              </div>
            </div>

            {mode === 'signup' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                      Age
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={120}
                      required
                      value={age}
                      onChange={(e) => setAge(e.target.value)}
                      className="w-full px-4 py-3 rounded-2xl bg-slate-950/80 border border-slate-700/80 text-white focus:outline-none focus:border-amber-400 text-base"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                      Gender
                    </label>
                    <select
                      value={gender}
                      onChange={(e) => setGender(e.target.value)}
                      className="w-full px-4 py-3 rounded-2xl bg-slate-950/80 border border-slate-700/80 text-white focus:outline-none focus:border-amber-400 text-base"
                    >
                      <option value="MALE">Male</option>
                      <option value="FEMALE">Female</option>
                      <option value="OTHER">Other</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                    <Globe className="w-4 h-4 text-amber-400" />
                    Preferred Voice Language
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    {LANGUAGES.map((l) => (
                      <button
                        key={l.code}
                        type="button"
                        onClick={() => setPreferredLanguage(l.code)}
                        className={`py-2 px-2 rounded-xl border text-sm font-semibold transition cursor-pointer ${
                          preferredLanguage === l.code
                            ? 'bg-amber-400/20 border-amber-400 text-amber-300 shadow-sm'
                            : 'bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-600'
                        }`}
                      >
                        {l.label}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}

            {error && (
              <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-500/60 text-rose-200 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 rounded-2xl bg-gradient-to-r from-amber-300 via-amber-400 to-orange-400 hover:brightness-105 text-slate-950 font-black text-base flex items-center justify-center gap-2 transition disabled:opacity-60 cursor-pointer shadow-lg shadow-amber-500/20"
            >
              {loading
                ? 'Starting Voice Assistant...'
                : mode === 'signup'
                ? 'Create Account & Start Talking'
                : 'Sign In & Start Talking'}
              <ArrowRight className="w-5 h-5" />
            </button>
          </form>

          <button
            type="button"
            onClick={fillDemo}
            className="w-full py-2.5 rounded-xl border border-white/10 bg-slate-950/50 hover:bg-slate-800/70 text-slate-300 text-xs font-semibold flex items-center justify-center gap-1.5 transition cursor-pointer"
          >
            <Sparkles className="w-4 h-4 text-amber-400" />
            Quick-Fill Demo Passenger Profile
          </button>
        </div>
      </div>
    </div>
  );
}
