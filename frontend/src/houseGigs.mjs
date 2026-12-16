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
  const rule = templates.find(t => t.id === settingsId)?.rules?.[job.title];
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
  return [...templates.filter(t => t.id !== settingsId), { id: settingsId, title: "House job rules", rules }];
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
  return rooms.map(room => ({ ...room, jobs: room.jobs.flatMap(job => {
    const rule = ruleFor(job, templates);
    const start = startDay(today, rule.period);
    const used = gigs.filter(g => (g.houseTitle || g.title).trim().toLowerCase() === job.title.toLowerCase()
      && (!g.completed || (g.finishedDay >= start && g.finishedDay <= today))).length;
    const remaining = rule.limit - used;
    return remaining > 0 ? [{ ...job, compensationAmount: rule.amount, remaining, period: rule.period }] : [];
  }) }));
}

export function releaseGig(gigs, id) {
  return gigs.flatMap(g => {
    if (g.id !== id || g.completed) return [g];
    // Let the board recreate this slot with the latest price and limit.
    if (g.houseTitle || (g.source === "idea_bank" && rooms.some(r => r.jobs.some(j => j.title === g.title)))) return [];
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
