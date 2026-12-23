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
  ingredients: { text: string; ingredient: string | null; qty: number; unit: string; prep: string | null; optional: boolean }[];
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
  throw new ApiError(typeof detail === "string" ? detail : OFFLINE);
}

const post = (path: string, body: object, signal?: AbortSignal) =>
  call(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

export const getKitchen = async (): Promise<Kitchen> => (await call("/api/kitchen")).json();

export const getRecipe = async (id: number): Promise<Recipe> =>
  (await call(`/api/recipes/${id}`)).json();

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
