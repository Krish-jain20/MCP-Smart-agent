"""Fixed vocabularies shared by the data files, the database and the later safety rules."""

ALLERGENS = (
    "dairy", "egg", "gluten", "peanut", "tree nut", "soy", "sesame", "fish", "shellfish", "mustard",
)  # fmt: skip

# What an ingredient is made of. A diet is a set of flags it forbids (checked in Phase 2).
DIET_FLAGS = ("meat", "seafood", "egg", "dairy", "honey", "root", "mushroom")

DIETS = ("any", "veg", "eggless", "vegan", "jain")

UNITS = ("g", "ml", "piece")

SECTIONS = (
    "vegetables", "fruit", "dairy and eggs", "meat and fish", "grains and flours", "pulses",
    "spices", "nuts and seeds", "oils", "bakery", "sauces and tins", "baking and sweeteners",
    "other",
)  # fmt: skip

CUISINES = (
    "North Indian", "South Indian", "East Indian", "West Indian", "Indo-Chinese",
    "Italian", "Mexican", "Thai", "Middle Eastern", "Continental",
)  # fmt: skip

MEALS = ("breakfast", "lunch", "dinner", "snack", "tiffin", "dessert", "fasting")

EQUIPMENT = ("stove", "pressure cooker", "blender", "oven", "steamer", "none")

DIFFICULTIES = ("easy", "medium", "hard")

STORAGE_PLACES = ("room", "fridge", "freezer")

# "draft" becomes "hand-checked" only after a person has read the recipe.
RECIPE_SOURCES = ("draft", "hand-checked", "imported", "ai-created")

# "indian" is an Indian name in Latin letters, "hi" is Hindi in Devanagari.
ALIAS_LANGUAGES = ("en", "indian", "hi")

PRICE_UNITS = ("kg", "litre", "piece")
