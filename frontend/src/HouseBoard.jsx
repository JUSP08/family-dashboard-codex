import { useState } from "react";
import { boardFor } from "./houseGigs.mjs";

export default function HouseBoard({ gigs, templates, today, activeGig, resume, child, claim }) {
  const [quick, setQuick] = useState(false);
  const visible = job => !quick || (job.expectedMinutes > 0 && job.expectedMinutes <= 5);
  const posted = gigs.filter(g => !g.completed && !g.claimedBy && visible(g));
  const rooms = boardFor(gigs, today, templates);

  const card = job => (
    <button key={job.id || job.title} type="button" disabled={!!activeGig || !child}
      onClick={() => claim(job)}
      className="w-full text-left rounded-2xl bg-white/5 hover:bg-white/10 border border-white/10 hover:border-white/40 p-4 disabled:opacity-60">
      <span className="flex items-center gap-2">
        <span className="text-3xl">{job.icon || "⭐"}</span>
        <strong className="flex-1 text-lg text-white break-words min-w-0">{job.title}</strong>
        <strong className="text-emerald-300 text-xl">{job.compensationType === "money" ? "$" + job.compensationAmount : job.compensationAmount + " min"}</strong>
      </span>
      <span className="block text-base text-slate-300 my-2">{job.description || job.successCriteria}</span>
      {job.remaining != null && <span className="block text-sm text-sky-200 mb-2">
        {job.remaining} left {job.period === "day" ? "today" : "this " + job.period}
      </span>}
      <span className="flex justify-between gap-2 text-base font-bold text-slate-300">
        <span>{job.expectedMinutes ? "~" + job.expectedMinutes + " min" : ""}{job.compensationType !== "money" && " · Screen time"}</span>
        <span className="text-emerald-200">{activeGig ? "Available" : "Claim →"}</span>
      </span>
    </button>
  );

  return (
    <section className="rounded-3xl border border-white/10 p-4 space-y-4">
      {activeGig && <button onClick={resume} className="w-full bg-indigo-900 text-white p-3 rounded-xl">Finish or release {activeGig.title} first →</button>}
      <div className="flex flex-wrap gap-3 items-center justify-between">
        <strong className="text-white text-xl">Where can you help?</strong>
        <button aria-pressed={quick} onClick={() => setQuick(!quick)}
          className={`rounded-full px-4 py-2 text-base font-bold ${quick ? "bg-white text-slate-900" : "bg-white/10 text-white"}`}>
          {quick ? "✓ 5 min or less · Show all" : "5 min or less"}
        </button>
      </div>
      {posted.length > 0 && <div>
        <h2 className="text-emerald-200 mb-2">Family picks</h2>
        <div className="grid gap-3 lg:grid-cols-3">{posted.map(card)}</div>
      </div>}
      <div className="grid gap-4 lg:grid-cols-3">
        {rooms.map(room => (
          <div key={room.name} className="space-y-3 border-t-4 pt-2" style={{borderColor:room.color}}>
            <h2 style={{color:room.color}}>{room.name}</h2>
            {room.jobs.filter(visible).map(card)}
            {!room.jobs.some(visible) && <p className="text-slate-300 text-base">{quick ? "No quick jobs left." : "No jobs available."}</p>}
          </div>
        ))}
      </div>
      <p className="text-base text-slate-300">Claims are shared across the family. Pick a different basket or area for each job.</p>
    </section>
  );
}
