function job(icon, title, dollars, description, second, successCriteria) {
  return { icon, title, compensationType: "money", compensationAmount: dollars,
    expectedMinutes: dollars * 5, description, successCriteria, steps: [description, second, successCriteria] };
}

export const rooms = [
  { name: "Laundry", color: "#7dd3fc", jobs: [
    job("🧺", "Fold a basket", 3, "Pick one full basket of clean clothes.", "Fold each piece and stack by person.", "Deliver the stacks and return the empty basket."),
    job("🧦", "Match socks", 1, "Gather the clean socks from one load.", "Pair them up and set singles aside.", "Put pairs in drawers and singles in one spot."),
    job("🛁", "Put towels away", 2, "Find a clean load of towels.", "Fold towels and washcloths by size.", "Stack them neatly on the right shelves."),
  ] },
  { name: "Room cleaning", color: "#fda4af", jobs: [
    job("🛋️", "Living room reset", 3, "Bring cups and plates to the sink.", "Put away toys, books and remotes.", "Straighten cushions, fold blankets and clear the floor."),
    job("🍽️", "Clear the table", 1, "Take dishes to the sink.", "Wipe the tabletop with a damp cloth.", "Clear the crumbs and push in every chair."),
    job("🧹", "Sweep the kitchen", 2, "Pick up loose items from the floor.", "Sweep under the table and along the edges.", "Empty the dustpan and put the broom away."),
  ] },
  { name: "Organizing", color: "#fcd34d", jobs: [
    job("🧸", "Sort the toy area", 3, "Choose one messy play area.", "Group similar toys and put each group in its bin.", "Return bins to their spots and clear the floor."),
    job("👟", "Tidy the entryway", 1, "Pair the shoes by the door.", "Hang up loose coats and bags.", "Line up shoes and leave a clear path."),
    job("📚", "Organize a bookshelf", 2, "Collect stray books from one room.", "Group books by series or size.", "Stand them up with titles facing out and clear the floor."),
  ] },
];

const settingsId = "house-job-rules";
export const periods = { day: "Daily", week: "Weekly", month: "Monthly" };

export function ruleFor(job, templates = []) {
  const rule = templates.find(t => t.id === settingsId)?.rules?.[job.recurringId || job.title];
  return rule ?? {
    amount: job.compensationAmount,
    limit: job.title === "Fold a basket" ? 3 : 1,
    period: "day",
  };
}

export function updateRules(templates, changes) {
  const rules = { ...templates.find(t => t.id === settingsId)?.rules };
  for (const [title, values] of Object.entries(changes)) {
    const amount = Number(values.amount);
    const limit = Number(values.limit);
    if (!/^\d+(\.\d{1,2})?$/.test(String(values.amount)) || !Number.isSafeInteger(Math.round(amount * 100)) ||
        !/^\d+$/.test(String(values.limit)) || !Number.isSafeInteger(limit) ||
        !Object.hasOwn(periods, values.period)) {
      throw new Error("Use dollars and cents for pay and a whole number for claims.");
    }
    rules[title] = { amount, limit, period: values.period };
  }
  return [...templates.filter(t => t.id !== settingsId), { ...templates.find(t => t.id === settingsId), id: settingsId, title: "House job rules", rules }];
}

export const areas = [...rooms.map(room => room.name), "Other"];

export function recurringJobs(templates) {
  return templates.find(t => t.id === settingsId)?.customJobs || [];
}

// Original titles are already used by stored rules and older claims.
// Keep those keys fixed even when the displayed title or area changes.
export function builtInJobs(templates = []) {
  const edits = templates.find(t => t.id === settingsId)?.builtInEdits;
  return rooms.flatMap(room => room.jobs.map(job => ({
    ...job, area: room.name, ...edits?.[job.title], recurringId: job.title,
  })));
}

function withCustomJobs(templates, jobs) {
  return templates.map(t => t.id === settingsId ? { ...t, customJobs: jobs } : t);
}

export function saveRecurring(templates, draft) {
  const jobs = recurringJobs(templates);
  const title = draft.title.trim();
  const steps = draft.checklist.split(/\r?\n/).map(step => step.trim()).filter(Boolean);
  const expectedMinutes = Number(draft.expectedMinutes);
  if (!title || !steps.length) throw new Error("Enter a title and at least one checklist step.");
  if (!areas.includes(draft.area) || !Number.isSafeInteger(expectedMinutes) || expectedMinutes < 1) {
    throw new Error("Choose an area and enter a whole number of minutes.");
  }
  const originals = builtInJobs(templates);
  const isOriginal = originals.some(j => j.recurringId === draft.recurringId);
  if (!isOriginal && draft.recurringId && !jobs.some(j => j.recurringId === draft.recurringId)) {
    throw new Error("This job was removed on another screen. Cancel and add it again.");
  }
  const taken = [...originals, ...jobs].filter(j => j.recurringId !== draft.recurringId);
  if (taken.some(j => j.title.toLowerCase() === title.toLowerCase())) {
    throw new Error("Another recurring job already uses that title.");
  }

  // Keep a stable key across renames. The LAN dashboard can run outside a secure context.
  const recurringId = draft.recurringId || "custom-" + crypto.getRandomValues(new Uint32Array(4)).join("-");
  const job = {
    recurringId, title, area: draft.area, icon: draft.icon.trim() || "⭐", expectedMinutes,
    compensationType: "money", description: draft.description?.trim() ?? steps[0], successCriteria: steps.at(-1), steps,
  };
  const updated = updateRules(templates, { [recurringId]: draft.rule });
  if (isOriginal) {
    return updated.map(t => t.id === settingsId
      ? { ...t, builtInEdits: { ...t.builtInEdits, [recurringId]: job } }
      : t);
  }
  return withCustomJobs(updated, draft.recurringId
    ? jobs.map(j => j.recurringId === recurringId ? job : j)
    : [...jobs, job]);
}

export function removeRecurring(templates, recurringId) {
  const jobs = recurringJobs(templates);
  if (!jobs.some(job => job.recurringId === recurringId)) return templates;
  const updated = withCustomJobs(templates, jobs.filter(j => j.recurringId !== recurringId));
  return updated.map(t => {
    if (t.id !== settingsId) return t;
    const rules = { ...t.rules };
    delete rules[recurringId];
    return { ...t, rules };
  });
}

function matchesJob(gig, job) {
  if (gig.recurringId) return gig.recurringId === job.recurringId;
  if (gig.houseTitle) return gig.houseTitle === job.recurringId;
  if (job.recurringId.startsWith("custom-")) return false;
  const title = gig.title.trim().toLowerCase();
  return title === job.recurringId.toLowerCase() || title === job.title.toLowerCase();
}

function startDay(today, period) {
  if (period === "month") return today.slice(0, 7) + "-01";
  if (period !== "week") return today;
  // Date keys already represent local days. Use UTC arithmetic to avoid DST shifts.
  const date = new Date(today + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
  return date.toISOString().slice(0, 10);
}

export function boardFor(gigs, today, templates = []) {
  const jobs = [...recurringJobs(templates), ...builtInJobs(templates)];
  const groups = rooms.map(room => ({
    ...room, jobs: jobs.filter(j => j.area === room.name),
  }));
  const other = jobs.filter(j => j.area === "Other");
  if (other.length) groups.push({ name: "Other", color: "#c4b5fd", jobs: other });
  return groups.map(room => ({ ...room, jobs: room.jobs.flatMap(job => {
    const rule = ruleFor(job, templates);
    const start = startDay(today, rule.period);
    const used = gigs.filter(g => matchesJob(g, job)
      && (!g.completed || (g.finishedDay >= start && g.finishedDay <= today))).length;
    const remaining = rule.limit - used;
    return remaining > 0 ? [{ ...job, compensationAmount: rule.amount, remaining, period: rule.period }] : [];
  }) }));
}

export function releaseGig(gigs, id) {
  return gigs.flatMap(g => {
    if (g.id !== id || g.completed) return [g];
    // Let the board recreate this slot with the latest price and limit.
    if (g.recurringId || g.houseTitle || (g.source === "idea_bank" && rooms.some(r => r.jobs.some(j => j.title === g.title)))) return [];
    return [{ ...g, checked: [], claimedBy: null }];
  });
}

export function stepsFor(gig) {
  if (!gig) return [];
  return gig.steps || [gig.description, gig.successCriteria].filter(Boolean).concat("Check your work and put supplies away.");
}

export function readyForReview(gig, childId) {
  return Boolean(gig && childId && gig.claimedBy === childId && !gig.completed &&
    stepsFor(gig).every((_, i) => gig.checked?.includes(i)));
}
