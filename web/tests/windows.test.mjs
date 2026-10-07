// Tests for the browse-window logic. Run with `npm test` (uses Node's built-in test runner and type stripping).
import assert from "node:assert/strict";
import test from "node:test";
import { buildWindows, isView, windowFor, windowLabel } from "../lib/windows.ts";

// A few game days across a month boundary: Wed Oct 21 2026 is the season's first day.
const dates = ["2026-10-21", "2026-10-22", "2026-10-23", "2026-10-25", "2026-10-26", "2026-10-31", "2026-11-01", "2026-11-03"];

test("day windows are one per game day", () => {
  const w = buildWindows(dates, "day");
  assert.equal(w.length, dates.length);
  assert.deepEqual(w[0], { view: "day", start: "2026-10-21", end: "2026-10-21", dates: ["2026-10-21"] });
});

test("multi-day blocks start at the first game day and never overlap", () => {
  const two = buildWindows(dates, "2day");
  assert.deepEqual(two.map((w) => w.start), ["2026-10-21", "2026-10-23", "2026-10-25", "2026-10-31", "2026-11-02"]);
  assert.deepEqual(two[0].dates, ["2026-10-21", "2026-10-22"]);
  assert.equal(two[0].end, "2026-10-22");
  const three = buildWindows(dates, "3day");
  assert.deepEqual(three.map((w) => w.start), ["2026-10-21", "2026-10-24", "2026-10-30", "2026-11-02"]);
  assert.deepEqual(three[1].dates, ["2026-10-25", "2026-10-26"]);
  // Every game day lands in exactly one block.
  for (const view of ["2day", "3day"]) {
    const all = buildWindows(dates, view).flatMap((w) => w.dates);
    assert.deepEqual(all, dates);
  }
});

test("weeks run Monday to Sunday", () => {
  const w = buildWindows(dates, "week");
  assert.deepEqual(w.map((x) => x.start), ["2026-10-19", "2026-10-26", "2026-11-02"]);
  assert.equal(w[0].end, "2026-10-25");
  assert.deepEqual(w[0].dates, ["2026-10-21", "2026-10-22", "2026-10-23", "2026-10-25"]); // Sunday the 25th is in the first week
  assert.deepEqual(w[1].dates, ["2026-10-26", "2026-10-31", "2026-11-01"]);
});

test("months are calendar months, including a 30-day and a leap-year February", () => {
  const w = buildWindows(dates, "month");
  assert.deepEqual(w.map((x) => [x.start, x.end]), [["2026-10-01", "2026-10-31"], ["2026-11-01", "2026-11-30"]]);
  const feb = buildWindows(["2028-02-10"], "month")[0];
  assert.equal(feb.end, "2028-02-29");
});

test("the season view is one window holding every day", () => {
  const w = buildWindows(dates, "season");
  assert.equal(w.length, 1);
  assert.equal(w[0].start, "all");
  assert.deepEqual(w[0].dates, dates);
  assert.equal(w[0].end, "2026-11-03");
});

test("windowFor finds the window holding a date, or the nearest earlier one", () => {
  const w = buildWindows(dates, "week");
  assert.equal(windowFor(w, "2026-10-23").start, "2026-10-19");
  assert.equal(windowFor(w, "2026-11-01").start, "2026-10-26");
  assert.equal(windowFor(w, "2026-12-25").start, "2026-11-02"); // after the last window: the last one
  assert.equal(windowFor(w, "2026-01-01").start, "2026-10-19"); // before the first: the first one
  assert.equal(windowFor([], "2026-10-23"), undefined);
});

test("no game days means no windows, and unsorted input is handled", () => {
  assert.deepEqual(buildWindows([], "week"), []);
  assert.deepEqual(buildWindows([...dates].reverse(), "week").map((x) => x.start), ["2026-10-19", "2026-10-26", "2026-11-02"]);
});

test("labels and view validation", () => {
  const month = buildWindows(dates, "month")[0];
  assert.equal(windowLabel(month, "2026-27"), "October 2026");
  assert.equal(windowLabel(buildWindows(dates, "week")[0], "2026-27"), "Week of Oct 19");
  assert.equal(windowLabel(buildWindows(dates, "season")[0], "2026-27"), "2026-27 season");
  assert.equal(windowLabel(buildWindows(dates, "3day")[0], "2026-27"), "Oct 21 to Oct 23");
  assert.ok(isView("2day") && !isView("fortnight"));
});
