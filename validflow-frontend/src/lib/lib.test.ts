import { afterEach, describe, expect, it, vi } from "vitest";
import { summarise } from "@/components/Shell";
import { api, ApiError, connect } from "./api";
import { bytes, count, dayLabel, fileName, parentPath, shortFolder } from "./format";
import { defaultCondition, describeAction, describeConditions, FIELDS } from "./rules";
import type { Entry, Field } from "./types";

describe("format", () => {
  it("shows sizes people recognise", () => {
    expect([0, 1023, 1024, 1536, 5 * 1024 ** 3].map(bytes)).toEqual(["0 bytes", "1023 bytes", "1 KB", "1.5 KB", "5 GB"]);
  });
  it("counts", () => {
    expect(count(1, "copy", "copies")).toBe("1 copy");
    expect(count(2, "copy", "copies")).toBe("2 copies");
  });
  it("handles Windows and Unix paths", () => {
    expect(fileName("C:\\Users\\me\\a.pdf")).toBe("a.pdf");
    expect(parentPath("/home/me/a.pdf")).toBe("/home/me");
    expect(shortFolder("C:\\Users\\me\\Documents\\Bills")).toBe("… / Documents / Bills");
    expect(shortFolder("~/Pictures")).toBe("~ / Pictures");
  });
  it("names days", () => {
    const now = new Date(2027, 0, 1, 12);
    expect(dayLabel(new Date(2027, 0, 1, 1).toISOString(), now)).toBe("Today");
    expect(dayLabel(new Date(2026, 11, 31, 23).toISOString(), now)).toBe("Yesterday");
  });
});

describe("rules in words", () => {
  it("describes nested conditions", () => {
    const name = (value: string) => ({ field: "name" as const, op: "contains", value });
    expect(
      describeConditions({
        match: "all",
        items: [{ field: "extension", op: "in", value: ["pdf", "docx"] }, { match: "any", items: [name("a"), name("b")] },
          { field: "size", op: "at_least", value: 10240 }],
      }),
    ).toBe("file type is pdf or docx and (name contains “a” or name contains “b”) and size is at least 10 MB");
    expect(describeConditions({ match: "all", items: [] })).toBe("any file");
  });
  it("describes patterns", () => {
    expect(describeAction({ type: "move", to: "~/Documents/Bills/{modified:%Y}" })).toBe("… / Bills / (date)");
    expect(describeAction({ type: "rename", template: "{modified:%Y-%m-%d} {name}{ext}" })).toBe("Rename: (date) (name)");
  });
  it("starts every kind of condition with an allowed comparison", () => {
    for (const field of Object.keys(FIELDS) as Field[]) {
      expect(FIELDS[field].ops).toHaveProperty(defaultCondition(field).op);
    }
  });
});

describe("notifications", () => {
  const entry = (name: string, status: "done" | "failed", trigger: Entry["trigger"] = "watch"): Entry => ({
    run_id: name, batch_id: "b", at: "", trigger, name, size: 1, can_undo: true,
    steps: [{ id: 1, action: "move", src: `/in/${name}`, dst: `/docs/Bills/${name}`, status, detail: null, rule: "R" }],
  });
  it("says what happened", () => {
    expect(summarise([entry("a.pdf", "done")])).toEqual({ title: "1 file sorted", body: "a.pdf → docs / Bills" });
    expect(summarise([entry("a", "done"), entry("b", "failed")])?.title).toBe("1 file sorted, 1 failed");
    expect(summarise([entry("b", "failed")])?.title).toBe("1 file couldn’t be sorted");
  });
  it("stays quiet about what the user did", () => {
    expect(summarise([entry("a", "done", "manual")])).toBeNull();
  });
});

describe("api", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("sends the token and shows the engine's message", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response('{"detail":"Choose a folder"}', { status: 422 }));
    vi.stubGlobal("fetch", fetch);
    connect("http://127.0.0.1:1", "secret");
    await expect(api.rules()).rejects.toThrow("Choose a folder");
    expect(fetch.mock.calls[0][1].headers.Authorization).toBe("Bearer secret");
  });
  it("explains an engine that is not there", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("x")));
    await expect(api.rules()).rejects.toBeInstanceOf(ApiError);
  });
});
