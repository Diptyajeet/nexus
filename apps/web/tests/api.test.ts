import { describe, expect, it } from "vitest";
import { readError } from "@/lib/api";

describe("readError", () => {
  it("shows the server's own message", async () => {
    const error = await readError(Response.json({ detail: "Sign in to continue." }, { status: 401 }));
    expect(error).toMatchObject({ status: 401, message: "Sign in to continue." });
  });

  it("names the field that failed validation", async () => {
    const body = { detail: [{ loc: ["body", "email"], msg: "not a valid email" }] };
    expect((await readError(Response.json(body, { status: 422 }))).message).toBe("email: not a valid email");
  });

  it("copes with a body that is not JSON", async () => {
    expect((await readError(new Response("<html>", { status: 500 }))).message).toMatch(/could not be reached/);
  });
});
