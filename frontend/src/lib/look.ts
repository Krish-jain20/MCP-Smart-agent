/** How each ingredient looks in its bowl: a texture and a colour, so that dal looks like dal. */

export type Texture = "leaf" | "grain" | "liquid" | "powder" | "piece" | "round";
export type Look = { texture: Texture; color: string };

const LOOKS: Record<string, Look> = {
  spinach: { texture: "leaf", color: "#3b7a35" },
  coriander_leaves: { texture: "leaf", color: "#5a9a3c" },
  mint_leaves: { texture: "leaf", color: "#4a9457" },
  curry_leaves: { texture: "leaf", color: "#2f6a38" },
  methi_leaves: { texture: "leaf", color: "#6b9a35" },
  basil: { texture: "leaf", color: "#478a3a" },
  thai_basil: { texture: "leaf", color: "#3f6f45" },
  parsley: { texture: "leaf", color: "#4f9140" },
  lettuce: { texture: "leaf", color: "#8dbb50" },
  cabbage: { texture: "leaf", color: "#b4cf8b" },
  spring_onion: { texture: "leaf", color: "#79ad52" },
  kasuri_methi: { texture: "leaf", color: "#75783a" },
  bay_leaf: { texture: "leaf", color: "#7d8648" },
  oregano: { texture: "leaf", color: "#6c7a45" },
  makrut_lime_leaves: { texture: "leaf", color: "#2f7340" },
  tea_leaves: { texture: "leaf", color: "#3d2b20" },
  potato: { texture: "piece", color: "#d9b670" },
  onion: { texture: "piece", color: "#b7637a" },
  tomato: { texture: "piece", color: "#cf3f28" },
  garlic: { texture: "piece", color: "#ece3d2" },
  ginger: { texture: "piece", color: "#d2ab6b" },
  carrot: { texture: "piece", color: "#e5782a" },
  beetroot: { texture: "piece", color: "#8c2346" },
  radish: { texture: "piece", color: "#eee6e2" },
  sweet_potato: { texture: "piece", color: "#c9703d" },
  pumpkin: { texture: "piece", color: "#e39031" },
  cauliflower: { texture: "piece", color: "#efe8d3" },
  mushroom: { texture: "piece", color: "#cbb79d" },
  eggplant: { texture: "piece", color: "#58365f" },
  green_peas: { texture: "round", color: "#6fae3f" },
  sweet_corn: { texture: "grain", color: "#efc33c" },
  lemon: { texture: "piece", color: "#efd042" },
  mango: { texture: "piece", color: "#efa32c" },
  orange: { texture: "piece", color: "#ec8a26" },
  papaya: { texture: "piece", color: "#ea7b3d" },
  banana: { texture: "piece", color: "#f0d67c" },
  apple: { texture: "piece", color: "#c8433a" },
  pomegranate: { texture: "grain", color: "#a81f38" },
  grapes: { texture: "round", color: "#8fae55" },
  avocado: { texture: "piece", color: "#a7b85a" },
  milk: { texture: "liquid", color: "#f7f4ec" },
  curd: { texture: "liquid", color: "#f8f3e6" },
  cream: { texture: "liquid", color: "#f8efd9" },
  coconut_milk: { texture: "liquid", color: "#f6f3ea" },
  ghee: { texture: "liquid", color: "#eec14d" },
  butter: { texture: "piece", color: "#f1d577" },
  paneer: { texture: "piece", color: "#f6efdd" },
  tofu: { texture: "piece", color: "#f1ead6" },
  egg: { texture: "round", color: "#e7c6a2" },
  milk_powder: { texture: "powder", color: "#f3ead3" },
  khoya: { texture: "powder", color: "#e6d1a6" },
  basmati_rice: { texture: "grain", color: "#f4eedd" },
  rice: { texture: "grain", color: "#f3ecda" },
  poha: { texture: "grain", color: "#eee4cb" },
  oats: { texture: "grain", color: "#dcc59a" },
  sabudana: { texture: "round", color: "#f1ede2" },
  besan: { texture: "powder", color: "#e8c365" },
  wheat_flour: { texture: "powder", color: "#e2cba2" },
  maida: { texture: "powder", color: "#f3ecdf" },
  semolina: { texture: "powder", color: "#edd9a6" },
  ragi_flour: { texture: "powder", color: "#8f6453" },
  moong_dal: { texture: "grain", color: "#edc53f" },
  toor_dal: { texture: "grain", color: "#e5ab35" },
  chana_dal: { texture: "grain", color: "#dfa534" },
  masoor_dal: { texture: "grain", color: "#e2784a" },
  urad_dal: { texture: "grain", color: "#e9e0c9" },
  whole_moong: { texture: "grain", color: "#6e8b3a" },
  moong_sprouts: { texture: "grain", color: "#b9c98a" },
  brown_lentils: { texture: "grain", color: "#8a6440" },
  rajma: { texture: "grain", color: "#852c27" },
  chickpeas: { texture: "round", color: "#dcb878" },
  black_chickpeas: { texture: "round", color: "#5d3e2a" },
  black_beans: { texture: "grain", color: "#2f2a2c" },
  salt: { texture: "powder", color: "#f6f6f3" },
  rock_salt: { texture: "powder", color: "#efd9d2" },
  black_salt: { texture: "powder", color: "#a68a8a" },
  sugar: { texture: "powder", color: "#f7f5ef" },
  jaggery: { texture: "piece", color: "#b0702c" },
  honey: { texture: "liquid", color: "#dc941f" },
  turmeric: { texture: "powder", color: "#e8a013" },
  red_chilli_powder: { texture: "powder", color: "#b72c1b" },
  dry_red_chilli: { texture: "leaf", color: "#9c2219" },
  chilli_flakes: { texture: "grain", color: "#b23a1e" },
  paprika: { texture: "powder", color: "#bd4423" },
  green_chilli: { texture: "leaf", color: "#55962f" },
  cumin_seeds: { texture: "grain", color: "#8a6535" },
  cumin_powder: { texture: "powder", color: "#94703d" },
  coriander_seeds: { texture: "round", color: "#b8995b" },
  coriander_powder: { texture: "powder", color: "#ab8d52" },
  mustard_seeds: { texture: "grain", color: "#3f2b22" },
  black_pepper: { texture: "round", color: "#383330" },
  cinnamon: { texture: "leaf", color: "#8d5330" },
  clove: { texture: "grain", color: "#4b2e22" },
  green_cardamom: { texture: "grain", color: "#97a862" },
  saffron: { texture: "leaf", color: "#c04a16" },
  asafoetida: { texture: "powder", color: "#e3c988" },
  sesame_seeds: { texture: "grain", color: "#efe3c4" },
  poppy_seeds: { texture: "grain", color: "#d5d0c6" },
  peanut: { texture: "round", color: "#c68b52" },
  cashew: { texture: "grain", color: "#efdcb6" },
  almond: { texture: "grain", color: "#a3683a" },
  pistachio: { texture: "grain", color: "#9bb060" },
  walnut: { texture: "piece", color: "#a37a4c" },
  coconut: { texture: "piece", color: "#f7f3ea" },
  desiccated_coconut: { texture: "powder", color: "#f6f2e8" },
  raisins: { texture: "grain", color: "#7a4a26" },
  soy_sauce: { texture: "liquid", color: "#38211a" },
  tamarind_paste: { texture: "liquid", color: "#5e3322" },
  tomato_puree: { texture: "liquid", color: "#bf3521" },
  tomato_ketchup: { texture: "liquid", color: "#bd2c1c" },
  vinegar: { texture: "liquid", color: "#ece3c5" },
  cocoa_powder: { texture: "powder", color: "#5a3523" },
};

const BY_SECTION: Record<string, Look> = {
  vegetables: { texture: "piece", color: "#6f9b45" },
  fruit: { texture: "piece", color: "#e3a03a" },
  "dairy and eggs": { texture: "piece", color: "#f3e6bd" },
  "meat and fish": { texture: "piece", color: "#d79482" },
  "grains and flours": { texture: "grain", color: "#e8d5a8" },
  pulses: { texture: "grain", color: "#c99b4c" },
  spices: { texture: "powder", color: "#9c6a35" },
  "nuts and seeds": { texture: "grain", color: "#bb8a55" },
  oils: { texture: "liquid", color: "#e9c04a" },
  bakery: { texture: "piece", color: "#d3a566" },
  "sauces and tins": { texture: "liquid", color: "#8e4a2b" },
  "baking and sweeteners": { texture: "powder", color: "#efe6d3" },
};

export function lookOf(key: string, section: string | null): Look {
  return LOOKS[key] ?? BY_SECTION[section ?? ""] ?? { texture: "powder", color: "#b9b3a6" };
}

export type Wall = "peacock" | "leaf" | "chilli" | "aubergine";

/** The same colours as in index.css. */
export const WALLS: Record<Wall, string> = {
  peacock: "#0b4648",
  leaf: "#1b5230",
  chilli: "#86241c",
  aubergine: "#532346",
};

/**
 * The painted wall behind the thali takes its colour from the most colourful food on it. Yellow and
 * orange food gets aubergine, because a dark yellow is only brown.
 */
export function wallFor(foods: { key: string; section: string }[]): Wall {
  const votes: Record<Wall, number> = { peacock: 0.3, leaf: 0, chilli: 0, aubergine: 0 };
  for (const { key, section } of foods) {
    // Every dish has oil and spices, so they say nothing about how this one looks.
    if (section === "spices" || section === "oils") continue;
    const { color } = lookOf(key, section);
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255) as [number, number, number];
    const most = Math.max(r, g, b);
    const range = most - Math.min(r, g, b);
    // Rice, curd and flour are nearly white, so they have no say.
    if (range / most < 0.35) continue;
    const hue =
      most === r ? (60 * (g - b)) / range : most === g ? 120 + (60 * (b - r)) / range : 240 + (60 * (r - g)) / range;
    const wall = hue < 24 ? "chilli" : hue < 65 ? "aubergine" : hue < 170 ? "leaf" : "aubergine";
    votes[wall] += range / most;
  }
  return (Object.keys(votes) as Wall[]).reduce((a, b) => (votes[b] > votes[a] ? b : a));
}

/** Moves a hex colour towards black (below 0) or white (above 0). */
export function shade(hex: string, amount: number): string {
  const target = amount < 0 ? 0 : 255;
  const parts = [1, 3, 5].map((i) => {
    const from = parseInt(hex.slice(i, i + 2), 16);
    return Math.round(from + (target - from) * Math.abs(amount));
  });
  return `rgb(${parts.join(" ")})`;
}

/** The same numbers every time for the same ingredient, so that a bowl never rearranges itself. */
export function steady(seed: string): () => number {
  let state = 2166136261;
  for (const letter of seed) state = Math.imul(state ^ letter.charCodeAt(0), 16777619);
  return () => {
    state = Math.imul(state ^ (state >>> 15), 2246822507) + 0x9e3779b9;
    state |= 0;
    return ((state ^ (state >>> 13)) >>> 0) / 4294967296;
  };
}
