/** Everything the Cook screen asks the server for. Types match `backend/api/app.py`. */

export type Person = { name: string; diet: string; allergies: string[]; eating_today: boolean };

export type PantryItem = {
  id: number;
  name: string;
  ingredient: string | null;
  section: string | null;
  days_left: number | null;
};

export type Kitchen = {
  family: string;
  people: Person[];
  use_soon: PantryItem[];
  past_their_date: PantryItem[];
};

export type Bowl = {
  key: string;
  name: string;
  section: string;
  share_at_home: number;
  days_left: number | null;
};

export type Dish = {
  why: string;
  bowls: Bowl[];
  facts: {
    id: number;
    title: string;
    cuisine: string;
    minutes: { prep: number; cook: number; wait: number; total: number };
    label: string;
    notes: string[];
    missing: string[];
  };
};

export type Proposal = { number: number; text: string };

export type Reply = {
  reply: string;
  dishes: Dish[];
  warnings: string[];
  proposals: Proposal[];
  batch: string | null;
  limits: string[];
  tries: number;
  seconds: number;
  tokens: number;
};

export type Recipe = {
  servings: number;
  ingredients: {
    text: string;
    ingredient: string | null;
    qty: number;
    unit: string;
    prep: string | null;
    optional: boolean;
  }[];
  steps: { text: string; timer_seconds: number | null }[];
  tips: string[];
  storage: string;
};

/** How many things a tool returned, and how many recipes a check ruled out. */
export type Found = { tool: string; count: number; ruled_out: number };

export type StreamEvent =
  | { event: "step"; data: { tool: string } }
  | { event: "found"; data: Found }
  | { event: "checks"; data: Record<string, boolean> }
  | { event: "retry"; data: object }
  | { event: "answer"; data: Reply }
  | { event: "problem"; data: { message: string } };

export class ApiError extends Error {}

const OFFLINE = "The kitchen server is not answering. Check that it is running, then try again.";

async function call(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (problem) {
    if (problem instanceof DOMException && problem.name === "AbortError") throw problem;
    throw new ApiError(OFFLINE);
  }
  if (response.ok) return response;
  const body: unknown = await response.json().catch(() => null);
  const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
  if (typeof detail === "string") throw new ApiError(detail);
  throw new ApiError(response.status === 422 ? "Something in that is not valid. Check it and try again." : OFFLINE);
}

const post = (path: string, body: object, signal?: AbortSignal) =>
  call(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

export const getKitchen = async (): Promise<Kitchen> => (await call("/api/kitchen")).json();

const get = async <T>(path: string): Promise<T> => (await call(path)).json();

const send = async <T>(method: "POST" | "PUT" | "DELETE", path: string, body?: object): Promise<T> =>
  (
    await call(path, {
      method,
      ...(body && { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    })
  ).json();

/** What a change did. `batch` takes it back. */
export type Done = { message: string; batch: string | null };

export type Item = PantryItem & {
  qty: number;
  unit: string;
  place: Place;
  expires_on: string | null;
  expiry_is_estimate: boolean;
  status: "fresh" | "use soon" | "past its date" | "no date";
  low_stock: boolean;
};
export type Place = "room" | "fridge" | "freezer";

export type ReadItem = {
  text: string;
  name: string;
  qty: number | null;
  unit: string | null;
  unsure: string;
  verified: boolean;
  ingredient: string | null;
  section: string | null;
  place: Place;
  expires_on: string | null;
  rupees: number | null;
};
export type NewItem = { name: string; qty: number; unit: string; place?: Place };

export const readItems = (text: string, to: "pantry" | "list") =>
  send<ReadItem[]>("POST", "/api/read-items", { text, to });

export const getPantry = () => get<Item[]>("/api/pantry");
export const addToPantry = (items: NewItem[]) => send<Done>("POST", "/api/pantry", { items });
export const finishItem = (id: number, how: "used" | "wasted", qty: number) =>
  send<Done>("POST", `/api/pantry/${id}/finish`, { how, qty });

export type ListEntry = {
  id: number;
  name: string;
  qty: number;
  unit: string;
  estimated_rupees: number | null;
  ticked: boolean;
  verified: boolean;
};
export type Shopping = {
  list: {
    sections: { section: string; items: ListEntry[] }[];
    estimated_total_rupees: number;
    without_a_price: string[];
  };
  weekly_budget: number | null;
};

export const getShopping = () => get<Shopping>("/api/shopping");
export const addToShopping = (items: NewItem[]) =>
  send<Done>("POST", "/api/shopping", { items: items.map(({ name, qty, unit }) => ({ name, qty, unit })) });
export const tickItem = (id: number, ticked: boolean) => send<Done>("PUT", `/api/shopping/${id}`, { ticked });
export const removeFromShopping = (id: number) => send<Done>("DELETE", `/api/shopping/${id}`);
export const putAway = () => send<Done>("PUT", "/api/shopping-put-away");

export type Summary = Dish["facts"] & {
  spice: number;
  suitable: boolean;
  problems: string[];
  uses_soon: string[];
  family_rating: number | null;
  cooked_recently: boolean;
};
export type RecipeList = {
  recipes: (Summary & { bowls: Bowl[] })[];
  not_suitable: Summary[];
  checked_for: string[];
  cuisines: string[];
  meals: string[];
};
export type Filters = { query: string; cuisine: string; meal: string; max_minutes: string };
export type RecipePage = {
  recipe: Recipe & { summary: Summary };
  bowls: Bowl[];
  stars: { person: string; stars: number | null }[];
};

export const getRecipes = (filters: Filters) =>
  get<RecipeList>(`/api/recipes?${new URLSearchParams(Object.entries(filters).filter(([, value]) => value))}`);
export const getRecipePage = (id: number, servings?: number) =>
  get<RecipePage>(`/api/recipes/${id}${servings ? `?servings=${servings}` : ""}`);
export const getRecipe = async (id: number): Promise<Recipe> => (await getRecipePage(id)).recipe;
export const rate = (id: number, person: string, stars: number) =>
  send<Done>("POST", `/api/recipes/${id}/stars`, { person, stars });
export const buyMissing = (id: number) => send<Done>("PUT", `/api/recipes/${id}/missing-to-list`);

export type Member = { name: string; diet: string; allergies: string[]; eating_today: boolean };
export type Family = {
  name: string;
  weekly_budget: number | null;
  people: (Member & { id: number })[];
  diets: string[];
  allergens: string[];
  recipes: number;
  suitable: number;
};

export const getFamily = () => get<Family>("/api/family");
export const setBudget = (weekly_budget: number | null) => send<Family>("PUT", "/api/family", { weekly_budget });
export const addPerson = (person: Member) => send<Family>("POST", "/api/family/people", person);
export const changePerson = (id: number, person: Member) => send<Family>("PUT", `/api/family/people/${id}`, person);
export const removePerson = (id: number) => send<Family>("DELETE", `/api/family/people/${id}`);

export const approve = async (chat: string, batch: string, numbers: number[]) =>
  (await post("/api/approve", { chat, batch, numbers })).json() as Promise<{ message: string; saved: boolean }>;

export const undo = async (batch: string) =>
  (await post("/api/undo", { batch })).json() as Promise<{ lines: string[] }>;

/** Asks, and yields each event as it arrives. */
export async function* ask(chat: string, request: string, signal: AbortSignal): AsyncGenerator<StreamEvent> {
  const response = await post("/api/ask", { chat, request }, signal);
  let finished = false;
  for await (const event of readEvents(response.body!)) {
    finished ||= event.event === "answer" || event.event === "problem";
    yield event;
  }
  if (!finished) throw new ApiError("The connection was lost before the answer arrived. Please ask again.");
}

export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let waiting = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      waiting = (waiting + decoder.decode(value, { stream: !done })).replaceAll("\r\n", "\n");
      const blocks = waiting.split("\n\n");
      waiting = blocks.pop() ?? "";
      for (const block of blocks) {
        let event = "";
        const data: string[] = [];
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
        }
        // A block with no event is the server saying that it is still there.
        if (event && data.length) yield { event, data: JSON.parse(data.join("\n")) } as StreamEvent;
      }
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
