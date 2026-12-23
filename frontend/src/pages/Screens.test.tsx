import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Item } from "../lib/api";
import { kitchenAmount } from "../lib/words";
import { grouped } from "./Pantry";
import { asMessage } from "./Shopping";

const item = (id: number, name: string, days_left: number | null, extra = {}): Item => ({
  id,
  name,
  days_left,
  ingredient: name.toLowerCase(),
  section: "vegetables",
  qty: 250,
  unit: "g",
  place: "fridge",
  expires_on: null,
  expiry_is_estimate: true,
  low_stock: false,
  status: days_left === null ? "no date" : days_left < 0 ? "past its date" : days_left <= 3 ? "use soon" : "fresh",
  ...extra,
});

const summary = (id: number, title: string, suitable: boolean) => ({
  id,
  title,
  suitable,
  cuisine: "West Indian",
  label: "Draft, not tested",
  notes: [],
  missing: ["Ajwain"],
  spice: 1,
  minutes: { prep: 10, cook: 20, wait: 0, total: 30 },
  uses_soon: [],
  family_rating: null,
  cooked_recently: false,
  problems: suitable ? [] : ["Arjun: contains peanut"],
});
const FAMILY = {
  name: "Test",
  weekly_budget: 2500,
  diets: ["any", "veg"],
  allergens: ["dairy", "peanut"],
  recipes: 50,
  suitable: 12,
  people: [
    { id: 1, name: "Arjun", diet: "any", allergies: ["peanut"], eating_today: true },
    { id: 2, name: "Meera", diet: "veg", allergies: [], eating_today: true },
  ],
};
const entry = (id: number, name: string, ticked: boolean, rupees: number | null = 40) => ({
  id,
  name,
  qty: 1000,
  unit: "g",
  ticked,
  verified: true,
  estimated_rupees: rupees,
});
const LIST = (ticked: boolean) => ({
  weekly_budget: 2500,
  list: {
    sections: [{ section: "vegetables", items: [entry(1, "Onion", ticked), entry(2, "Ajwain", false, null)] }],
    estimated_total_rupees: 40,
    without_a_price: ["Ajwain"],
  },
});

let answers: Record<string, () => Response | Promise<Response>>;
const calls: { key: string; body: any }[] = [];
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const DONE = { message: "Done it.", batch: "b-1" };

beforeEach(() => {
  calls.length = 0;
  window.matchMedia = vi.fn().mockReturnValue({ matches: true, addEventListener() {}, removeEventListener() {} });
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
  answers = {
    "GET /api/kitchen": () => json({ family: "Test", people: [], use_soon: [], past_their_date: [] }),
    "GET /api/pantry": () => json([item(1, "Spinach", 1), item(2, "Tofu", -2)]),
    "GET /api/shopping": () => json(LIST(false)),
    "GET /api/family": () => json(FAMILY),
    "GET /api/recipes?": () =>
      json({
        recipes: [{ ...summary(1, "Methi thepla", true), bowls: [] }],
        not_suitable: [summary(2, "Poha", false)],
        checked_for: ["Arjun"],
        cuisines: ["West Indian"],
        meals: ["dinner"],
      }),
    "POST /api/undo": () => json({ lines: [] }),
  };
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : null });
    return (answers[key] ?? (() => json({ detail: `No answer for ${key}` }, 404)))();
  });
});

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}
const sent = (key: string) => calls.filter((c) => c.key === key).map((c) => c.body);

test("typed food is shown for checking, and only added after the button", async () => {
  open("/pantry");
  await screen.findByRole("button", { name: /Spinach.*250 g/ });
  const line = {
    text: "",
    name: "Rice",
    qty: 1,
    unit: "kg",
    unsure: "",
    verified: true,
    ingredient: "rice",
    section: "x",
    place: "room",
    expires_on: null,
    rupees: null,
  };
  answers["POST /api/read-items"] = () =>
    json([line, { ...line, name: "Milk", qty: null, unit: null, unsure: "How much is it?" }]);
  answers["POST /api/pantry"] = () => json(DONE);
  await userEvent.type(screen.getByLabelText("Add food"), "1 kg rice and milk{Enter}");
  expect(await screen.findByText("How much is it?")).toBeInTheDocument();
  const add = screen.getByRole("button", { name: "Add to the kitchen" });
  expect(add).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Amount of Milk"), "2");
  await userEvent.selectOptions(screen.getByLabelText("Unit for Milk"), "litre");
  expect(sent("POST /api/pantry")).toEqual([]);
  await userEvent.click(add);
  expect(sent("POST /api/pantry")[0].items).toEqual([
    { name: "Rice", qty: 1, unit: "kg", place: "room" },
    { name: "Milk", qty: 2, unit: "litre", place: "room" },
  ]);
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(sent("POST /api/undo")).toEqual([{ batch: "b-1" }]);
});

test("food past its date is apart, and part of an item can be used", async () => {
  open("/pantry");
  expect(await screen.findByText(/do not cook with these/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Spinach.*250 g/ }));
  const amount = screen.getByLabelText(/^Amount/);
  await userEvent.clear(amount);
  await userEvent.type(amount, "900");
  expect(screen.getByRole("button", { name: "Used it" })).toBeDisabled();
  await userEvent.clear(amount);
  await userEvent.type(amount, "100");
  answers["POST /api/pantry/1/finish"] = () => json(DONE);
  await userEvent.click(screen.getByRole("button", { name: "Used it" }));
  expect(sent("POST /api/pantry/1/finish")).toEqual([{ how: "used", qty: 100 }]);
});

test("ticking offers to put things away", async () => {
  open("/shopping");
  answers["PUT /api/shopping/1"] = () => {
    answers["GET /api/shopping"] = () => json(LIST(true));
    return json({ message: "", batch: "b" });
  };
  answers["PUT /api/shopping-put-away"] = () => json(DONE);
  expect(await screen.findByText(/No price for Ajwain, so the total is too low/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("checkbox", { name: /Onion/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Put 1 thing in the kitchen" }));
  expect(await screen.findByText("Done it.")).toBeInTheDocument();
});

test("the shared list leaves out what is bought and calls the price an estimate", () => {
  const text = asMessage(LIST(true));
  expect(text).not.toContain("Onion");
  expect(text).toContain("- Ajwain, 1 kg");
  expect(text).toContain("(estimate)");
});

test("recipes that do not suit are never among the suggestions", async () => {
  open("/recipes");
  expect(await screen.findByRole("link", { name: /Methi thepla/ })).toHaveAttribute("href", "/recipes/1");
  expect(screen.queryByRole("link", { name: /Poha/ })).not.toBeInTheDocument();
  expect(screen.getByText("Arjun: contains peanut")).toBeInTheDocument();
});

test("a recipe that does not suit cannot be planned", async () => {
  const recipe = { servings: 4, ingredients: [], steps: [], tips: [], storage: "" };
  const page = (ok: boolean) =>
    json({ recipe: { ...recipe, summary: summary(1, "Poha", ok) }, bowls: [], stars: [{ person: "Arjun", stars: 3 }] });
  answers["GET /api/recipes/1"] = () => page(false);
  open("/recipes/1");
  expect(await screen.findByText("This does not suit everyone eating today")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Plan this for today" })).not.toBeInTheDocument();
  answers["POST /api/recipes/1/stars"] = () => json(DONE);
  const stars = screen.getByRole("group", { name: "Stars from Arjun" });
  await userEvent.click(within(stars).getByRole("button", { name: "5 of 5" }));
  expect(sent("POST /api/recipes/1/stars")).toEqual([{ person: "Arjun", stars: 5 }]);
});

test("planning a recipe asks the agent once, and the chat is kept", async () => {
  const recipe = { servings: 4, ingredients: [], steps: [], tips: [], storage: "" };
  answers["GET /api/recipes/1"] = () =>
    json({ recipe: { ...recipe, summary: summary(1, "Dal", true) }, bowls: [], stars: [] });
  answers["POST /api/ask"] = () => new Response('event: problem\ndata: {"message":"Try later"}\n\n');
  open("/recipes/1");
  await userEvent.click(await screen.findByRole("button", { name: "Plan this for today" }));
  expect(await screen.findByText("Try later")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("link", { name: "Pantry" }));
  await userEvent.click(screen.getByRole("link", { name: "Cook" }));
  expect(screen.getByText("Try later")).toBeVisible();
  expect(sent("POST /api/ask").map((b) => b.request)).toEqual(["Let's make Dal"]);
});

test("an allergy changes only after Save, and removing someone is asked twice", async () => {
  answers["PUT /api/family/people/1"] = () => json({ ...FAMILY, suitable: 9 });
  answers["DELETE /api/family/people/1"] = () => json({ ...FAMILY, people: FAMILY.people.slice(1) });
  open("/family");
  await userEvent.click(await screen.findByRole("button", { name: "Change Arjun" }));
  await userEvent.click(screen.getByRole("button", { name: "Dairy" }));
  expect(sent("PUT /api/family/people/1")).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(sent("PUT /api/family/people/1")).toEqual([
    { name: "Arjun", diet: "any", allergies: ["peanut", "dairy"], eating_today: true },
  ]);
  await userEvent.click(await screen.findByRole("button", { name: "Change Arjun" }));
  await userEvent.click(screen.getByRole("button", { name: "Remove" }));
  expect(sent("DELETE /api/family/people/1")).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "Remove Arjun" }));
  await waitFor(() => expect(screen.queryByText("Arjun")).not.toBeInTheDocument());
});

test("every screen says so when the server is down", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("down")));
  open("/pantry");
  for (const path of ["/pantry", "/shopping", "/recipes", "/family", "/recipes/1"]) {
    act(() => {
      window.history.pushState(null, "", path);
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("not answering");
  }
});

test("the landing page leads to the sample kitchen, and an unknown page is not blank", async () => {
  open("/");
  await userEvent.click(screen.getAllByRole("link", { name: "Try the sample kitchen" })[0]!);
  expect(await screen.findByLabelText("Your request")).toBeInTheDocument();
  act(() => {
    window.history.pushState(null, "", "/nowhere");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  expect(screen.getByText("This page does not exist.")).toBeInTheDocument();
});

test("what needs attention comes first", () => {
  const groups = grouped([item(1, "Rice", 90, { section: "grains" }), item(2, "Tofu", -1), item(3, "Milk", 2)]);
  expect(groups.map(([name]) => name)).toEqual(["Past the estimated date", "Use soon", "Grains"]);
  expect([kitchenAmount(1500, "g"), kitchenAmount(250, "ml"), kitchenAmount(1, "piece")]).toEqual([
    "1.5 kg",
    "250 ml",
    "1 piece",
  ]);
});
