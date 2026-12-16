"""Approved editorial material only. Never read diner information, restaurant claims or conversations."""

import random
from dataclasses import dataclass
from datetime import date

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


# These are questions, not facts about any particular dish, recipe or establishment.
SUBJECTS = [
    Subject(
        "Fries",
        "fries",
        "Shellfish",
        "What hit the oil before these fries?",
        "The menu can’t show you the fryer.",
        "Is shellfish cooked in the same oil?",
        "Is a separate fryer available?",
    ),
    Subject(
        "Pesto",
        "rigatoni",
        "Tree nuts",
        "Pesto isn’t one recipe.",
        "No nuts on top? Check what went in the blender.",
        "Which nuts go into the sauce?",
        "Is the blender shared with other sauces?",
    ),
    Subject(
        "Tacos",
        "tacos",
        "Peanuts",
        "Spot the peanuts. Can you?",
        "Look past the toppings. Ask about the salsa.",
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
        "The pastry case has a backstory.",
        "Is there almond flour in the pastry?",
        "Are the same tongs used for almond pastries?",
    ),
    Subject(
        "Dumplings",
        "dumplings",
        "Sesame",
        "What’s hiding in the dip?",
        "The wrapper, filling and sauce each need a question.",
        "Is sesame oil used in the filling?",
        "What goes into the dipping sauce?",
    ),
    Subject(
        "Ramen",
        "ramen",
        "Eggs",
        "Skip the egg. Check the noodles.",
        "A change on top doesn’t change the broth.",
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
        "Find out what’s already been tossed together.",
        "Do you use pine nuts in the dressing?",
        "Can you start over in a clean bowl?",
    ),
    Subject(
        "Pho",
        "pho",
        "Fish",
        "Who knows what’s in the broth?",
        "Ask for a check with the person who made it.",
        "Is fish sauce used in the stock?",
        "Which toppings come premixed?",
    ),
    Subject(
        "Fried chicken",
        "chicken",
        "Wheat",
        "Crispy coating. Two questions.",
        "Start with the breading. Follow it to the fryer.",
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
        "Steak and a milk allergy?",
        "Ask about the finish, right before it leaves the pan.",
        "Is the steak basted with butter?",
        "Can you cook it in a clean pan without dairy?",
    ),
    Subject(
        "Sandwiches",
        "sub",
        "Eggs",
        "No mayo. Done?",
        "There’s still the bread and the spreader.",
        "Is there egg in the bread?",
        "Can you use a clean knife and board?",
    ),
    Subject(
        "Hummus",
        "mezze",
        "Sesame",
        "One dip. What’s in the blend?",
        "Ask about the whole batch before swapping toppings.",
        "Is there tahini in the hummus?",
        "Which other dips share the blender?",
    ),
    Subject(
        "Oysters",
        "oysters",
        "Shrimp",
        "What’s on the other side of the ice?",
        "Think about what touches the seafood on display.",
        "Are shrimp stored next to the oysters?",
        "Do you use separate serving tools?",
    ),
]
FORMATS = ("field", "ticket", "screen")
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


def hook_for(s, style):
    return {
        "curiosity": s.hook,
        "specific": f"{s.food} + a food allergy?",
        "checklist": f"Two questions before you order {s.food.lower()}.",
        "pressure": f"Ordering {s.food.lower()}? Pause here.",
    }[style]


def plan(day, history):
    """Exactly three complementary stories. One discovery slot; avoid repeating yesterday's subjects."""
    report = insights(history)
    rng = random.Random("tablecall:" + day)
    prior = [r for r in history if r["day"] < day]
    recent = {r["plan"]["subject"] for r in sorted(prior, key=lambda a: a["day"], reverse=True)[:15]}
    used = {(r["plan"]["subject"], r["plan"]["format"], r["plan"]["style"]) for r in prior}
    formats = list(FORMATS)
    if prior:
        rng.shuffle(formats)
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
    for slot, fmt in enumerate(formats):
        style = styles[slot]
        idx = next((i for i in options if (i, fmt, style) not in used), options[0])
        options.remove(idx)
        s = SUBJECTS[idx]
        code = key_code(day, slot, idx)
        hook = hook_for(s, style)
        caption = (
            f"{hook}\n\n{s.reveal}\n\nAsk the kitchen:\n1. {s.first}\n2. {s.second}\n\n"
            "Always confirm with staff when ordering. An answer can’t guarantee safety.\n\n"
            f"Build your own list in Tablecall. Link in bio · optional code {code.upper()}.\n"
            "Illustrative food imagery. No restaurant response is shown.\n#FoodAllergies #SanFranciscoFood #DiningOut"
        )
        plans.append(
            {
                "subject": idx,
                "format": fmt,
                "style": style,
                "code": code,
                "hook": hook,
                "day": day,
                "slot": slot,
                "caption": caption,
                "seconds": 18,
                "version": 1,
                "rationale": report["reason"]
                if (style in {leader, report["comparator"]} or (slot == 0 and not leader))
                else "Explore a different opening and format.",
                "evidence": report["evidence"] if style in {leader, report["comparator"]} else [],
            }
        )
    return plans
