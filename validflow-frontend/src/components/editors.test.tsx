import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { Action, Conditions } from "@/lib/types";
import { ActionEditor } from "./ActionEditor";
import { ConditionEditor } from "./ConditionEditor";
import { FeedbackProvider } from "./ui";

const seen = vi.fn();
const latest = () => seen.mock.lastCall?.[0];
function Conds({ start }: { start: Conditions }) {
  const [v, set] = useState(start);
  return <ConditionEditor value={v} onChange={(next) => { seen(next); set(next); }} />;
}
function Acts({ start }: { start: Action[] }) {
  const [v, set] = useState(start);
  return <FeedbackProvider><ActionEditor value={v} onChange={(next) => { seen(next); set(next); }} /></FeedbackProvider>;
}
const options = (el: HTMLElement) => within(el).getAllByRole("option").map((o) => o.textContent);

describe("ConditionEditor", () => {
  it("turns what is typed into a condition", async () => {
    const user = userEvent.setup();
    render(<Conds start={{ match: "all", items: [{ field: "extension", op: "in", value: [] }] }} />);
    await user.type(screen.getByLabelText("File types"), "pdf, docx");
    expect(latest()).toMatchObject({ items: [{ value: ["pdf", "docx"] }] });
    await user.selectOptions(screen.getByLabelText("What to check"), "Size");
    await user.clear(screen.getByLabelText("Size"));
    await user.type(screen.getByLabelText("Size"), "5");
    expect(latest()).toMatchObject({ items: [{ field: "size", value: 5 * 1024 }] });
    await user.selectOptions(screen.getByLabelText("Unit"), "GB");
    expect(latest()).toMatchObject({ items: [{ value: 5 * 1024 * 1024 }] });
  });
  it("keeps the right text when an earlier row is removed", async () => {
    const user = userEvent.setup();
    render(<Conds start={{ match: "all", items: [
      { field: "extension", op: "in", value: ["pdf"] }, { field: "extension", op: "in", value: ["png"] },
    ] }} />);
    await user.click(screen.getAllByRole("button", { name: /remove this file type/i })[0]);
    expect(screen.getByLabelText("File types")).toHaveValue("png");
  });
  it("warns when a rule would match everything", async () => {
    const user = userEvent.setup();
    render(<Conds start={{ match: "all", items: [{ field: "name", op: "contains", value: "x" }] }} />);
    await user.click(screen.getByRole("button", { name: /remove this name/i }));
    expect(screen.getByText("every file")).toBeInTheDocument();
  });
  it("adds a group that matches the other way", async () => {
    const user = userEvent.setup();
    render(<Conds start={{ match: "all", items: [] }} />);
    await user.click(screen.getByRole("button", { name: "Add group" }));
    expect(latest()).toMatchObject({ items: [{ match: "any", items: [{}, {}] }] });
  });
});

describe("ActionEditor", () => {
  it("only offers steps the engine accepts", async () => {
    const user = userEvent.setup();
    render(<Acts start={[{ type: "move", to: "~/a" }]} />);
    await user.click(screen.getByRole("button", { name: "Add step" }));
    expect(options(screen.getByLabelText("Step 1"))).not.toContain("Put in the bin");
    expect(options(screen.getByLabelText("Step 2"))).not.toContain("Move to");
    await user.selectOptions(screen.getByLabelText("Step 2"), "Put in the bin");
    expect(screen.queryByRole("button", { name: "Add step" })).toBeNull();
  });
  it("adds a detail to a folder path", async () => {
    const user = userEvent.setup();
    render(<Acts start={[{ type: "move", to: "~/Sites/" }]} />);
    await user.click(screen.getByRole("button", { name: "Website it came from", hidden: true }));
    expect(latest()).toEqual([{ type: "move", to: "~/Sites/{site}" }]);
  });
});
