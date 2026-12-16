import { useState } from "react";
import { periods, rooms, ruleFor, updateRules } from "./houseGigs.mjs";

const field = "block mt-1 w-full min-w-0 rounded-lg border border-white/20 bg-slate-900 p-2 text-base text-white";

export default function HouseSettings({ templates, save, status }) {
  const [changes, setChanges] = useState({});
  const [error, setError] = useState("");
  const dirty = Object.keys(changes).length > 0;
  const saving = status === "Saving…";

  function submit(event) {
    event.preventDefault();
    try {
      save(updateRules(templates, changes));
      setChanges({});
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <form onSubmit={submit} className="rounded-3xl bg-slate-950/80 border border-white/15 p-5 text-slate-200">
      <h2 className="text-xl font-bold text-white">House gigs</h2>
      <p className="mt-1 text-sm">Set pay per job and how many the family can claim. Use 0 claims to pause a job.</p>
      <p className="text-sm text-slate-300">Limits reset at midnight, on Mondays or on the first of the month. Jobs in progress keep their pay and count toward the limit.</p>
      <div className="grid gap-5 xl:grid-cols-3 mt-4">
        {rooms.map(room => (
          <div key={room.name}>
            <h3 className="font-bold" style={{ color: room.color }}>{room.name}</h3>
            {room.jobs.map(job => {
              const rule = changes[job.title] || ruleFor(job, templates);
              const change = key => event => {
                setError("");
                setChanges({ ...changes, [job.title]: { ...rule, [key]: event.target.value } });
              };
              return (
                <fieldset key={job.title} disabled={saving} className="min-w-0 mt-4">
                  <legend className="font-bold">{job.icon} {job.title}</legend>
                  <div className="grid grid-cols-[1fr_1fr_1.4fr] gap-2 text-sm mt-1">
                    <label>Pay ($)<input className={field} type="number" inputMode="decimal" required min="0" step="0.01" value={rule.amount} onChange={change("amount")} /></label>
                    <label>Claims<input className={field} type="number" inputMode="numeric" required min="0" step="1" value={rule.limit} onChange={change("limit")} /></label>
                    <label>Reset<select className={field} value={rule.period} onChange={change("period")}>
                      {Object.entries(periods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                    </select></label>
                  </div>
                  <p className="text-sm text-emerald-200 mt-1">{Number(rule.limit) === 0 ? "Paused" :
                    `Up to $${(rule.amount * rule.limit).toFixed(2)} per ${rule.period}`}</p>
                </fieldset>
              );
            })}
          </div>
        ))}
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button disabled={saving} className="rounded-xl px-5 py-3 bg-emerald-400 text-slate-950 font-bold disabled:opacity-60">Save house gigs</button>
        <span role="status">{error || (dirty ? "Unsaved changes" : status)}</span>
      </div>
    </form>
  );
}
