import { useCallback, useEffect, useRef, useState } from "react";
import { Delete, Flame, Lock, Minus, Plus, RefreshCw, Thermometer, X } from "lucide-react";

const endpoint = "/api/smart-home/thermostats";
const button = "rounded-xl border border-white/15 bg-white/10 hover:bg-white/20 min-h-12 min-w-12 flex items-center justify-center font-bold disabled:opacity-35 disabled:cursor-not-allowed";
const degrees = n => Number.isFinite(n) ? n + "°" : "—";

function Adjust({ room, initial, close, refresh }) {
  const dialog = useRef(null);
  const [target, setTarget] = useState(initial);
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [uncertain, setUncertain] = useState(false);
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);

  async function apply(event) {
    event.preventDefault();
    if (busy || uncertain || target === room.target || pin.length !== 4) return;
    setBusy(true);
    setMessage("Sending to " + room.name + "…");
    setPin("");
    try {
      const res = await fetch(endpoint, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: room.id, previous: room.target, target, pin }),
        signal: AbortSignal.timeout(15000),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        if (![401, 429].includes(res.status)) setUncertain(true);
        setMessage(data.error || "Unable to update. Check the room reading.");
        return;
      }
      setMessage("Waiting for the thermostat to confirm…");
      for (let i = 0; i < 6; i++) {
        await new Promise(resolve => setTimeout(resolve, 1500));
        const rooms = await refresh();
        if (!rooms) break;
        const updated = rooms.find(r => r.id === room.id);
        if (updated?.mode === "heat" && updated.target === target) {
          close(room.name + " confirmed at " + degrees(target) + "F.");
          return;
        }
      }
      throw new Error();
    } catch {
      setUncertain(true);
      setMessage("Change unconfirmed. Check the room reading before trying again.");
    } finally {
      setBusy(false);
    }
  }

  return <dialog ref={dialog} aria-labelledby="room-title" className="m-auto w-[min(92vw,380px)] rounded-3xl bg-slate-900 text-white backdrop:bg-black/75 border border-white/15 p-5"
    onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
    <form onSubmit={apply} className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="room-title" className="font-bold text-xl">{room.name}</h2>
        <button type="button" disabled={busy} className={button} aria-label="Close" onClick={() => close()}><X /></button>
      </div>
      <p className="text-center text-slate-300">Change heat from {degrees(room.target)}F to</p>
      <div className="flex items-center justify-between">
        <button type="button" className={button} aria-label="Decrease target" disabled={busy || uncertain || target - 1 < room.min} onClick={() => setTarget(target - 1)}><Minus /></button>
        <strong className="text-4xl text-orange-300">{degrees(target)}F</strong>
        <button type="button" className={button} aria-label="Increase target" disabled={busy || uncertain || target + 1 > room.max} onClick={() => setTarget(target + 1)}><Plus /></button>
      </div>
      {!uncertain && <>
        <input type="password" inputMode="numeric" autoComplete="off" aria-label="Admin PIN" placeholder="Admin PIN" value={pin}
          disabled={busy} className="w-full rounded-xl bg-black/25 text-center py-3 text-lg" onChange={e => setPin(e.target.value.replace(/\D/g, "").slice(0, 4))} />
        <div className="grid grid-cols-3 gap-2">
          {[1,2,3,4,5,6,7,8,9,"Clear",0,"Back"].map(key => <button key={key} type="button" disabled={busy} className={button}
            aria-label={String(key)} onClick={() => setPin(old => key === "Clear" ? "" : key === "Back" ? old.slice(0,-1) : (old + key).slice(0,4))}>
            {key === "Back" ? <Delete /> : key}
          </button>)}
        </div>
        <button className="min-h-12 w-full bg-orange-300 text-slate-950 font-bold rounded-xl disabled:opacity-40" disabled={busy || pin.length !== 4 || target === room.target}>
          Set heat to {degrees(target)}F
        </button>
      </>}
      <p role="status" className="text-center text-amber-200">{message}</p>
    </form>
  </dialog>;
}

export default function ClimateView() {
  const [rooms, setRooms] = useState(null);
  const [error, setError] = useState(false);
  const [change, setChange] = useState(null);
  const [notice, setNotice] = useState("");
  const sequence = useRef(0);
  const refresh = useCallback(async () => {
    const id = ++sequence.current;
    try {
      const res = await fetch(endpoint, { cache: "no-store", signal: AbortSignal.timeout(12000) });
      if (!res.ok) throw new Error();
      const data = await res.json();
      if (!Array.isArray(data.rooms) || id !== sequence.current) return;
      setRooms(data.rooms);
      setError(false);
      return data.rooms;
    } catch {
      if (id === sequence.current) setError(true);
    }
  }, []);
  useEffect(() => {
    if (change) return;
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => { clearInterval(timer); sequence.current++; };
  }, [refresh, change]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 6000);
    return () => clearTimeout(timer);
  }, [notice]);

  return <section className="mx-auto max-w-6xl space-y-4 text-white py-3" aria-label="Thermostats">
    <div className="flex items-center justify-between gap-3 rounded-2xl bg-slate-950/85 p-4">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Thermometer className="text-orange-300" />Climate</h2>
        <p className="text-sm mt-1 text-slate-300">Home Assistant · Refreshes every 15 seconds</p>
      </div>
      <button className={button} onClick={refresh} aria-label="Refresh temperatures"><RefreshCw size={20} /></button>
    </div>
    {error ? <p role="alert" className="bg-red-950 p-3 rounded-xl">Connection failed. Readings may be outdated. Controls paused.</p>
      : <p role="status" className="empty:hidden rounded-xl bg-slate-900 p-3">{notice || (!rooms ? "Checking thermostats…" : !rooms.length ? "No thermostats available." : "")}</p>}
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {rooms?.map(room => {
        const heating = room.action === "heating";
        const available = !error && room.editable;
        const step = delta => {
          const initial = Math.round(room.target) + delta;
          return <button type="button" className={button} disabled={!available || initial < room.min || initial > room.max}
            aria-label={(delta > 0 ? "Raise " : "Lower ") + room.name + " setpoint"}
            onClick={() => { setNotice(""); setChange({ room, initial }); }}>
            {delta > 0 ? <Plus /> : <Minus />}
          </button>;
        };
        return <article key={room.id} className="bg-slate-900/95 border border-white/15 rounded-3xl p-5 shadow-lg">
          <h3 className="font-bold text-xl">{room.name}</h3>
          <div className="flex items-center justify-between gap-2 my-4">
            <div><p className="text-sm text-slate-300">Room {room.unit}</p>
              <strong className="text-5xl tabular-nums">{degrees(room.current)}</strong></div>
            <span className={heating ? "flex gap-1 text-orange-300" : "text-slate-300"}>
              {heating && <Flame size={20} />}{room.mode === "heat" ? (heating ? "Heating" : room.action === "idle" ? "Idle" : "Heat") : room.mode}
            </span>
          </div>
          <div className="flex justify-between items-center gap-1 rounded-2xl bg-black/25 p-2">
            {step(-1)}
            <div className="text-center"><p className="text-sm text-slate-300">Setpoint</p><b className="text-2xl text-orange-200">{degrees(room.target)}</b></div>
            {step(1)}
          </div>
          <p className="mt-3 text-xs text-slate-300">{room.reported ? "Reported " + new Date(room.reported).toLocaleString([], {month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}) : "Report time unavailable"}</p>
        </article>;
      })}
    </div>
    <p className="flex gap-2 items-center bg-slate-950/85 p-3 rounded-xl text-sm"><Lock size={16}/>Use + or − to adjust heat. Confirm with the admin PIN. Off or unavailable rooms are read-only.</p>
    {change && <Adjust {...change} refresh={refresh} close={text => { setChange(null); setNotice(text || ""); }} />}
  </section>;
}
