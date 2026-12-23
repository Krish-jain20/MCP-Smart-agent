"""Words the rules understand, beyond the names in the ingredient table.

To make a check stricter, add a word to TERMS. Take care with FILLER: a word listed there can
no longer make a recipe "not verified", so nothing that changes what a food is made of belongs
in it. That is why "vegan", "plant", "free", "style", "flavoured" and "mixed" are left out.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Food:
    """What is known about a word."""

    allergens: frozenset[str] = frozenset()
    possible_allergens: frozenset[str] = frozenset()
    diet_flags: frozenset[str] = frozenset()
    # Keys in the ingredient table. Empty for a general word such as "nuts".
    keys: frozenset[str] = frozenset()
    # "noodles" may be wheat or rice. The listed ingredient settles which.
    settled_by_listing: bool = False
    # Harmless whichever meaning is right, such as "pepper".
    harmless: bool = False


def _split(names: str) -> frozenset[str]:
    return frozenset(n.strip() for n in names.split(",") if n.strip())


def _food(allergens: str = "", flags: str = "", possible: str = "", **extra) -> Food:
    return Food(_split(allergens), _split(possible), _split(flags), **extra)


_NUT = _food("tree nut")
_DAIRY = _food("dairy", "dairy")
_WHEAT = _food("gluten")
_FISH = _food("fish", "seafood")
_SHELLFISH = _food("shellfish", "seafood")
_MEAT = _food("", "meat")
_ROOT = _food("", "root")
_MUSHROOM = _food("", "mushroom")
_EGG = _food("egg", "egg")
_SOY = _food("soy")
_SAFE = _food()
_VAGUE = _food(harmless=True)

_GROUPS: list[tuple[Food, str]] = [
    # Phrases that contain an alarming word but are not that food. As the longest match, they win.
    (_SAFE, """butter bean, butternut squash, butternut, water chestnut, cream of tartar,
        cocoa butter, coconut cream, coconut butter, coconut yogurt, rice milk, butter lettuce,
        walnut sized, walnut size, egg sized, pea sized, mustard green"""),
    (_VAGUE, "pepper, chilli, chili, mirch, coriander, dhania, dal, lentil"),
    # Nuts
    (_food("tree nut, peanut"), "nut, mixed nut, dry fruit, dried fruit and nut, trail mix, mewa"),
    (_NUT, """cashewnut, hazelnut, pecan, macadamia, brazil nut, pine nut, chestnut, almond milk,
        almond flour, almond butter, cashew cream, cashew butter, cashew paste, almond meal,
        badam milk, marzipan, praline, frangipane, amaretto, nougat, tree nut"""),
    (_food("tree nut, dairy", "dairy"), "pesto, nutella, baklava, kaju katli"),
    (_food("peanut", possible="tree nut"), "singdana, sing dana, peanut sauce, satay, chikki"),
    # Dairy
    (_DAIRY, """dairy, cheese, cheddar, feta, parmesan, parmigiano, pecorino, ricotta, gouda, brie,
        halloumi, mascarpone, gruyere, cream cheese, cottage cheese, sour cream, ice cream,
        buttermilk, chaas, chaach, lassi, raita, shrikhand, rabri, rabdi, kheer, kulfi, whey,
        casein, caseinate, lactose, condensed milk, evaporated milk, milkmaid, half and half,
        creme fraiche, labneh, tzatziki, malai kofta, hung curd, milkshake, chenna, chhena, custard,
        bechamel, alfredo"""),
    # Gluten
    (_WHEAT, """gluten, wheat, bread, naan, roti, chapati, chapatti, phulka, paratha, puri, poori,
        kulcha, bhatura, rumali, pasta, lasagne, lasagna, ravioli, fettuccine, linguine,
        tagliatelle, udon, ramen, couscous, barley, rye, malt, seitan, spelt, farro, freekeh, beer,
        crouton, cracker, biscuit, bun, bagel, baguette, ciabatta, sourdough, toast, brioche,
        croissant, phyllo, filo, puff pastry, pastry, panko, crumb, wonton, dumpling wrapper,
        samosa pastry, pizza base, pizza dough, burger bun, matzo, semolina flour"""),
    (_food("gluten, dairy, egg", "dairy, egg"), "cake, pancake, waffle, doughnut, donut, muffin"),
    (_food(possible="gluten", settled_by_listing=True), "flour, noodle, tortilla, wrap"),
    (_food(possible="gluten"), "oat milk, oat, oatmeal, bouillon"),
    # Egg
    (_EGG, """egg, egg wash, egg white, egg yolk, yolk, omelette, omelet, meringue, aioli,
        hollandaise, bearnaise, tartare sauce, tartar sauce, caesar dressing, frittata"""),
    (_food("egg, gluten", "egg"), "egg noodle"),
    # Soy
    (_SOY, """soy, soya, soybean, soyabean, soya bean, edamame, tempeh, miso, natto, tamari,
        soy milk, soya milk, soy protein, tvp"""),
    (_food("soy, gluten"), "teriyaki, teriyaki sauce, hoisin, hoisin sauce, ponzu"),
    # Sesame and mustard
    (_food("sesame"), "gingelly, tahina, zaatar, za atar, gomashio, furikake, halva, halwa tahini"),
    (_food("mustard"), "mustard, mustard powder, mustard green paste, sarson, kasundi"),
    (_food("sesame"), "hummus, baba ganoush"),
    # Seafood
    (_FISH, """fish, tuna, salmon, cod, anchovy, sardine, mackerel, herring, trout, haddock, hilsa,
        ilish, rohu, katla, pomfret, bombil, bombay duck, snapper, sea bass, halibut, tilapia, eel,
        bonito, dashi, caviar, roe, fish stock, fish paste, bangda, rawas"""),
    (_food("fish", "seafood", "gluten"), "worcestershire, worcestershire sauce, worcester sauce"),
    (_SHELLFISH, """shellfish, crab, lobster, crayfish, clam, mussel, scallop, oyster, squid,
        calamari, octopus, cuttlefish, krill, shrimp paste, belacan, langoustine, kolambi"""),
    (_food("fish, shellfish", "seafood"), "seafood, xo sauce"),
    (_food(possible="fish, shellfish", flags="seafood"), "kimchi"),
    # Meat
    (_MEAT, """meat, chicken, beef, pork, bacon, ham, turkey, duck, veal, venison, rabbit, quail,
        sausage, salami, pepperoni, chorizo, prosciutto, pancetta, keema, mince, steak, liver,
        kidney meat, gosht, seekh kebab, meatball, lard, tallow, suet, gelatin, gelatine,
        bone broth, chicken stock, beef stock, chicken broth, beef broth, meat stock, dripping"""),
    # Grows underground, or is a mushroom. Matters for a Jain diet.
    (_ROOT, """root vegetable, shallot, leek, chive, turnip, parsnip, yam, suran, taro, arbi,
        colocasia, cassava, celeriac, swede, rutabaga, horseradish, lotus root, garlic powder,
        onion powder, fried onion, hash brown,
        french fry, potato starch, vegetable stock, vegetable broth, veg stock"""),
    (_food("", "root", harmless=True), "ginger garlic paste, garlic paste, ginger paste"),
    (_MUSHROOM, "shiitake, portobello, porcini, enoki, chanterelle, oyster mushroom, truffle"),
    (_food("", "honey"), "honeycomb"),
]  # fmt: skip

TERMS: dict[str, Food] = {
    " ".join(name.split()): food
    for food, names in _GROUPS
    for name in names.split(",")
}  # fmt: skip

# General words for things sold ready to eat, which need no "cooked through" step.
NO_COOKING_NEEDED = _split(
    "chicken stock, beef stock, chicken broth, beef broth, meat stock, bone broth, fish stock, "
    "gelatin, gelatine, lard, tallow, suet, dripping, dashi, bonito, caesar dressing, aioli, "
    "tartare sauce, tartar sauce, worcestershire, worcestershire sauce, worcester sauce, kimchi, "
    "egg noodle, cake, pancake, waffle, doughnut, donut, muffin"
)
READY_MADE_KEYS = _split("mayonnaise, fish_sauce, oyster_sauce, green_curry_paste")

FREE_KEYS = frozenset({"water"})

FILLER = frozenset(
    """
    a an the of and or to for with in into from about approx approximately around at as on per plus
    minus your some each x
    g gm gram kg kilo kilogram mg ml l litre liter tsp teaspoon tbsp tablespoon cup glass bowl pinch
    dash drop splash handful bunch sprig stalk stick piece pc slice clove cube head inch cm fistful
    packet pack tin can jar bottle sheet pod leaf floret fillet strip knob ladle
    one two three four five six seven eight nine ten dozen half quarter third
    small medium large big little tiny generous heaped level few several more less extra additional
    size sized bite room temperature kosher minute hour
    fresh freshly raw ripe unripe dry dried frozen thawed cold chilled hot warm boiled boiling
    lukewarm tepid cooked uncooked leftover steamed roasted toasted fried grilled blanched
    chopped diced sliced minced grated crushed ground mashed pureed blended beaten whisked shredded
    torn cut halved quartered cubed julienned peeled deseeded seeded pitted cored trimmed cleaned
    washed rinsed soaked drained squeezed strained sieved sifted melted softened crumbled broken
    split slit bruised pounded powdered whole coarse coarsely fine finely thin thinly thick thickly
    rough roughly lightly well very loosely packed firm soft tender crisp young plain pure good
    quality best organic natural local
    red green yellow white black brown purple orange dark light golden pale
    round flat long short wide skinless boneless bone skin
    taste needed required desired optional necessary serve serving garnish garnishing topping
    sprinkling frying cooking greasing brushing dusting tempering tadka seasoning drizzling
    approx adjust preferably possible any other such same
    juice zest wedge chunk ring matchstick bit
    """.split()
) - {"seasoning"}  # fmt: skip

# Real words that are one letter away from an allergen, so they are not misspellings of it.
NOT_MISSPELT = _split(
    "batter, better, bitter, butler, buttery, muscle, mustered, wallet, chess, creamed, shelled"
)
