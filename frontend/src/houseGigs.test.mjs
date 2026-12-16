import test from "node:test";
import assert from "node:assert/strict";
import { rooms, boardFor, releaseGig, ruleFor, updateRules, readyForReview, stepsFor } from "./houseGigs.mjs";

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
