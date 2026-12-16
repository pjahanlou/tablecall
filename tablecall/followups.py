"""Curated, general questions to ask. Never use a restaurant response or a private order as a template."""

from studio.library import IDS, stories

# Only exact, reviewed menu wording can activate an example. These variants are for
# matching, never restaurant menu items or evidence of any ingredient or practice.
ALIASES = {
    "oil": ("french fries",),
    "pesto": ("basil pesto", "pesto sauce"),
    "salsa": ("taco", "chicken tacos", "fish tacos"),
    "tray": ("croissant", "plain croissant"),
    "dip": ("dumpling",),
    "pan": ("pancake",),
    "bun": ("burger", "hamburger", "hamburgers"),
    "bread": ("sandwich",),
    "ice": ("oyster",),
    "foam": ("latte",),
    "bake": ("cookie",),
    "oats": ("smoothie bowl",),
    "wrap": ("spring roll",),
    "sugar": ("creme brulee",),
}


def catalog():
    for i, edition, item in stories():
        key = IDS[i]
        yield {
            "food": item.food,
            "allergy": item.avoid,
            "names": (item.food.lower(), *ALIASES.get(key, ())),
            "questions": [
                {"topic": f"followup-{key}-{edition}-{j}", "question": text}
                for j, text in enumerate((item.first, item.second))
            ],
        }


EXAMPLES = tuple(catalog())


def matches(s):
    if not s.dish or "ingredients" not in s.topics:
        return {}
    return {
        q["topic"]: q["question"]
        for example in EXAMPLES
        if s.dish.lower() in example["names"] and example["allergy"] in s.allergens
        for q in example["questions"]
    }


def published_example(plan):
    # A campaign is a suggestion only. Never hydrate a form with arbitrary campaign text.
    item = plan.get("story")
    if not isinstance(item, dict):
        return None
    for example in EXAMPLES:
        if (
            item.get("food") == example["food"]
            and item.get("allergy") == example["allergy"]
            and item.get("questions") == [q["question"] for q in example["questions"]]
        ):
            return {"food": example["food"], "allergy": example["allergy"]}
    return None
