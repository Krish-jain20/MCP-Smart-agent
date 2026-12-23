import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { Shell } from "../components/Shell";
import { Cook } from "./Cook";

const KITCHEN = {
  family: "Test",
  people: [
    { name: "Arjun", diet: "any", allergies: ["peanut"], eating_today: true },
    { name: "Meera", diet: "veg", allergies: [], eating_today: false },
  ],
  use_soon: [{ id: 1, name: "Spinach", ingredient: "spinach", section: "vegetables", days_left: 1 }],
  past_their_date: [],
};

const dish = (id: number, title: string) => ({
  why: `Why ${title}`,
  bowls: [
    { key: "ajwain", name: "Ajwain", section: "spices", share_at_home: 0, days_left: null },
    { key: "curd", name: "Curd", section: "dairy and eggs", share_at_home: 1, days_left: 2 },
  ],
  facts: {
    id,
    title,
    cuisine: "West Indian",
    label: "Draft, not tested",
    notes: [],
    missing: ["Ajwain"],
    minutes: { prep: 10, cook: 20, wait: 480, total: 510 },
  },
});

const REPLY = {
  reply: "Here you go",
  dishes: [dish(1, "Methi thepla"), dish(2, "Tomato rasam")],
  warnings: [],
  proposals: [
    { number: 1, text: "Add to the shopping list: Ajwain, 1 g" },
    { number: 2, text: "Add to the shopping list: Cumin, 2 g" },
  ],
  batch: "b-1",
  limits: ["30 minutes"],
  tries: 2,
  seconds: 2.5,
  tokens: 4000,
};

let answers: Record<string, () => Response | Promise<Response>>;
const calls: { path: string; body: any }[] = [];
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const events = (...list: [string, unknown][]) =>
  new Response(": ping\n\n" + list.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(""));

beforeEach(() => {
  window.history.replaceState(null, "", "/cook");
  calls.length = 0;
  window.matchMedia = vi.fn().mockReturnValue({
    matches: true,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
  });
  Element.prototype.scrollIntoView = vi.fn();
  answers = {
    "/api/kitchen": () => json(KITCHEN),
    "/api/ask": () =>
      events(
        ["step", { tool: "search_recipes" }],
        ["found", { tool: "search_recipes", count: 0, ruled_out: 0 }],
        ["step", { tool: "search_recipes" }],
        ["found", { tool: "search_recipes", count: 9, ruled_out: 4 }],
        ["checks", { allergens: false, diet: true }],
        ["retry", {}],
        ["checks", { allergens: true, diet: true }],
        ["answer", REPLY],
      ),
    "/api/approve": () => json({ message: "Saved. You can undo this.", saved: true }),
    "/api/undo": () => json({ lines: [] }),
  };
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    calls.push({ path, body: init?.body ? JSON.parse(String(init.body)) : null });
    return answers[path]!();
  });
});

async function askSomething() {
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  await userEvent.type(screen.getByLabelText("Your request"), "Dinner?{Enter}");
  await screen.findByText("Here you go");
}

test("shows who is eating and what to use soon", async () => {
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  expect(await screen.findByText(/no peanut/)).toBeInTheDocument();
  expect(screen.queryByText("Meera")).not.toBeInTheDocument();
  expect(screen.getByText(/Spinach: at home, 1 day left, an estimate/)).toBeInTheDocument();
});

test("shows each step, the failed check and the retry, then the dish", async () => {
  await askSomething();
  expect(screen.getByText("Searched recipes for everyone eating, 2 times")).toBeInTheDocument();
  const found = screen.getByText(/to choose from/);
  expect(found).toHaveTextContent(/9 to choose from, .*4 ruled out/);
  expect(screen.getByText("did not pass")).toBeInTheDocument();
  expect(screen.getByText(/choosing again/)).toBeInTheDocument();
  expect(screen.getAllByText("Draft, not tested", { exact: false })).toHaveLength(2);
  expect(screen.getAllByText(/Includes 8 h of waiting/)).toHaveLength(2);
  expect(screen.getByText(/Keeping to: 30 minutes/)).toBeInTheDocument();
  expect(screen.getByText("Ajwain: to buy")).toBeInTheDocument();
});

test("motion can be paused, and stays paused", async () => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  localStorage.clear();
  const { unmount } = render(
    <Shell>
      <Cook />
    </Shell>,
  );
  await userEvent.click(screen.getAllByRole("button", { name: "Pause motion" })[0]!);
  unmount();
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  expect(screen.getAllByRole("button", { name: "Play motion" })[0]).toBeInTheDocument();
});

test("saves only what is ticked, and only after the button", async () => {
  await askSomething();
  expect(calls.some((c) => c.path === "/api/approve")).toBe(false);
  await userEvent.click(screen.getByRole("checkbox", { name: /Cumin/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save 1 change" }));
  await screen.findByRole("heading", { name: "Saved" });
  expect(calls.find((c) => c.path === "/api/approve")?.body).toMatchObject({ batch: "b-1", numbers: [1] });
  const card = screen.getByRole("region", { name: "Changes to approve" });
  expect(within(card).queryByText(/Cumin/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  await screen.findByRole("heading", { name: /Undone/ });
});

test("a failed save can be tried again", async () => {
  await askSomething();
  answers["/api/approve"] = () => json({ detail: "The kitchen's data cannot be reached right now." }, 503);
  await userEvent.click(screen.getByRole("button", { name: "Save 2 changes" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("cannot be reached");
  expect(screen.getByRole("button", { name: "Save 2 changes" })).toBeEnabled();
});

test("an earlier approval closes when something else is asked", async () => {
  await askSomething();
  await userEvent.type(screen.getByLabelText("Your request"), "Something else{Enter}");
  expect(await screen.findByText("Not saved, because you asked something else")).toBeInTheDocument();
});

test("says so when the server is down, and can try again", async () => {
  answers["/api/kitchen"] = () => Promise.reject(new TypeError("down"));
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("not answering");
  answers["/api/kitchen"] = () => json(KITCHEN);
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
});

test("a lost connection is not shown as an answer", async () => {
  answers["/api/ask"] = () => events(["step", { tool: "search_recipes" }]);
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  await userEvent.type(screen.getByLabelText("Your request"), "Dinner?{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("connection was lost");
  expect(screen.getByRole("button", { name: "Ask" })).toBeInTheDocument();
});

test("text from the model is never treated as HTML", async () => {
  answers["/api/ask"] = () => events(["answer", { ...REPLY, reply: "<img src=x onerror=alert(1)>" }]);
  render(
    <Shell>
      <Cook />
    </Shell>,
  );
  await userEvent.type(screen.getByLabelText("Your request"), "Hi{Enter}");
  expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  expect(document.querySelector("img[onerror]")).toBeNull();
});
