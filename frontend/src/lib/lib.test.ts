import { expect, test } from "vitest";

import { twoLines } from "../components/Thali";
import { readEvents, type StreamEvent } from "./api";
import { steady, wallFor } from "./look";
import { amount, ingredientName, mealAt, minutes, useBy } from "./words";

test("events survive being cut anywhere, even inside a Hindi letter", async () => {
  const bytes = new TextEncoder().encode(
    'event: problem\r\ndata: {"message":"दही नहीं"}\r\n\r\n: ping\r\n\r\nevent: retry\r\ndata: {}\r\n\r\n',
  );
  for (const size of [1, 2, 3, 7, 1000]) {
    const body = new ReadableStream<Uint8Array>({
      start(control) {
        for (let i = 0; i < bytes.length; i += size) control.enqueue(bytes.slice(i, i + size));
        control.close();
      },
    });
    const seen: StreamEvent[] = [];
    for await (const event of readEvents(body)) seen.push(event);
    expect(seen).toEqual([
      { event: "problem", data: { message: "दही नहीं" } },
      { event: "retry", data: {} },
    ]);
  }
});

test("words", () => {
  expect([minutes(0), minutes(30), minutes(60), minutes(510)]).toEqual(["0 min", "30 min", "1 h", "8 h 30 min"]);
  expect([amount(0.5, "piece"), amount(1000, "g"), amount(1.25, "g")]).toEqual(["0.5", "1000 g", "1.3 g"]);
});

test("bowl names fit on two short lines", () => {
  expect(twoLines("Rice, short or medium grain")).toEqual(["Rice"]);
  expect(twoLines("Fenugreek leaves")).toEqual(["Fenugreek", "leaves"]);
  expect(twoLines("Split yellow moong dal").length).toBeLessThanOrEqual(2);
});

test("a bowl is drawn the same way every time", () => {
  const [a, b] = [steady("spinach"), steady("spinach")];
  const values = Array.from({ length: 50 }, () => a());
  expect(values).toEqual(Array.from({ length: 50 }, () => b()));
  expect(values.every((v) => v >= 0 && v < 1)).toBe(true);
  expect(new Set(values).size).toBeGreaterThan(40);
});

test("an ingredient's name is shown without its amount", () => {
  for (const [text, name] of [
    ["1.5 cups (200 g) whole wheat flour", "Whole wheat flour"],
    ["about 40 ml water", "Water"],
    ["80 g fresh methi leaves", "Fresh methi leaves"],
    ["2 green chillies", "Green chillies"],
    ["Salt", "Salt"],
    ["1/2 tsp ghee", "Ghee"],
    ["2 large lemons", "Large lemons"],
  ])
    expect(ingredientName(text!)).toBe(name);
});

test("the wall takes its colour from the food, not from the spices", () => {
  const food = (key: string, section: string) => ({ key, section });
  expect(wallFor([])).toBe("peacock");
  expect(wallFor([food("spinach", "vegetables"), food("turmeric", "spices"), food("salt", "spices")])).toBe("leaf");
  expect(wallFor([food("tomato", "vegetables"), food("cumin_seeds", "spices")])).toBe("chilli");
  expect(wallFor([food("toor_dal", "pulses"), food("curd", "dairy and eggs")])).toBe("aubergine");
  expect(wallFor([food("curd", "dairy and eggs"), food("basmati_rice", "grains and flours")])).toBe("peacock");
});

test("days left are called an estimate, and old food is never called usable", () => {
  expect(useBy(3)).toBe("about 3 days left");
  expect(useBy(0)).toBe("use today");
  expect(useBy(-1)).toBe("past its date");
  expect(useBy(null)).toBe("at home");
});

test("the meal follows the clock", () => {
  expect([2, 8, 13, 17, 20].map(mealAt)).toEqual(["dinner", "breakfast", "lunch", "a snack", "dinner"]);
});
