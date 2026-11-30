import { useState } from 'react';
import { UserPlus, Trash2, Users, Star } from 'lucide-react';
import { api } from '../lib/api';

export default function PassengersPanel({ token, passengers, onReload }) {
  const [fullName, setFullName] = useState('');
  const [age, setAge] = useState('');
  const [gender, setGender] = useState('MALE');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleAdd = async (e) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      await api.addPassenger(token, {
        full_name: fullName,
        age: Number(age),
        gender,
        is_self: false,
      });
      setFullName('');
      setAge('');
      await onReload();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.deletePassenger(token, id);
      await onReload();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-4">
        <div className="flex items-center gap-2.5">
          <Users className="w-5 h-5 text-amber-400" />
          <div>
            <h2 className="text-lg font-extrabold text-white">Saved Passenger Profiles</h2>
            <p className="text-xs text-slate-400">
              One-time onboarding so you can say &ldquo;Book for myself&rdquo; without spelling names aloud.
            </p>
          </div>
        </div>

        <div className="grid sm:grid-cols-2 gap-3">
          {passengers.map((p) => (
            <div
              key={p.id}
              className="bg-slate-950 border border-slate-800 rounded-2xl p-4 flex items-center justify-between"
            >
              <div>
                <div className="flex items-center gap-2">
                  <p className="font-bold text-white">{p.full_name}</p>
                  {p.is_self && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-400/20 text-amber-300 text-[11px] font-bold">
                      <Star className="w-3 h-3" /> Self
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Age {p.age} · {p.gender}
                </p>
              </div>
              {!p.is_self && (
                <button
                  type="button"
                  onClick={() => handleDelete(p.id)}
                  className="p-2 rounded-xl text-slate-400 hover:text-rose-400 hover:bg-rose-950/40 transition cursor-pointer"
                  title="Remove passenger"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      <form
        onSubmit={handleAdd}
        className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-4"
      >
        <h3 className="text-base font-bold text-white flex items-center gap-2">
          <UserPlus className="w-4 h-4 text-amber-400" />
          Add Family Member
        </h3>
        <div className="grid sm:grid-cols-3 gap-3">
          <input
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Full Name"
            className="px-4 py-3 rounded-2xl bg-slate-950 border border-slate-700 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-amber-400"
          />
          <input
            type="number"
            required
            min={1}
            max={120}
            value={age}
            onChange={(e) => setAge(e.target.value)}
            placeholder="Age"
            className="px-4 py-3 rounded-2xl bg-slate-950 border border-slate-700 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-amber-400"
          />
          <select
            value={gender}
            onChange={(e) => setGender(e.target.value)}
            className="px-4 py-3 rounded-2xl bg-slate-950 border border-slate-700 text-white text-sm focus:outline-none focus:border-amber-400"
          >
            <option value="MALE">Male</option>
            <option value="FEMALE">Female</option>
            <option value="OTHER">Other</option>
          </select>
        </div>

        {error && <p className="text-xs text-rose-400">{error}</p>}

        <button
          type="submit"
          disabled={saving}
          className="px-5 py-3 rounded-2xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-extrabold text-sm cursor-pointer disabled:opacity-60"
        >
          {saving ? 'Saving...' : 'Save Passenger Profile'}
        </button>
      </form>
    </div>
  );
}
