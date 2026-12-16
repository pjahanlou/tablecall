from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .followups import matches
from .store import ALLERGENS, DAY, PLACES, SF, TOPICS


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    place: str = Field(max_length=120)
    scope: Literal["dish", "kitchen"]
    dish: str = Field(default="", max_length=54)
    allergens: list[str] = Field(min_length=1, max_length=4)
    topics: list[str] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def valid(self):
        if self.place not in PLACES:
            raise ValueError("Place unavailable")
        if not set(self.allergens) <= set(ALLERGENS) or not set(self.topics) <= set(TOPICS) | matches(self).keys():
            raise ValueError("Choose listed options")
        if len(set(self.allergens)) != len(self.allergens) or len(set(self.topics)) != len(self.topics):
            raise ValueError("Duplicate selections")
        if self.scope == "kitchen" and self.dish:
            raise ValueError("Choose one scope")
        if self.scope == "dish" and (
            not re.fullmatch(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ ’'&-]{1,53}", self.dish) or len(self.dish.split()) > 8
        ):
            raise ValueError("Please use only a dish name")
        return self


class Preview(Selection):
    code: str = Field(default="", max_length=24, pattern="^[a-z0-9-]*$")


class Approval(Selection):
    consent: Literal[True]
    token: str = Field(max_length=180)
    code: str = Field(default="", max_length=24, pattern="^[a-z0-9-]*$")


def say_list(words):
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " or " + words[-1]


def questions(s):
    allergens = say_list([v.lower() for v in s.allergens])
    item = s.dish or "any dishes on your menu"
    prompts = {
        "ingredients": (
            f"Do you use {allergens} in {item}, including sauces, oils or garnishes?"
            if s.dish
            else f"Where, if anywhere, do you use {allergens} in your kitchen?"
        ),
        "accommodations": (
            f"Could you prepare {s.dish} without {allergens}? What would need to change?"
            if s.dish
            else f"What options, if any, can you offer someone with an allergy to {allergens}?"
        ),
        "cross_contact": f"Could {allergens} come into contact with {'the ' + s.dish if s.dish else 'other food'} through shared surfaces, pans or utensils? What precautions can you take?",
        "fryer": f"Do you share fryer oil or equipment with anything that contains {allergens}?",
        "labels": (
            f"Do any package labels or supplier notes for {s.dish} mention {allergens}, including warnings about traces?"
            if s.dish
            else f"Can you check package labels or supplier notes for {allergens}, including warnings about traces?"
        ),
    }
    extras = matches(s)
    # Always establish the approved dish and the complete allergy list before a follow-up.
    return [
        {"topic": t, "question": (prompts[t] if t in prompts else extras[t])}
        for t in ("ingredients", *extras, *TOPICS[1:])
        if t in s.topics
    ]


def window(r, now):
    if not r or r["optout"] or r["expires"] <= now:
        return None
    local = datetime.fromtimestamp(now, SF)
    # Only partner-specified windows. Leave five minutes at the end for a complete call.
    for i in range(3):
        date = local + timedelta(days=i)
        if str(date.weekday()) not in r["days"]:
            continue
        midnight = date.replace(hour=0, minute=0, second=0, microsecond=0)
        start = max(now, int((midnight + timedelta(minutes=r["opens"])).timestamp()))
        end = int((midnight + timedelta(minutes=r["closes"])).timestamp())
        if start + 300 <= min(end, r["expires"]) and start - now <= DAY:
            return start
    return None


def eligible(r, s):
    # Never send arbitrary user text to a public phone. Menu names are reviewed at onboarding.
    return not s.dish or (r and s.dish.casefold() in [x.casefold() for x in json.loads(r["dishes"])])
