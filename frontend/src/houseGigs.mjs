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

export function boardFor(gigs, today) {
  const key = gig => gig.title.trim().toLowerCase();
  const occupied = new Set(gigs.filter(g => !g.completed || g.finishedDay === today).map(key));
  return rooms.map(room => ({ ...room, jobs: room.jobs.filter(g => !occupied.has(key(g))) }));
}

export function stepsFor(gig) {
  if (!gig) return [];
  return gig.steps || [gig.description, gig.successCriteria].filter(Boolean).concat("Check your work and put supplies away.");
}

export function readyForReview(gig, childId) {
  return Boolean(gig && childId && gig.claimedBy === childId && !gig.completed &&
    stepsFor(gig).every((_, i) => gig.checked?.includes(i)));
}
