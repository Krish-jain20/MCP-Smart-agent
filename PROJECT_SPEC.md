# SousChef MCP: project specification

## 1. Goal

**Problem:** food goes bad in the fridge while the family wonders what to cook, and everyone eats differently.

**Example:** "Plan dinner for my family tonight, under ₹200, 30 minutes."

**Good looks like:** a safe dish that uses expiring food, explains why it was chosen, and prepares the shopping list, with nothing saved until the user agrees.

This is a portfolio project, so it needs proof of reliability (section 9) as well as features.

## 2. How one request works

| Step | What happens | Tech |
|---|---|---|
| 1. Ask | User types, speaks or uploads a photo | React → FastAPI |
| 2. Understand | Extract time, budget, people, dish and things to avoid | LangChain + model, plus code |
| 3. Remember | Load diets, allergies and past ratings | Postgres |
| 4. Gather | Read pantry and expiring items, search recipes | MCP servers, pgvector |
| 5. Block | Remove recipes with allergens or the wrong diet | Python |
| 6. Choose | Pick the best dish, or write a new one, and explain why | LangChain + model |
| 7. Self-check | Verify diet, allergies, time and budget. On failure return to step 6 with the reason, at most 3 tries | LangGraph loop |
| 8. Approve | Pause and show pantry and shopping changes | LangGraph interrupt |
| 9. Save | After a yes, write only the approved items | MCP servers |

If all 3 tries fail, say so honestly and give the reason. Never show the failed recipe.

Steps 3 and 5 also run in code when the model skips them. Limits the user types ("30 minutes", "no nuts") are parsed by code as well as the model, so a forgetful model cannot skip a check.

## 3. Agentic features

- **Multi-step planning:** a LangGraph graph connects steps 2 to 9.
- **Memory:** a Postgres checkpointer keeps the current chat. Profile and rating tables keep family preferences across chats.
- **Human approval:** the model returns proposed changes in its structured output. Only approved items are written.
- **Self-checking:** `check_allergens()`, `check_diet()`, `check_time()` and `check_budget()` return pass or fail with a reason that guides the retry.
- **Proactive runs:** APScheduler checks expiry each morning, asks the agent for a dish and sends a Telegram message, such as "Spinach expires tomorrow, try palak paneer".
- **Visible thinking:** every tool call and check streams to the UI as it happens. LangSmith records the full trace.

## 4. MCP servers

Each server also runs on its own, so other MCP apps can use it.

| Server | Read tools | Write tools (after approval only) |
|---|---|---|
| Pantry | `list_items`, `expiring_soon` | `add_item`, `use_item` |
| Recipes | `search_recipes`, `get_recipe`, `find_substitute` | `save_recipe` |
| Profiles | `get_family`, `get_favourites` | `save_rating` |
| Shopping | `view_list`, `estimate_cost` | `add_to_list` |

`save_rating` runs directly when the user clicks a star, because the click is the approval.

## 5. Features

**Smart pantry**
- Add by typing: "bought 1 kg rice and 6 eggs"
- Add from a photo of a bill or fridge, confirmed before saving
- Estimated expiry dates, low-stock alerts, undo for every change

**Recipe finder**
- Any dish, any cuisine (section 6)
- Uses expiring items first
- Filters: time, cuisine, spice, meal, equipment, diet
- Search by meaning: "something light for a rainy evening"
- Substitutes, and scaling to any number of people
- "Why this dish?" on every suggestion
- Leftover transformer: rice → lemon rice, dal → dal paratha

**Family profiles**
- Diet per person: any, veg, eggless, vegan, Jain
- Allergies, and a "who is eating today" switch
- Learns from ratings

**Meal planning**
- Weekly plan with no repeats, soon-to-expire food first
- Fasting and festival menus
- Approximate nutrition per meal

**Shopping and budget**
- One combined list, grouped by store section
- Estimated cost and a weekly budget
- Share to WhatsApp
- Ticked items move to the pantry

**Cooking mode**
- Full screen, one step at a time, several timers at once
- Help mid-cooking: "I added too much salt"
- Voice input and read aloud, in Hindi and other regional languages

**Insights**
- Food and money saved, food wasted, most-cooked dishes

**Product basics**
- Login with each family's data kept separate
- Export and delete my data
- "Try the sample kitchen" with one click

## 6. Answering any recipe

Search in this order:

1. **Saved recipes** in Postgres, by text and by vector.
2. **Online source** through the Recipes server, when nothing saved matches.
3. **Written by the model**, labelled "AI-created, not tested".

Every recipe from any source goes through the same steps:

1. Convert to the recipe format below.
2. Match every ingredient to the ingredient table.
3. Run all the checks.
4. Offer to save it, so the collection grows.

If the dish itself does not suit someone eating, adapt it with safe substitutes and say what changed.

## 7. Data

Be generous here. Rich data is what makes each feature useful.

### Target size by feature

| Data | First version | Full version | Serves |
|---|---|---|---|
| Hand-checked recipes | 50 | 300+ | Reliable answers, demo |
| Imported recipes | 0 | 5,000+ | "Any dish", search by meaning |
| Ingredients | 150 | 600+ | Safety, prices, nutrition, expiry |
| Ingredient aliases | 500 | 3,000+ | Matching "atta", "kaju", "groundnut" |
| Substitutes | 40 | 200+ | Adapting dishes |
| Festival and fasting menus | 5 | 25+ | Meal planning |
| Cooking fixes | 20 | 100+ | "Too much salt" |
| Test requests | 50 | 150+ | Accuracy results |

Cover the hand-checked recipes evenly: North, South, East and West Indian, Indo-Chinese, Italian, Mexican, Thai, Middle Eastern and Continental. Include breakfast, lunch, dinner, snacks, tiffin, desserts, fasting, Jain, vegan and high-protein.

### Recipe format

```json
{
  "title": "Palak paneer",
  "aliases": ["saag paneer"],
  "cuisine": "North Indian",
  "meal": ["lunch", "dinner"],
  "moods": ["comfort", "rainy"],
  "minutes": {"prep": 10, "cook": 20, "wait": 0},
  "spice": 1,
  "difficulty": "easy",
  "equipment": ["stove", "blender"],
  "servings": 2,
  "ingredients": [
    {"ingredient_id": 41, "text": "250 g spinach", "qty": 250, "unit": "g", "prep": "washed", "optional": false}
  ],
  "steps": [{"text": "Blanch the spinach.", "timer_seconds": 120}],
  "tips": ["Cool the spinach quickly to keep it green."],
  "storage": "Refrigerate and use within 1 day",
  "source": "hand-checked",
  "source_url": null,
  "licence": "own",
  "verified": true
}
```

Soaking and other waiting counts in `wait`. Show it clearly, because a "30 minute" rajma with an overnight soak is misleading.

### Ingredient format

`id, name, aliases[], section, base_unit, grams_per_piece, price_per_unit, price_updated_on, shelf_life_days (room, fridge, freezer), kcal, protein, carbs, fat, fibre (per 100 g), allergens[], diet_flags[], season_months[]`

Allergens: dairy, egg, gluten, peanut, tree nut, soy, sesame, fish, shellfish, mustard.
Diet flags: meat, seafood, egg, dairy, honey, root (root is excluded for Jain).

### Tables

`families, users, people, ingredients, ingredient_aliases, recipes, recipe_ingredients, recipe_embeddings, pantry_items, shopping_items, ratings, meal_plans, cooked_log, waste_log, substitutes, cooking_fixes, change_history`

### Sources

Confirm each licence yourself before importing.

| Source | Use for | Licence notes |
|---|---|---|
| Own hand-checked recipes | Core set | Yours |
| [6000+ Indian Food Recipes](https://data.mendeley.com/datasets/xsphgmmh7b/1) | Indian recipes with prep and cook time, cuisine, course and diet | Check on the page, and check rights to the original recipe text |
| [TheMealDB](https://www.themealdb.com/api.php) | About 670 world dishes, live lookup | Free for development. Credit it. Public app store release needs a paid supporter tier |
| [RecipeNLG](https://recipenlg.cs.put.poznan.pl/) | Over 2 million recipes, for experiments | Listed as unknown licence. Do not ship its text |
| [Spoonacular](https://spoonacular.com/food-api) | Online lookup | Small free daily quota, attribution required. Check storage rules |
| [USDA FoodData Central](https://fdc.nal.usda.gov/api-guide) | Nutrition | Public domain (CC0), 1,000 requests an hour |

Imported recipes start with `verified: false` and an "imported" label. The import script must report how many ingredients matched, how many did not, and how many recipes were rejected. Remove duplicates by title and ingredients.

### Search

Embed `title + cuisine + moods + main ingredients + short description`. Combine text and vector search, then rank by: expiring items used, items already owned, ratings, not cooked recently, and time. Apply hard filters (allergy, diet) before ranking.

## 8. Safety check details

These cases are easy to get wrong. Turn each one into a test.

- **Match longest names first.** "Peanut butter" is peanut, not dairy. "Coconut milk" is not dairy. "Eggplant" is not egg. "Nutmeg" and "butternut" are not nuts. "Buckwheat" is not wheat.
- **Know Indian names:** kaju (tree nut), moongphali (peanut), maida and suji (gluten), til (sesame), dahi and ghee (dairy), rai (mustard).
- **Hidden allergens:** hing is often mixed with wheat flour. Soy sauce contains soy and usually wheat. Mayonnaise contains egg. Fish sauce contains fish.
- **Check the title and steps too.** A model can write "garnish with peanuts" without listing peanuts.
- **Understand negatives.** "Serve without peanuts" must not be blocked.
- **"No nuts" means peanuts and tree nuts.**
- **An unrecognised word is not safe.** "Vegan cheese" matches "cheese" but has an unknown word, so mark it not verified.
- **Packaged food varies,** so remind users with allergies to check the label.
- **Meat, fish and egg recipes** must include a clear "cooked through" instruction.

## 9. Testing

**Unit tests:** every case in section 8, unit conversion, scaling, natural-language pantry input, undo.

**Agent tests with a fake model:**
- An unsafe recipe triggers a retry, and the next answer is checked too
- Three failures end without showing a recipe
- Write tools are never offered to the model
- Nothing is saved before approval, and only approved items are saved
- One failed MCP server does not crash the request

**Accuracy test with the real model:** at least 50 requests with expected results, across diets, allergies, cuisines, budgets and languages. Report the pass rate for each rule, average time and cost per request, and the failures. Allergy and diet must be 100%. Publish the results in the README.

## 10. UI

React, never Streamlit. The app should feel alive and well made, and never look like a generic AI template.

### Resources

| Site | Use it for | Cost and licence |
|---|---|---|
| [React Bits](https://www.reactbits.dev/) | Text effects, micro interactions: slide to confirm, animated checkbox, rating, count up | Free. MIT + Commons Clause: fine inside an app, do not resell the components |
| [Kokonut UI](https://kokonutui.com/) | AI chat parts: tool calls, tool approval, reasoning, voice, suggestions, spending ring | Free, MIT. Pro is paid |
| [anime.js](https://animejs.com/) | SVG animation, timelines, the main visual | Free npm package |
| [Motion](https://motion.dev/) | Page transitions, layout and list animation | The npm library is free. [Motion UI](https://motion.dev/ui) components need paid Motion+, so use them only for ideas |
| [unslop](https://github.com/heydamir/unslop) | Design review skill to run on each finished screen | Free, CC BY 4.0, keep the credit |
| [MotionSites](https://www.motionsites.ai/) | Layout ideas and prompts | Has free templates and a paid plan. Check the terms before copying |
| [Magic UI](https://magicui.design/), [Animate UI](https://animate-ui.com/) | More animated components | Free and open source, Magic UI has a paid Pro tier |
| [Aceternity UI](https://ui.aceternity.com/) | Landing page ideas | Free components, paid templates. Check terms |

Prefer copying one component's source over installing a whole library. Restyle every one to match, so the app reads as one design.

### Direction

- **World:** an Indian kitchen. Steel, ink, turmeric yellow, leaf green, chilli red.
- **One memorable element:** a steel thali seen from above. Its bowls hold real ingredients. A full bowl means you have it, and a dashed one means you need to buy it. A ring shows how soon it expires.
- **The wall behind the thali carries the colour:** peacock, leaf, chilli or aubergine, taken from the food on it. Pieces of that food lie around it. The side with the text stays light and quiet.
- **Motion can always be paused,** and stops by itself when the device asks for less motion.
- **Font:** Anek Latin with Anek Devanagari, so English and Hindi match.

### Animation

Animation should explain what is happening:
- The thali turns while the agent works and refills when a dish is chosen
- Each agent step appears live, with checks turning green or red
- A failed check visibly returns to "choosing" on a retry
- Shopping items strike through when ticked
- The week plan fills in day by day
- Money and food saved count up

Avoid purple gradients, glow, gradient text, emoji as icons, constant pulsing and everything flying in at once. Respect reduced-motion settings, and keep it smooth on a phone.

### Screens

1. **Landing:** what it does, and "Try the sample kitchen"
2. **Cook:** thali, chat, live steps, recipe card, approval card
3. **Recipes:** search, filters, and the reason a dish is blocked
4. **Pantry:** items by section and freshness, add by text or photo
5. **Week:** seven days, fasting days, budget
6. **Shopping:** grouped list, budget ring, share
7. **Family:** people, diets, allergies, language
8. **Insights:** saved, wasted, most cooked
9. **Cooking mode:** full screen steps and timers

Each screen needs loading, empty and error states, and must work at 375 px wide and with a keyboard.

## 11. Reliability and security

- If one server fails, say so and continue with the rest
- Backup model, a step limit per request and a timeout
- Show time and cost per request
- Validate all input, limit photo size and type
- Every query is filtered by family
- Rate limit the public demo, and cap its model spending

## 12. Folder structure

```
mcp-smart-agent/
├── CLAUDE.md
├── PROJECT_SPEC.md
├── docker-compose.yml
├── frontend/src/{pages,components,lib}
├── backend/
│   ├── api/            # FastAPI routes and streaming
│   ├── agent/          # graph, prompts, model setup
│   ├── rules/          # allergen, diet, time and budget checks
│   ├── mcp_servers/    # pantry, recipes, profiles, shopping
│   ├── db/             # models and migrations
│   └── jobs/           # morning check, Telegram
├── data/               # recipes, ingredients, import scripts, SOURCES.md
├── evals/              # test requests and results
└── tests/
```

## 13. Build phases

| Phase | Build | Done when |
|---|---|---|
| 1. Data | Tables, 150 ingredients, 50 recipes, sample kitchen | Every recipe ingredient matches the table |
| 2. Rules | All checks in section 8 | All safety tests pass |
| 3. MCP servers | Four servers | Each tool works without any AI |
| 4. Basic agent | Agent in the terminal, using read tools | It answers "what can I cook tonight?" from real data |
| 5. Safety flow | Self-check loop, approval, save, undo | The fake-model tests pass |
| 6. API and UI | FastAPI streaming, Cook screen with thali, then other screens | A full request works in the browser, at desktop and phone width |
| 7. Any recipe | Larger import, vector search, online lookup, AI-created recipes | 20 varied world dishes all return a checked recipe |
| 8. Accuracy | 50+ real requests, fix failures | Allergy and diet at 100%, results in README |
| 9. Extras | Bill photo, week plan, cooking mode, voice, languages, morning alert | Each has a test or demo |
| 10. Launch | Login, Docker, deploy, README, demo video | A stranger can try it in under a minute |
