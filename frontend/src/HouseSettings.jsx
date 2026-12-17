import { useState, useRef, useEffect } from "react";
import { builtInJobs, areas, recurringJobs, removeRecurring, saveRecurring, periods, ruleFor, updateRules } from "./houseGigs.mjs";

const field = "block mt-1 w-full min-w-0 rounded-lg border border-white/20 bg-slate-900 p-2 text-base text-white";

function PayFields({ rule, change }) {
  return (
    <>
      <div className="grid grid-cols-[1fr_1fr_1.4fr] gap-2 text-sm mt-1">
        <label>Pay ($)<input className={field} type="number" inputMode="decimal" required min="0" step="0.01" value={rule.amount} onChange={change("amount")} /></label>
        <label>Claims<input className={field} type="number" inputMode="numeric" required min="0" step="1" value={rule.limit} onChange={change("limit")} /></label>
        <label>Reset<select className={field} value={rule.period} onChange={change("period")}>
          {Object.entries(periods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
      </div>
      <p className="text-sm text-emerald-200 mt-1">{Number(rule.limit) === 0 ? "Paused" :
        `Up to $${(rule.amount * rule.limit).toFixed(2)} per ${rule.period}`}</p>
    </>
  );
}

function RecurringEditor({ templates, save, saving, status, draft, setDraft, edit }) {
  const editor = useRef(null);
  const editing = !!draft;
  useEffect(() => {
    if (editing) editor.current?.scrollIntoView({ block: "nearest" });
  }, [editing]);
  const [error, setError] = useState("");
  const jobs = recurringJobs(templates);
  const change = key => event => setDraft({ ...draft, [key]: event.target.value });
  function submit(event) {
    event.preventDefault();
    try {
      save(saveRecurring(templates, draft));
      setDraft(null);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="my-5 border-y border-white/15 py-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h3 className="font-bold text-lg">{draft ? (draft.recurringId ? "Edit recurring gig" : "New recurring gig") : "Your recurring gigs"}</h3>
        {!draft && <button type="button" disabled={saving} onClick={() => edit(null)}
          className="rounded-xl bg-sky-300 px-4 py-3 text-slate-950 font-bold">+ Add recurring gig</button>}
      </div>
      {draft ? (
        <form ref={editor} onSubmit={submit} className="mt-4 grid gap-4 md:grid-cols-2 text-sm">
          <div className="space-y-3">
            <div className="grid grid-cols-[5rem_1fr] gap-3">
              <label>Icon<input className={field} value={draft.icon} onChange={change("icon")} /></label>
              <label>Gig title<input className={field} required value={draft.title} onChange={change("title")} placeholder="Water the plants" /></label>
            </div>
            <label className="block">Description
              <textarea className={field} rows={2} value={draft.description ?? ""} onChange={change("description")}
                placeholder="Tell everyone what the job involves." />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label>Area<select className={field} value={draft.area} onChange={change("area")}>
                {areas.map(area => <option key={area}>{area}</option>)}
              </select></label>
              <label>Minutes<input className={field} type="number" min="1" required value={draft.expectedMinutes} onChange={change("expectedMinutes")} /></label>
            </div>
            <PayFields rule={draft.rule} change={key => event =>
              setDraft({ ...draft, rule: { ...draft.rule, [key]: event.target.value } })} />
          </div>
          <label>Checklist · one step per line
            <textarea className={field} required rows={7} value={draft.checklist} onChange={change("checklist")}
              placeholder={"Check which pots need water.\nWater the dry ones.\nPut the watering can away."} />
            <span className="block mt-2 text-slate-300">The board shows the description or, if blank, the last step. Every step must be checked before parent approval.</span>
          </label>
          <div className="md:col-span-2 flex gap-3 items-center flex-wrap">
            <button disabled={saving} className="rounded-xl px-5 py-3 bg-emerald-400 text-slate-950 font-bold">Save recurring gig</button>
            <button type="button" className="p-3" onClick={() => { setDraft(null); setError(""); }}>Cancel</button>
            {error && <span role="alert" className="text-rose-200">{error}</span>}
          </div>
        </form>
      ) : jobs.map(job => {
        const rule = ruleFor(job, templates);
        return (
          <div key={job.recurringId} className="mt-3 flex flex-wrap items-center gap-3 rounded-xl bg-white/5 p-3">
            <div className="flex-1 min-w-0 break-words">
              <strong>{job.icon} {job.title}</strong>
              <p className="text-sm text-slate-300">{job.area} · {job.steps.length} steps · ${rule.amount.toFixed(2)} · {rule.limit ? `${rule.limit} per ${rule.period}` : "Paused"}</p>
            </div>
            <button type="button" disabled={saving} className="rounded-lg bg-slate-700 px-4 py-2" onClick={() => edit(job)}>Edit</button>
            <button type="button" disabled={saving} className="text-rose-200 p-2" onClick={() => {
              if (window.confirm(`Remove "${job.title}" from future offers? Claimed and finished jobs will stay.`)) {
                save(removeRecurring(templates, job.recurringId));
              }
            }}>Remove</button>
          </div>
        );
      })}
      {!draft && <span role="status" className="text-sm">{status}</span>}
    </div>
  );
}

export default function HouseSettings({ templates, save, status }) {
  const [draft, setDraft] = useState(null);
  const [editorSave, setEditorSave] = useState(false);
  const originals = builtInJobs(templates);
  const [changes, setChanges] = useState({});
  const [error, setError] = useState("");
  function edit(job, rule) {
    setError("");
    setDraft(job ? { ...job, checklist: job.steps.join("\n"), rule: rule ?? ruleFor(job, templates) } : {
      title: "", description: "", icon: "⭐", area: "Other", expectedMinutes: 10, checklist: "",
      rule: { amount: 1, limit: 1, period: "day" },
    });
  }

  const dirty = Object.keys(changes).length > 0;
  const saving = status === "Saving…";

  function submit(event) {
    event.preventDefault();
    try {
      setEditorSave(false);
      save(updateRules(templates, changes));
      setChanges({});
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <section className="rounded-3xl bg-slate-950/80 border border-white/15 p-5 text-slate-200">
      <h2 className="text-xl font-bold text-white">House gigs</h2>
      <p className="mt-1 text-sm">Set pay per job and how many the family can claim. Use 0 claims to pause a job.</p>
      <p className="text-sm text-slate-300">Limits reset at midnight, on Mondays or on the first of the month. Jobs in progress keep their instructions and pay and count toward the limit.</p>
      <RecurringEditor templates={templates} saving={saving} status={editorSave ? status : ""}
        draft={draft} setDraft={setDraft} edit={edit}
        save={next => {
          setEditorSave(true);
          if (draft?.recurringId) {
            const remaining = { ...changes };
            delete remaining[draft.recurringId];
            setChanges(remaining);
          }
          save(next);
        }} />
      {!draft && <form onSubmit={submit}>
        <h3 className="font-bold text-lg">Built-in gigs</h3>
        <div className="grid gap-5 xl:grid-cols-3 mt-4">
          {originals.map(job => {
            const key = job.recurringId;
            const rule = changes[key] || ruleFor(job, templates);
            const change = field => event => {
              setError("");
              setChanges({ ...changes, [key]: { ...rule, [field]: event.target.value } });
            };
            return (
              <fieldset key={key} disabled={saving} className="min-w-0 rounded-xl bg-white/5 p-4">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="min-w-0 break-words">
                    <strong>{job.icon} {job.title}</strong>
                    <p className="text-sm text-slate-300">{job.area} · {job.expectedMinutes} min · {job.steps.length} steps</p>
                  </div>
                  <button type="button" disabled={saving} className="rounded-lg bg-slate-700 px-4 py-2"
                    onClick={() => edit(job, rule)}>Edit</button>
                </div>
                <PayFields rule={rule} change={change} />
              </fieldset>
            );
          })}
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button disabled={saving} className="rounded-xl px-5 py-3 bg-emerald-400 text-slate-950 font-bold disabled:opacity-60">Save house gigs</button>
          <span role="status">{error || (dirty ? "Unsaved changes" : editorSave ? "" : status)}</span>
        </div>
      </form>}
    </section>
  );
}
