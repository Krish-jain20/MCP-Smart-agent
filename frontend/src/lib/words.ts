export function minutes(total: number): string {
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return [hours && `${hours} h`, (rest || !hours) && `${rest} min`].filter(Boolean).join(" ");
}

export function amount(qty: number, unit: string): string {
  const rounded = qty >= 100 ? Math.round(qty) : Math.round(qty * 10) / 10;
  return unit === "piece" ? `${rounded}` : `${rounded} ${unit}`;
}

export function daysLeft(days: number): string {
  if (days < 0) return "past its date";
  if (days === 0) return "today";
  return days === 1 ? "1 day" : `${days} days`;
}

/** "1.5 cups (200 g) whole wheat flour" is just the flour, because the amount has its own column. */
export function ingredientName(text: string): string {
  const measure =
    /^(?:about\s+)?[\d\s./½¼¾⅓⅔-]+(?:(?:g|kg|ml|l|tsp|tbsp|teaspoons?|tablespoons?|cups?|litres?|pieces?|pinch(?:es)?)\b)?\s*(?:\([^)]*\)\s*)?/i;
  const name = text.replace(measure, "").trim() || text;
  return name[0]!.toUpperCase() + name.slice(1);
}

/** For the middle of the thali. A day count is only ever an estimate, so it never says "safe". */
export function useBy(days: number | null): string {
  if (days === null) return "at home";
  if (days < 0) return "past its date";
  return days === 0 ? "use today" : `about ${daysLeft(days)} left`;
}

export function mealAt(hour: number): string {
  if (hour >= 4 && hour < 11) return "breakfast";
  if (hour >= 11 && hour < 16) return "lunch";
  if (hour >= 16 && hour < 18) return "a snack";
  return "dinner";
}

export const rupees = (amount: number) => `₹${Math.round(amount).toLocaleString("en-IN")}`;

/** 1500 g is easier to read as 1.5 kg. */
export function kitchenAmount(qty: number, unit: string): string {
  const large = unit === "g" ? "kg" : unit === "ml" ? "litres" : null;
  if (large && qty >= 1000) {
    const many = Math.round(qty / 10) / 100;
    return `${many.toLocaleString("en-IN")} ${many === 1 && large === "litres" ? "litre" : large}`;
  }
  if (unit === "piece") return `${amount(qty, unit)} ${qty === 1 ? "piece" : "pieces"}`;
  return amount(qty, unit);
}
