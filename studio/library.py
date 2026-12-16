"""Approved editorial material only. Never read diner information, restaurant claims or conversations."""

import random
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from itertools import permutations

from .angles import ANGLES, Angle
from .learning import insights


@dataclass(frozen=True)
class Subject:
    food: str
    image: str
    avoid: str
    hook: str
    reveal: str
    first: str
    second: str
    angle: Angle | None = None


# These are questions, not facts about any particular dish, recipe or establishment.
SUBJECTS = [
    Subject(
        "Fries",
        "fries",
        "Shellfish",
        "What hit the oil before these fries?",
        "The menu might skip the fryer.",
        "Does this fryer also cook shellfish?",
        "Is a separate fryer available?",
    ),
    Subject(
        "Pesto",
        "pesto",
        "Tree nuts",
        "What makes pesto creamy?",
        "No nuts on top? Check the blender.",
        "Which nuts go into the pesto?",
        "What else goes through that blender?",
    ),
    Subject(
        "Tacos",
        "tacos",
        "Peanuts",
        "Peanut allergy? Start with the salsa.",
        "Check the salsa as well as the fillings.",
        "Does the salsa contain peanuts?",
        "How do you clean the blender between batches?",
    ),
    Subject(
        "Pizza",
        "pizza",
        "Milk",
        "Hold the cheese. What about the dough?",
        "A topping change leaves the base to check.",
        "Is there milk in the dough or sauce?",
        "Can you use a clean pizza cutter?",
    ),
    Subject(
        "Croissants",
        "croissant",
        "Almonds",
        "Plain croissant. Shared tray?",
        "Check the recipe and the serving tongs.",
        "Is there almond flour in the pastry?",
        "Are the same tongs used for almond pastries?",
    ),
    Subject(
        "Dumplings",
        "dumplings",
        "Sesame",
        "What’s hiding in the dip?",
        "Check the filling and the sauce.",
        "Is sesame oil used in the filling?",
        "What goes into the dipping sauce?",
    ),
    Subject(
        "Ramen",
        "ramen",
        "Eggs",
        "Skip the egg. Check the noodles.",
        "Noodles go in before the toppings.",
        "Do the noodles contain egg?",
        "What else cooks in the same water?",
    ),
    Subject(
        "Pancakes",
        "pancakes",
        "Walnuts",
        "What was on the griddle first?",
        "Two orders could share one surface.",
        "Are walnuts mixed into the batter?",
        "Can you use a clean pan and spatula?",
    ),
    Subject(
        "Curry",
        "curry",
        "Cashews",
        "What makes this sauce creamy?",
        "The base may be made long before dinner.",
        "Are cashews blended into the sauce?",
        "Can you check the ingredients in the base?",
    ),
    Subject(
        "Sushi",
        "sushi",
        "Shellfish",
        "Same knife. Next roll.",
        "What touches your order matters too.",
        "Do you handle shellfish on this board?",
        "Can you use a fresh mat and clean knife?",
    ),
    Subject(
        "Burgers",
        "burger",
        "Sesame",
        "The bun is only the beginning.",
        "Even the toaster is worth asking about.",
        "Is sesame flour used in the bun?",
        "Is the toaster shared with seeded buns?",
    ),
    Subject(
        "Salad",
        "salad",
        "Pine nuts",
        "Take the nuts off? Ask this first.",
        "What’s already been tossed together?",
        "Do you use pine nuts in the dressing?",
        "Can you start over in a clean bowl?",
    ),
    Subject(
        "Pho",
        "pho",
        "Fish",
        "Who knows what’s in the broth?",
        "Ask whoever made the stock.",
        "Is fish sauce used in the stock?",
        "Which toppings come premixed?",
    ),
    Subject(
        "Fried chicken",
        "chicken",
        "Wheat",
        "Crispy coating. Two questions.",
        "Check the coating and the fryer.",
        "What flour is used in the coating?",
        "Does the fryer also cook breaded foods?",
    ),
    Subject(
        "Noodles",
        "noodles",
        "Peanuts",
        "No peanuts on top. And inside?",
        "The sauce could be mixed ahead of time.",
        "Is there peanut paste in the sauce?",
        "Can the cook use a separate clean wok?",
    ),
    Subject(
        "Steak",
        "steak",
        "Milk",
        "What hit the pan after the steak?",
        "Ask about the last step in the pan.",
        "Is the steak basted with butter?",
        "Can you cook it in a clean pan without dairy?",
    ),
    Subject(
        "Sandwiches",
        "sub",
        "Eggs",
        "Egg allergy? Look past the mayo.",
        "There’s still the bread and the spreader.",
        "Is there egg in the bread?",
        "Can you use a clean knife and board?",
    ),
    Subject(
        "Hummus",
        "mezze",
        "Sesame",
        "One dip. What’s in the blend?",
        "Toppings are only part of the story.",
        "Is there tahini in the hummus?",
        "Which other dips share the blender?",
    ),
    Subject(
        "Oysters",
        "oysters",
        "Shrimp",
        "What’s on the other side of the ice?",
        "Look at the whole display.",
        "Are shrimp stored next to the oysters?",
        "Do you use separate serving tools?",
    ),
    Subject(
        "Gelato",
        "gelato",
        "Pistachios",
        "Where did that scoop just go?",
        "Flavors can share a serving tool.",
        "Is pistachio in this flavor?",
        "Can you use a clean scoop and fresh tub?",
    ),
    Subject(
        "Lattes",
        "latte",
        "Milk",
        "Oat milk. Same steam wand?",
        "Check how the drink gets made.",
        "Can you check the milk carton?",
        "How do you clean the wand and pitcher?",
    ),
    Subject(
        "Cookies",
        "cookie",
        "Peanuts",
        "What baked on that tray first?",
        "The tray matters as much as the dough.",
        "Is peanut butter in this batch?",
        "Do peanut cookies share the pans?",
    ),
    Subject(
        "Fish and chips",
        "fillet",
        "Eggs",
        "Egg allergy? Check the dip too.",
        "Ask about the batter and the sauce.",
        "Does the batter contain egg?",
        "Is there egg in the tartar sauce?",
    ),
    Subject(
        "Smoothie bowls",
        "smoothie",
        "Almonds",
        "The crunch on top came from where?",
        "Ask to see the granola label.",
        "Does the granola have almonds?",
        "Is almond butter used in this blender?",
    ),
    Subject(
        "Focaccia",
        "focaccia",
        "Sesame",
        "Plain bread. What’s underneath?",
        "Ask about the bottom of the loaf.",
        "Do you use sesame in the dough?",
        "Does it bake beside seeded bread?",
    ),
    Subject(
        "Spring rolls",
        "summer",
        "Peanuts",
        "Is it only in the dipping sauce?",
        "Check the filling before skipping the dip.",
        "Are peanuts in the filling?",
        "Can you use a clean prep board?",
    ),
    Subject(
        "Crème brûlée",
        "custard",
        "Tree nuts",
        "That crisp top tells half the story.",
        "The custard may be made in batches.",
        "Are any nuts in the custard?",
        "Do you share tools with nut desserts?",
    ),
]
FORMATS = ("field", "ticket", "screen", "counter", "pantry")
HOOKS = ("curiosity", "pressure", "checklist", "specific")
IDS = (
    "oil",
    "pesto",
    "salsa",
    "dough",
    "tray",
    "dip",
    "egg",
    "pan",
    "base",
    "roll",
    "bun",
    "bowl",
    "broth",
    "flour",
    "wok",
    "butter",
    "bread",
    "blend",
    "ice",
    "scoop",
    "foam",
    "bake",
    "batter",
    "oats",
    "loaf",
    "wrap",
    "sugar",
)

# Real planning dilemmas, never customer quotations or accounts of a call.
PRESSURE = (
    "Sharing fries? Ask before the basket lands.",
    "Last to order? Two questions for pesto.",
    "Group taco order? Check the salsa first.",
    "Splitting pizza with a milk allergy?",
    "One pastry left. What shared its tray?",
    "Dumplings for the table? Check the dip.",
    "Egg allergy on ramen night?",
    "Brunch rush? Ask before the first flip.",
    "Ordering curry for the group?",
    "Sushi night. Can you share a platter?",
    "Sesame allergy in the burger line?",
    "Salad already tossed? Ask this.",
    "Fish allergy? Check the pho broth.",
    "Sharing fried chicken? Check the coating.",
    "Takeout noodles. Did you check the sauce?",
    "Steak night with a milk allergy?",
    "Lunch rush? Check more than the mayo.",
    "Sharing hummus with a sesame allergy?",
    "Oyster bar. What shares the ice?",
    "Gelato line moving too fast?",
    "Milk allergy at a busy café?",
    "A box of cookies for everyone?",
    "Fish and chips with an egg allergy?",
    "Smoothie bowl. Can you skip the crunch?",
    "Bread for the table? Check the loaf.",
    "Spring rolls. Can you skip the sauce?",
    "One dessert to share. What’s inside?",
)


def key_code(day, slot, subject):
    # Short, legible, non-secret attribution codes. Never recycle within a campaign.
    alphabet = "23456789abcdefghjkmnpqrstuvwxyz"
    n = (date.fromisoformat(day) - date(2026, 1, 1)).days
    suffix = ""
    while n > 0:
        n, r = divmod(n, len(alphabet))
        suffix = alphabet[r] + suffix
    return IDS[subject] + "-" + (suffix or day.replace("-", ""))


def story(subject, edition=0):
    """A stored plan without an edition refers to the original question pair."""
    base = SUBJECTS[subject]
    if edition == 0:
        return base
    if not 1 <= edition <= len(ANGLES[IDS[subject]]):
        raise ValueError("Unknown story edition")
    a = ANGLES[IDS[subject]][edition - 1]
    return replace(base, avoid=a.avoid, hook=a.hook, reveal=a.reveal, first=a.first, second=a.second, angle=a)


def stories():
    for edition in range(4):
        for subject in range(len(SUBJECTS)):
            yield subject, edition, story(subject, edition)


def allergy_screen(subject, edition):
    """Use the same genuine capture whenever two example dishes share an allergen."""
    if not edition:
        return IDS[subject]
    allergy = story(subject, edition).avoid
    for i, s in enumerate(SUBJECTS):
        if s.avoid == allergy:
            return IDS[i]
    return "select-" + allergy.casefold().replace(" ", "-")


def hook_for(s, style):
    if s.angle:
        return {
            "curiosity": s.hook,
            "specific": f"Checking {s.food.lower()} for {s.avoid.lower()}?",
            "checklist": f"{s.food}. Two checks for {s.avoid.lower()}.",
            "pressure": s.angle.pressure,
        }[style]
    return {
        "curiosity": s.hook,
        "specific": f"{s.food} and a food allergy?",
        "checklist": f"Two questions before you order {s.food.lower()}.",
        "pressure": PRESSURE[SUBJECTS.index(s)],
    }[style]


def allocate(options, styles, formats, prior, compare):
    """Give underused topics a turn. Prefer fresh wording even if a different visual is available."""
    if len(prior) < 21:
        unused = [i for i in options if not any(r["plan"]["subject"] == i for r in prior)]
        return unused[:3], styles[:3]
    order = [r["plan"] for r in sorted(prior, key=lambda r: r["day"], reverse=True)]
    past = {(p["subject"], p["style"], p["format"]) for p in order}
    hooks = {(p["subject"], p["style"]) for p in order[:90]}
    actual_openings = {p.get("hook") for p in order[:270]}
    looks = {(p["subject"], p["format"]) for p in order[:60]}
    frequency = Counter(p["subject"] for p in order)
    openers = Counter(p["style"] for p in order[:30])
    choices = [tuple(styles)] if compare else list(permutations(styles, 3))
    candidates = {
        i: story(i, next(((p.get("edition", 0) + 1) % 4 for p in order if p["subject"] == i), 0)) for i in options
    }

    def penalty(i, opener, fmt):
        return (
            1000000 * int(hook_for(candidates[i], opener) in actual_openings)
            + 100000 * int((i, opener, fmt) in past)
            + 10000 * int((i, opener) in hooks)
            + 500 * int((i, fmt) in looks)
            + 20 * frequency[i]
            + openers[opener]
        )

    cost = {(i, opener, fmt): penalty(i, opener, fmt) for i in options for opener in styles for fmt in formats}

    def score(item):
        (a, b, c), (x, y, z) = item
        return cost[a, x, formats[0]] + cost[b, y, formats[1]] + cost[c, z, formats[2]]

    return min(((trio, words) for trio in permutations(options, 3) for words in choices), key=score)


def plan(day, history):
    """Exactly three complementary stories. One discovery slot; avoid repeating yesterday's subjects."""
    report = insights(history)
    rng = random.Random("tablecall:" + day)
    prior = [r for r in history if r["day"] < day]
    newest = sorted(prior, key=lambda a: a["day"], reverse=True)
    recent = {r["plan"]["subject"] for r in newest[:21]}
    # Complete each round of 27 foods before starting another. Persist the position
    # in a plan so day 91 can continue after the ledger trims its oldest rows.
    previous = newest[0]["plan"] if newest else {}
    offset = (previous.get("round_offset", len(prior) - 3) + 3) % len(SUBJECTS)
    used = {r["plan"]["subject"] for r in newest[:offset]}
    formats = list(FORMATS[:3])
    if prior:
        # Keep one product demo. Rotate the other two positions across visual treatments.
        latest = sorted(prior, key=lambda r: r["day"], reverse=True)[:21]
        usage = Counter(r["plan"]["format"] for r in latest)
        storytelling = [fmt for fmt in FORMATS if fmt != "screen" and (fmt != "pantry" or len(prior) >= 6)]
        rng.shuffle(storytelling)
        formats = sorted(storytelling, key=lambda fmt: usage[fmt])[:2] + ["screen"]
        rng.shuffle(formats)
    options = [i for i in range(len(SUBJECTS)) if i not in recent | used]
    if len(options) < 3:
        # An older build could finish a round without using every subject.
        options = [i for i in range(len(SUBJECTS)) if i not in recent]
    rng.shuffle(options)
    if not prior:
        options = [0, 1, 2]
    plans = []
    styles = list(HOOKS)
    rng.shuffle(styles)
    if not prior:
        styles = ["curiosity", "pressure", "checklist"]
    leader = report["suggestion"] or report["replicate"]
    diagnostic = report["diagnosis"]
    if leader and prior:
        comparator = report["comparator"]
        styles.remove(leader)
        styles.remove(comparator)
        styles = [leader, comparator, styles[0]]
        rng.shuffle(styles)
        examples = {r["plan"]["style"]: r["plan"]["format"] for r in prior if r["code"] in report["evidence"]}
        for _ in range(3):
            if all(examples.get(k) != formats[i] for i, k in enumerate(styles) if k in (leader, comparator)):
                break
            formats = formats[1:] + formats[:1]
    selected, styles = allocate(options, styles, formats, prior, bool(leader))
    for slot, fmt in enumerate(formats):
        style = styles[slot]
        idx = selected[slot]
        last_story = next((r["plan"] for r in newest if r["plan"]["subject"] == idx), None)
        edition = 0 if last_story is None else (last_story.get("edition", 0) + 1) % 4
        s = story(idx, edition)
        code = key_code(day, slot, idx)
        hook = hook_for(s, style)
        # Keep both comparison clips on the original CTA. Change only the exploratory slot.
        compared = style in {leader, report["comparator"]}
        test = bool(diagnostic["action"] and not compared and (leader or slot == 2))
        action = diagnostic["action"] if test else "build"
        prompt = {
            "build": "Build your own list in Tablecall.",
            "card": "Make a question card to show staff in Tablecall.",
            "carry": "Reuse your questions across restaurants in one Tablecall tab.",
            "next": "Try Tablecall before your next dinner out.",
        }[action]
        caption = (
            f"{hook}\n\n{s.reveal}\n\nAsk the kitchen\n1. {s.first}\n2. {s.second}\n\n"
            "Always confirm with staff when ordering. An answer can’t guarantee safety.\n\n"
            f"{prompt} Link in bio · optional code {code.upper()}.\n"
            "Illustrative food imagery and synthetic narration. No restaurant response is shown.\n#FoodAllergies #SanFranciscoFood #DiningOut"
        )
        plans.append(
            {
                "subject": idx,
                "edition": edition,
                "round_offset": offset,
                "story": {"food": s.food, "allergy": s.avoid, "questions": [s.first, s.second]},
                "format": fmt,
                "style": style,
                "action": action,
                "code": code,
                "hook": hook,
                "day": day,
                "slot": slot,
                "caption": caption,
                "seconds": 18,
                "version": 3,
                "measurement": 3,
                "rationale": diagnostic["observation"] + " " + diagnostic["test"]
                if test
                else report["reason"]
                if (compared or (slot == 0 and not leader))
                else "Explore a different opening and format.",
                "evidence": diagnostic["codes"] if test else report["evidence"] if compared else [],
            }
        )
    return plans
