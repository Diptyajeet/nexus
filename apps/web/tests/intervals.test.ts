import { expect, it } from "vitest";
import { describeInterval } from "@/lib/intervals";

it.each([
  [10 / 1440, "10 minutes"],
  [1, "1 day"],
  [6, "6 days"],
  [15, "2 weeks"],
  [90, "3 months"],
])("describes %f days", (days, text) => {
  expect(describeInterval(days)).toBe(text);
});
