import { useCallback, useEffect, useState } from 'react';
import {
  Mic,
  Bot,
  Ticket,
  Users,
  Map,
  LogOut,
  Wifi,
  WifiOff,
  TrainFront,
} from 'lucide-react';
import { api } from './lib/api';
import { LANGUAGES, UI_COPY } from './lib/i18n';
import {
  cacheStaticAudio,
  getCachedAudio,
  getOfflineTickets,
  saveSingleTicketOffline,
  saveTicketsOffline,
} from './lib/offlineDb';
import AuthScreen from './components/AuthScreen';
import VoiceBookingStudio from './components/VoiceBookingStudio';
import OfflineWallet from './components/OfflineWallet';
import PassengersPanel from './components/PassengersModal';
import StationExplorer from './components/StationExplorer';
import UpiIntentModal from './components/UpiIntentModal';
import SarvamAssistantPanel from './components/SarvamAssistantPanel';

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('rv_token') || '');
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('rv_user') || 'null');
    } catch {
      return null;
    }
  });
  const [language, setLanguage] = useState(
    () => localStorage.getItem('rv_lang') || user?.preferred_language || 'hi'
  );
  const [activeTab, setActiveTab] = useState('voice'); // voice | assistant | wallet | passengers | stations
  const [passengers, setPassengers] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [pendingOrder, setPendingOrder] = useState(null);
  const [simulatedOffline, setSimulatedOffline] = useState(false);
  const [networkOffline, setNetworkOffline] = useState(!navigator.onLine);

  const isOffline = simulatedOffline || networkOffline;
  const copy = UI_COPY[language] || UI_COPY.hi;

  useEffect(() => {
    const goOnline = () => setNetworkOffline(false);
    const goOffline = () => setNetworkOffline(true);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
    };
  }, []);

  // Pre-cache static prompt audio whenever the user changes their selected language
  useEffect(() => {
    ['intent_gate', 'view_redirect'].forEach(async (kind) => {
      try {
        const key = `static_${kind}_${language}`;
        const existing = await getCachedAudio(key);
        if (!existing?.audio_base64) {
          const sp = await api.getStaticPrompt(language, kind);
          if (sp?.audio_base64) await cacheStaticAudio(key, sp);
        }
      } catch {
        // ignore offline
      }
    });
  }, [language]);

  const loadTickets = useCallback(async () => {
    const localTickets = await getOfflineTickets();
    setTickets(localTickets);
    if (!token || isOffline) return;
    try {
      const remote = await api.myTickets(token);
      await saveTicketsOffline(remote);
      setTickets(remote);
    } catch {
      // Keep offline tickets if backend unreachable
    }
  }, [isOffline, token]);

  const loadPassengers = useCallback(async () => {
    if (!token || isOffline) return;
    try {
      const list = await api.listPassengers(token);
      setPassengers(list);
    } catch {
      // ignore offline
    }
  }, [isOffline, token]);

  useEffect(() => {
    if (token) {
      loadPassengers();
      loadTickets();
    }
  }, [token, loadPassengers, loadTickets]);

  const handleAuthenticated = (newToken, newUser) => {
    localStorage.setItem('rv_token', newToken);
    localStorage.setItem('rv_user', JSON.stringify(newUser));
    const lang = newUser.preferred_language || 'hi';
    localStorage.setItem('rv_lang', lang);
    setToken(newToken);
    setUser(newUser);
    setLanguage(lang);
  };

  const handleLogout = () => {
    localStorage.removeItem('rv_token');
    localStorage.removeItem('rv_user');
    setToken('');
    setUser(null);
    setPassengers([]);
  };

  const handleLanguageChange = (code) => {
    setLanguage(code);
    localStorage.setItem('rv_lang', code);
  };

  const handlePaymentConfirmed = async (ticket) => {
    setPendingOrder(null);
    await saveSingleTicketOffline(ticket);
    await loadTickets();
    setActiveTab('wallet');
  };

  if (!token || !user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="min-h-screen bg-[#050814] text-slate-50 pb-20 relative overflow-x-hidden">
      <div className="pointer-events-none fixed -top-40 left-1/3 w-[560px] h-[360px] rounded-full bg-amber-500/8 blur-[140px]" />
      <div className="pointer-events-none fixed bottom-0 right-1/4 w-[480px] h-[340px] rounded-full bg-sky-500/8 blur-[140px]" />

      <header className="sticky top-0 z-30 bg-[#050814]/85 backdrop-blur-xl border-b border-white/10">
        <div className="max-w-4xl mx-auto px-4 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-300 via-amber-400 to-orange-500 text-slate-950 flex items-center justify-center shadow-lg shadow-amber-500/20">
              <TrainFront className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-black tracking-tight text-white leading-none">
                  RailVoice <span className="text-amber-400">AI</span>
                </h1>
                <span className="hidden sm:inline-block px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-[10px] font-bold text-slate-300">
                  {user.name}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 mt-1">{copy.appTagline}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSimulatedOffline((v) => !v)}
              className={`px-3 py-1.5 rounded-xl border text-xs font-bold flex items-center gap-1.5 cursor-pointer transition ${isOffline
                ? 'bg-amber-500/20 border-amber-400/60 text-amber-300'
                : 'bg-slate-900/80 border-white/10 text-emerald-300 hover:border-emerald-400/40'
                }`}
              title="Toggle Offline Mode to verify IndexedDB ticket wallet"
            >
              {isOffline ? <WifiOff className="w-3.5 h-3.5" /> : <Wifi className="w-3.5 h-3.5" />}
              <span>{isOffline ? 'Offline' : 'Online'}</span>
            </button>

            <select
              value={language}
              onChange={(e) => handleLanguageChange(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-900/80 border border-white/10 text-xs font-bold text-white focus:outline-none focus:border-amber-400 cursor-pointer"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label} ({l.english})
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={handleLogout}
              className="p-2 rounded-xl bg-slate-900/80 border border-white/10 text-slate-300 hover:text-white hover:border-white/25 cursor-pointer transition"
              title="Sign Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="max-w-4xl mx-auto px-4 pb-3 flex gap-2 overflow-x-auto">
          {[
            { id: 'voice', label: copy.bookTab, icon: Mic },
            { id: 'assistant', label: 'Sarvam Assistant', icon: Bot },
            { id: 'wallet', label: `${copy.walletTab} (${tickets.length})`, icon: Ticket },
            { id: 'passengers', label: copy.passengersTab, icon: Users },
            { id: 'stations', label: copy.stationsTab, icon: Map },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-2 rounded-xl text-xs font-extrabold flex items-center gap-1.5 whitespace-nowrap transition cursor-pointer ${active
                  ? 'bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 shadow-md shadow-amber-500/20'
                  : 'bg-slate-900/60 border border-white/10 text-slate-300 hover:border-white/25 hover:text-white'
                  }`}
              >
                <Icon className="w-4 h-4" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="relative z-10 max-w-4xl mx-auto px-4 pt-6">
        {activeTab === 'voice' && (
          <VoiceBookingStudio
            token={token}
            user={user}
            language={language}
            passengers={passengers}
            onOpenUpiModal={(order) => setPendingOrder(order)}
            onRedirectToTickets={() => setActiveTab('wallet')}
          />
        )}

        {activeTab === 'assistant' && (
          <SarvamAssistantPanel token={token} language={language} />
        )}

        {activeTab === 'wallet' && (
          <OfflineWallet
            tickets={tickets}
            language={language}
            isOffline={isOffline}
            onRefresh={loadTickets}
          />
        )}

        {activeTab === 'passengers' && (
          <PassengersPanel
            token={token}
            passengers={passengers}
            onReload={loadPassengers}
          />
        )}

        {activeTab === 'stations' && <StationExplorer />}
      </main>

      {pendingOrder && (
        <UpiIntentModal
          token={token}
          pendingOrder={pendingOrder}
          onClose={() => setPendingOrder(null)}
          onConfirmed={handlePaymentConfirmed}
        />
      )}
    </div>
  );
}
