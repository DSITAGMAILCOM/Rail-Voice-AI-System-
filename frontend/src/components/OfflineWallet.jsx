import { useState } from 'react';
import { Volume2, WifiOff, Ticket, CheckCircle2, Calendar, TrainFront, User, RefreshCw } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { LANGUAGES, UI_COPY } from '../lib/i18n';
import { speakWithBrowserFallback } from '../lib/audioRecorder';

export default function OfflineWallet({ tickets, language, isOffline, onRefresh }) {
  const [readingPnr, setReadingPnr] = useState(null);
  const copy = UI_COPY[language] || UI_COPY.hi;
  const langMeta = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];

  const handleReadTicket = async (ticket) => {
    setReadingPnr(ticket.pnr);
    const text =
      ticket.readback_text?.[language] ||
      ticket.readback_text?.hi ||
      ticket.readback_text?.en ||
      `PNR ${ticket.pnr}, Train ${ticket.train_number}, Coach ${ticket.coach_class}, Seat ${ticket.seat_details}`;
    await speakWithBrowserFallback(text, langMeta.speechLang);
    setReadingPnr(null);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-900 border border-slate-800 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
            {isOffline ? <WifiOff className="w-5 h-5 text-amber-400" /> : <CheckCircle2 className="w-5 h-5" />}
          </div>
          <div>
            <h2 className="text-base font-bold text-white">
              {copy.offlineReady} · IndexedDB Ticket Wallet
            </h2>
            <p className="text-xs text-slate-400">
              {isOffline
                ? 'Offline mode active — reading tickets & voice directly from local device storage.'
                : 'Confirmed e-tickets are synced locally for zero-network access at stations.'}
            </p>
          </div>
        </div>
        {!isOffline && (
          <button
            type="button"
            onClick={onRefresh}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Sync Wallet
          </button>
        )}
      </div>

      {tickets.length === 0 ? (
        <div className="bg-slate-900/70 border border-dashed border-slate-700 rounded-3xl p-10 text-center space-y-2">
          <Ticket className="w-10 h-10 text-slate-500 mx-auto" />
          <p className="text-base font-bold text-slate-200">No Confirmed Tickets Yet</p>
          <p className="text-sm text-slate-400">
            Book a train using the Voice Booking tab. Your confirmed e-ticket and QR code will appear here offline.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {tickets.map((t) => (
            <div
              key={t.pnr}
              className="bg-slate-900 border border-slate-700 rounded-3xl overflow-hidden shadow-xl"
            >
              {/* Top Strip */}
              <div className="bg-gradient-to-r from-amber-400 to-amber-500 text-slate-950 px-5 py-3 flex items-center justify-between">
                <div className="flex items-center gap-2 font-extrabold text-sm">
                  <TrainFront className="w-4 h-4" />
                  <span>PNR: {t.pnr}</span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-slate-950 text-emerald-400 text-xs font-bold">
                  {t.booking_status}
                </span>
              </div>

              <div className="p-5 grid sm:grid-cols-[1fr_auto] gap-5 items-center">
                <div className="space-y-3">
                  <div>
                    <p className="text-xs font-semibold text-amber-400">
                      {t.train_number} · {t.train_name}
                    </p>
                    <div className="flex items-center gap-3 mt-1">
                      <div>
                        <p className="text-2xl font-black text-white">{t.origin_code}</p>
                        <p className="text-xs text-slate-400">{t.origin_name}</p>
                        <p className="text-xs font-bold text-slate-300">{t.departure_time}</p>
                      </div>
                      <div className="flex-1 border-t-2 border-dashed border-slate-700 mx-2 relative">
                        <span className="absolute -top-3 left-1/2 -translate-x-1/2 bg-slate-900 px-2 text-[11px] text-slate-400">
                          {t.coach_class}
                        </span>
                      </div>
                      <div className="text-right">
                        <p className="text-2xl font-black text-white">{t.destination_code}</p>
                        <p className="text-xs text-slate-400">{t.destination_name}</p>
                        <p className="text-xs font-bold text-slate-300">{t.arrival_time}</p>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2 bg-slate-950 border border-slate-800 rounded-2xl p-3 text-xs">
                    <div>
                      <p className="text-slate-400 flex items-center gap-1">
                        <Calendar className="w-3 h-3" /> Date
                      </p>
                      <p className="font-bold text-white mt-0.5">{t.travel_date}</p>
                    </div>
                    <div>
                      <p className="text-slate-400">Coach / Seat</p>
                      <p className="font-bold text-emerald-300 mt-0.5">{t.seat_details}</p>
                    </div>
                    <div>
                      <p className="text-slate-400 flex items-center gap-1">
                        <User className="w-3 h-3" /> Passenger
                      </p>
                      <p className="font-bold text-white mt-0.5 truncate">{t.passenger_name}</p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <div className="text-xs text-slate-400">
                      Fare: <span className="font-bold text-white">₹{Number(t.fare_amount).toFixed(0)}</span>
                      {t.upi_transaction_ref && ` · UTR: ${t.upi_transaction_ref}`}
                    </div>

                    <button
                      type="button"
                      onClick={() => handleReadTicket(t)}
                      className="px-4 py-2.5 rounded-2xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-extrabold text-sm flex items-center gap-2 transition cursor-pointer"
                    >
                      <Volume2 className={`w-4 h-4 ${readingPnr === t.pnr ? 'animate-pulse' : ''}`} />
                      {readingPnr === t.pnr ? 'Reading...' : copy.readTicket}
                    </button>
                  </div>
                </div>

                {/* Scannable Offline QR */}
                <div className="bg-white p-3 rounded-2xl mx-auto">
                  <QRCodeSVG value={t.qr_payload || t.pnr} size={112} level="M" />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
