import test from "node:test";
import assert from "node:assert/strict";
import { rooms, boardFor, readyForReview, stepsFor } from "./houseGigs.mjs";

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
  const gigs = [jobs[0], {...jobs[1], claimedBy:"a"}, {...jobs[2], completed:true, finishedDay:"today"}];
  assert.deepEqual(boardFor(gigs, "today")[0].jobs, []);
  assert.deepEqual(boardFor(gigs, "tomorrow")[0].jobs, [jobs[2]]);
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
