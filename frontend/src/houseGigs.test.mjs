import test from "node:test";
import assert from "node:assert/strict";
import { builtInJobs, recurringJobs, saveRecurring, removeRecurring, rooms, boardFor, releaseGig, ruleFor, updateRules, readyForReview, stepsFor } from "./houseGigs.mjs";

const jobs = rooms.flatMap(r => r.jobs);
test("each area offers a quick job and two larger cash jobs", () => {
  assert.equal(new Set(jobs.map(j => j.title)).size, 9);
  for (const room of rooms) {
    assert.deepEqual(room.jobs.map(j => j.compensationAmount).sort(), [1,2,3]);
    assert.ok(room.jobs.some(j => j.expectedMinutes <= 5));
    assert.ok(room.jobs.every(j => j.compensationType === "money" && stepsFor(j).length === 3));
  }
});

test("posted, claimed and approved jobs stay out of today's suggestions", () => {
  const gigs = [jobs[0], {...jobs[1], claimedBy:"a"}, {...jobs[2], completed:true, finishedDay:"2026-12-16"}];
  const rules = updateRules([], { "Fold a basket": { limit: 1, amount: 3, period: "day" } });
  assert.deepEqual(boardFor(gigs, "2026-12-16", rules)[0].jobs, []);
  assert.deepEqual(boardFor(gigs, "2026-12-17", rules)[0].jobs.map(j => j.title), [jobs[2].title]);
});

test("review requires all steps, the same claimant and an unpaid job", () => {
  for (const job of [jobs[0], {title:"Existing job"}]) {
    const gig = {...job, claimedBy:"a", checked:stepsFor(job).map((_,i) => i)};
    assert.ok(readyForReview(gig,"a"));
    assert.ok(!readyForReview(gig,"b"));
    assert.ok(!readyForReview({...gig, completed:true},"a"));
    assert.ok(!readyForReview({...gig, checked: gig.checked.slice(1)},"a"));
  }
});

const basket = jobs[0];
const settings = (period, limit = 1) => updateRules([], {
  [basket.title]: { amount: "1.75", limit, period },
});
const available = (gigs, day, templates) =>
  boardFor(gigs, day, templates)[0].jobs.find(job => job.title === basket.title);
const paid = { ...basket, completed: true, finishedDay: "2026-12-27" };
const active = { ...basket, id: "sample", houseTitle: basket.title, claimedBy: "a" };

test("multiple baskets share one household allowance, including outstanding work", () => {
  assert.equal(available([active, paid], paid.finishedDay).remaining, 1);
  assert.equal(available([active, paid, paid], paid.finishedDay), undefined);
  assert.equal(available([active, paid], "2026-12-28").remaining, 2);
  assert.equal(available([active], paid.finishedDay, settings("day", 0)), undefined);
  assert.equal(available([active], paid.finishedDay, settings("day", 2)).compensationAmount, 1.75);
  assert.equal(active.compensationAmount, 3);
  assert.deepEqual(releaseGig([active, paid], "sample"), [paid]);
  assert.equal(releaseGig([{id:"x",title:"Extra",claimedBy:"b"}], "x")[0].claimedBy, null);
});

test("weekly and monthly limits reset on the local Monday and month boundary", () => {
  assert.equal(available([paid], paid.finishedDay, settings("week")), undefined);
  assert.equal(available([paid], "2026-12-28", settings("week")).remaining, 1);
  assert.equal(available([paid], "2026-12-31", settings("month")), undefined);
  assert.equal(available([paid], "2027-01-01", settings("month")).remaining, 1);
});

test("rule changes preserve unrelated templates and reject incomplete or fractional limits", () => {
  const extra = { id:"extra", title:"Extra" };
  const templates = updateRules([extra, ...settings("month")], {
    [jobs[1].title]: { amount:"0.25", limit:"4", period:"day" },
  });
  assert.deepEqual(templates[0], extra);
  assert.equal(ruleFor(basket, templates).period, "month");
  assert.equal(ruleFor(jobs[1], templates).amount, 0.25);
  for (const limit of ["", -1, 1.5]) assert.throws(() => settings("day",limit));
  assert.throws(() => settings("bad"));
  assert.throws(() => updateRules([], {x:{amount:1.234,limit:1,period:"day"}}));
});

const draft = {
  title: "Water plants", icon: "", area: "Other", expectedMinutes: "5",
  checklist: "Check soil\r\n\n Water dry pots \nPut can away",
  rule: { amount: "1.25", limit: "2", period: "week" },
};

test("custom checklists and pay survive built-in changes and weekly resets", () => {
  const created = saveRecurring(settings("month"), draft);
  const templates = updateRules(JSON.parse(JSON.stringify(created)), {
    [jobs[1].title]: {amount: 2, limit: 2, period: "day"},
  });
  assert.equal(ruleFor(basket, templates).period, "month");
  const offer = boardFor([], "2026-12-27", templates).at(-1).jobs[0];
  assert.equal(offer.compensationAmount, 1.25);
  assert.deepEqual(stepsFor(offer), ["Check soil", "Water dry pots", "Put can away"]);
  const claim = {...offer, id:"c", claimedBy:"a", checked:[0,1]};
  assert.ok(!readyForReview(claim, "a"));
  assert.ok(readyForReview({...claim, checked:[0,1,2]}, "a"));
  const completed = {...claim, completed:true, finishedDay:"2026-12-27"};
  assert.equal(boardFor([claim, completed], "2026-12-27", templates).at(-1).jobs.length, 0);
  assert.equal(boardFor([claim, completed], "2026-12-28", templates).at(-1).jobs[0].remaining, 1);
});

test("rename, move, pause and retire preserve current claims and original terms", () => {
  const templates = saveRecurring([], draft);
  const claim = {...boardFor([], "2026-12-27", templates).at(-1).jobs[0], id:"c", claimedBy:"a"};
  const edit = {...draft, recurringId:claim.recurringId, area:"Organizing", title:"Plant care",
    checklist:"New step", rule:{...draft.rule,amount:3}};
  const next = saveRecurring(templates, edit);
  const offer = boardFor([claim], "2026-12-27", next)[2].jobs[0];
  assert.equal(offer.title, edit.title);
  assert.equal(offer.remaining, 1);
  assert.equal(offer.compensationAmount, 3);
  assert.equal(claim.compensationAmount, 1.25);
  assert.equal(claim.steps.length, 3);
  const paused = saveRecurring(next, {...edit,rule:{...edit.rule,limit:0}});
  assert.equal(boardFor([], "2026-12-27", paused)[2].jobs.length, 3);
  assert.equal(recurringJobs(removeRecurring(next, claim.recurringId)).length, 0);
  assert.deepEqual(releaseGig([claim], claim.id), []);
});

test("recurring gigs require distinct titles, whole minutes and a nonempty checklist", () => {
  const templates = saveRecurring([], draft);
  for (const change of [{title:" "}, {title:" WATER plants "}, {title:basket.title},
    {checklist:" \n "}, {expectedMinutes:1.5}, {area:"unknown"}]) {
    assert.throws(() => saveRecurring(templates, {...draft,...change}));
  }
});

test("all nine originals support full edits that survive reloads and later changes to pay", () => {
  let templates = saveRecurring([], { ...draft, description: "Independent custom description" });
  const originals = builtInJobs(templates);
  assert.equal(originals.length, 9);
  for (const [i, job] of originals.entries()) {
    templates = saveRecurring(templates, {
      ...job, title: "Revised " + i, area: "Other", icon: "🪴", expectedMinutes: 5 + i,
      description: "Overview " + i, checklist: "First\nSecond\nThird\nLast",
      rule: { amount: i + 1, period: "week", limit: 2 },
    });
  }
  templates = updateRules(JSON.parse(JSON.stringify(templates)), {
    [basket.title]: { amount: 7.25, period: "month", limit: 4 },
  });
  const board = boardFor([], "2026-12-27", templates);
  const offers = board.at(-1).jobs;
  assert.equal(offers.length, 10);
  assert.equal(offers[0].description, "Independent custom description");
  for (const [i, job] of offers.slice(1).entries()) {
    assert.equal(job.title, "Revised " + i);
    assert.equal(job.description, "Overview " + i);
    assert.equal(job.icon, "🪴");
    assert.equal(job.expectedMinutes, 5 + i);
    assert.deepEqual(stepsFor(job), ["First", "Second", "Third", "Last"]);
    assert.equal(job.compensationAmount, i ? i + 1 : 7.25);
    assert.equal(job.remaining, i ? 2 : 4);
    assert.equal(job.period, i ? "week" : "month");
  }
});

test("old and new claims keep counting through repeated built-in renames", () => {
  const original = builtInJobs()[0];
  const edit = { ...original, title: "First rename", rule: ruleFor(original), checklist: "Updated" };
  const saved = saveRecurring([], edit);
  const old = { ...basket, houseTitle: basket.title, claimedBy: "one" };
  const first = boardFor([old, paid], paid.finishedDay, saved)[0].jobs[0];
  assert.equal(first.remaining, 1);
  const newer = { ...first, claimedBy: "two", houseTitle: first.title };
  const renamed = saveRecurring(saved, { ...edit, title: "Second rename", checklist: "Changed again" });
  const board = boardFor([old, paid, newer], paid.finishedDay, renamed);
  assert.ok(!board[0].jobs.some(j => j.recurringId === basket.title));
  assert.deepEqual(newer.steps, ["Updated"]);
  assert.deepEqual(old.steps, basket.steps);
  assert.throws(() => saveRecurring(renamed, { ...draft, title: "second RENAME" }));
  assert.throws(() => saveRecurring(renamed, { ...edit, checklist: " " }));
});
