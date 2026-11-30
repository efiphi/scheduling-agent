import { describe, expect, it } from "vitest";

import { failure } from "./httpSource";

const respond = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

describe("refused requests", () => {
  it("keeps the server's explanation (E13)", async () => {
    const refusal = { code: "expired", title: "הפעולה פגה", detail: "d", rule: "r", threat: "E7" };
    expect(await failure(respond(409, { detail: refusal }))).toEqual({ ok: false, reason: "expired", refusal });
  });

  it("accepts a plain code", async () => {
    expect(await failure(respond(401, { detail: "login again" }))).toEqual({ ok: false, reason: "login again" });
  });

  it("never treats an odd body as an explanation", async () => {
    expect(await failure(respond(500, { detail: { code: 1 } }))).toEqual({ ok: false, reason: "500" });
    expect(await failure(new Response("not json", { status: 502 }))).toEqual({ ok: false, reason: "502" });
  });
});
