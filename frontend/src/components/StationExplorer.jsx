import { useEffect, useState } from 'react';
import { MapPin, Search } from 'lucide-react';
import { api } from '../lib/api';

export default function StationExplorer() {
  const [query, setQuery] = useState('');
  const [stations, setStations] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.listStations(query);
        if (active) setStations(res);
      } catch {
        // ignore offline
      } finally {
        if (active) setLoading(false);
      }
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);

  return (
    <div className="space-y-4">
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-3">
        <div>
          <h2 className="text-lg font-extrabold text-white">
            Indian Railways Station & Regional Alias Directory
          </h2>
          <p className="text-xs text-slate-400">
            Backed by Neon PostgreSQL GIN-indexed JSONB aliases (try &ldquo;Banaras&rdquo;, &ldquo;Bombay&rdquo;, &ldquo;दिल्ली&rdquo;, &ldquo;फगवाड़ा&rdquo;).
          </p>
        </div>
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search city, code, or regional alias..."
            className="w-full pl-10 pr-4 py-2.5 rounded-2xl bg-slate-950 border border-slate-700 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-amber-400"
          />
        </div>
      </div>

      <div className="grid sm:grid-cols-2 gap-3">
        {loading && stations.length === 0 ? (
          <p className="text-sm text-slate-400 p-4">Loading stations...</p>
        ) : (
          stations.map((st) => (
            <div
              key={st.code}
              className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-2"
            >
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-extrabold text-white text-sm">{st.name}</p>
                  <p className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
                    <MapPin className="w-3 h-3 text-amber-400" />
                    {st.latitude.toFixed(4)}, {st.longitude.toFixed(4)}
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-xl bg-amber-400/15 border border-amber-400/40 text-amber-300 font-black text-xs">
                  {st.code}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(st.aliases || []).slice(0, 6).map((a) => (
                  <span
                    key={a}
                    className="px-2 py-0.5 rounded-lg bg-slate-950 border border-slate-800 text-[11px] text-slate-300"
                  >
                    {a}
                  </span>
                ))}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
