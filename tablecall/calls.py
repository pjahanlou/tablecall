"""One attempt, explicit consent, conversational questions and readbacks. No audio recordings."""

from __future__ import annotations

import json
import os
import re
import time
from urllib.parse import parse_qsl

import httpx
from cryptography.fernet import InvalidToken
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

from .questions import say_list, window
from .store import ACTIVE, PLACES, count


def location(place):
    p = PLACES.get(place)
    return {k: p[k] for k in ("record", "dba", "name", "street", "area")} if p else None


def permission_for(store, place, number, source, reference):
    return store.pack(dict(location=location(place), number=number, source=source, evidence=reference))


def registered(store, r):
    """Permission must identify this business even if its old slug or permit is reused."""
    if not r or r["optout"] or not location(r["place"]):
        return False
    try:
        saved = store.unpack({"payload": r["permission"]})
    except (InvalidToken, TypeError, ValueError):
        return False
    return (
        isinstance(saved, dict)
        and saved.get("location") == location(r["place"])
        and saved.get("number") == r["number"]
        and saved.get("source") == r["source"]
        and bool(saved.get("evidence"))
    )


def origin():
    return (os.getenv("PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")


def enabled():
    return bool(
        os.getenv("CALLS_ENABLED") == "yes"
        and re.fullmatch(r"https://[a-zA-Z0-9.-]+", origin())
        and re.fullmatch(r"AC[0-9a-fA-F]{32}", os.getenv("TWILIO_ACCOUNT_SID", ""))
        and os.getenv("TWILIO_AUTH_TOKEN")
        and re.fullmatch(r"\+1[2-9]\d{9}", os.getenv("TWILIO_FROM", ""))
        and re.fullmatch("[1-9][0-9]{0,6}", os.getenv("CALL_LIMIT", ""))
    )


def capacity(c, *, dispatch=False):
    # Lifetime allowance on this volume, not a rolling limit. Reserve even on ambiguous timeouts.
    if not enabled():
        return False
    spent = c.execute("SELECT count(*) FROM attempts").fetchone()[0]
    if not dispatch:
        # The submit transaction reserves one slot for every queued request.
        # A cancelled request releases the slot. Dispatch converts one reservation to an attempt.
        spent += c.execute("SELECT count(*) FROM requests WHERE status='queued'").fetchone()[0]
    return spent < int(os.environ["CALL_LIMIT"])


def busy(c, place, now):
    return (
        c.execute(
            """SELECT 1 FROM requests WHERE place=? AND status IN ('queued','dialing','ringing','talking')
       UNION ALL SELECT 1 FROM attempts WHERE place=? AND created>? LIMIT 1""",
            (place, place, now - 86400),
        ).fetchone()
        is not None
    )


def record(store, c, row, p, status, now):
    if row["status"] not in ACTIVE:
        return
    if status not in ACTIVE:
        for q in p.get("questions", []):
            if not q.get("confirmed"):
                q.pop("text", None)
                q.pop("unclear", None)
    c.execute(
        "UPDATE requests SET status=?,payload=?,changed=? WHERE id=?", (status, store.pack(p), now, row["id"])
    )
    if status in ("answered", "inconclusive", "unanswered", "declined", "failed"):
        count(c, row["campaign"], status)
        if status in ("answered", "inconclusive") and any(a.get("confirmed") for a in p["questions"]):
            count(c, row["campaign"], "response")


def discard_answers(payload):
    payload.pop("role", None)
    payload.pop("consent", None)
    payload["questions"] = [{k: q[k] for k in ("question", "topic")} for q in payload["questions"]]


def withdraw_active(store, c, place, now):
    """Immediately withhold any unshared conversation, even if no further callback arrives."""
    c.execute("UPDATE requests SET status='cancelled',changed=? WHERE place=? AND status='queued'", (now, place))
    rows = c.execute(
        "SELECT * FROM requests WHERE place=? AND status IN ('dialing','ringing','talking')", (place,)
    ).fetchall()
    for row in rows:
        payload = store.unpack(row)
        discard_answers(payload)
        record(store, c, row, payload, "declined", now)


def reserve(store, now):
    with store.db(True) as c:
        row = c.execute(
            "SELECT * FROM requests WHERE status='queued' AND due<=? ORDER BY due LIMIT 1", (now,)
        ).fetchone()
        if not row:
            return None
        r = c.execute("SELECT * FROM restaurants WHERE place=?", (row["place"],)).fetchone()
        p = store.unpack(row)
        if (
            not capacity(c, dispatch=True)
            or not registered(store, r)
            or p.get("location") != location(row["place"])
            or window(r, now) != now
            or p["number"] != r["number"]
            or p["verified"] != r["verified"]
            or (p["dish"] and p["dish"].casefold() not in [s.casefold() for s in json.loads(r["dishes"])])
            or c.execute(
                "SELECT 1 FROM attempts WHERE number_hash=? AND created>?",
                (store.digest(r["number"]), now - 86400),
            ).fetchone()
        ):
            record(store, c, row, p, "failed", now)
            return None
        c.execute(
            "INSERT INTO attempts(id,created,place,number_hash) VALUES(?,?,?,?)",
            (row["id"], now, row["place"], store.digest(r["number"])),
        )
        p["started"] = now
        p["from"] = os.environ["TWILIO_FROM"]
        record(store, c, row, p, "dialing", now)
        return row["id"], r["number"]


def endpoint():
    return "https://api.twilio.com/2010-04-01/Accounts/" + os.environ["TWILIO_ACCOUNT_SID"] + "/Calls"


def auth():
    return os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]


def dial(store, now=None):
    job = reserve(store, now or int(time.time()))
    if not job:
        return False
    key, number = job
    base = f"{origin()}/voice/{key}"
    sid = None
    try:
        res = httpx.post(
            endpoint() + ".json",
            auth=auth(),
            data={
                "To": number,
                "From": os.environ["TWILIO_FROM"],
                "Url": base + "/start",
                "Method": "POST",
                "StatusCallback": base + "/status",
                "StatusCallbackMethod": "POST",
                "StatusCallbackEvent": "completed",
                "TimeLimit": "280",
                "Timeout": "24",
                "Record": "false",
            },
            timeout=15,
        )
        res.raise_for_status()
        sid = res.json()["sid"]
        if not re.fullmatch(r"CA[\da-fA-F]{32}", sid):
            sid = None
    except (httpx.HTTPError, KeyError, ValueError):
        # Never retry an ambiguous POST; a signed callback can still bind the call while dialing.
        pass
    with store.db(True) as c:
        row = c.execute("SELECT * FROM requests WHERE id=?", (key,)).fetchone()
        if row and row["status"] == "dialing" and sid:
            p = store.unpack(row)
            p["sid"] = sid
            record(store, c, row, p, "ringing", int(time.time()))
    return True


def valid_form(path, body, signature):
    if not signature or not os.getenv("TWILIO_AUTH_TOKEN") or not origin():
        return
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=100)
        data = dict(pairs)
        if len(data) != len(pairs):
            return
        if not RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).validate(origin() + path, data, signature):
            return
        if data.get("AccountSid") != os.environ.get("TWILIO_ACCOUNT_SID") or not re.fullmatch(
            r"CA[a-fA-F0-9]{32}", data.get("CallSid", "")
        ):
            return
        return data
    except (ValueError, UnicodeError, TypeError):
        return


def say(r, text):
    r.say(text, voice=os.getenv("VOICE", "Polly.Joanna-Neural"), language="en-US")


def introduction(place_id, number_of_questions):
    """The exact opening shown for approval. The divider separates the keypad prompt."""
    place = PLACES[place_id]["name"]
    quantity = ("one question", "two questions", "three questions", "four questions")[number_of_questions - 1]
    return (
        f"Hi, this is Tablecall’s automated assistant, calling {place} for a diner. "
        f"Could I ask {quantity} about a food allergy? "
        "We use Twilio to transcribe your answers and share them privately with the diner for seven days. "
        "We don’t record audio. |If you work here and agree, press one. "
        "Otherwise, you can hang up. Press nine to stop future calls."
    )


def bye(text=""):
    r = VoiceResponse()
    if text:
        say(r, text)
    r.hangup()
    return str(r)


def ask(key, p, step, text, keys=False, pause=0):
    # Single-use turn URL makes signed webhook replays idempotent.
    p["turn"] = p.get("turn", 0) + 1
    p["step"] = step
    r = VoiceResponse()
    if pause:
        say(r, "Sure, I'll give you a moment.")
        r.pause(length=pause)
    opts = {
        "action": f"{origin()}/voice/{key}/turn-{p['turn']}",
        "action_on_empty_result": True,
        "method": "POST",
        "timeout": 7,
        "num_digits": 1,
    }
    if not keys:
        opts.update({"speech_timeout": "2", "language": "en-US", "input": "speech dtmf"})
    else:
        opts.update({"input": "dtmf"})
    if step in ("consent", "confirm"):
        # Finish the disclosure/readback before allowing an affirmative key or voice response.
        lead, text = text.rsplit("|", 1)
        say(r, lead)
    g = r.gather(**opts)
    say(g, text)
    return str(r)


def role(text):
    text = text.replace("’", "'")
    if re.search(
        r"\b(they|their|s?he|her|him|my|our|them|said|says|told|talk to|someone|only|away|busy|used to|outside|have to|waiting|i.m no|need|speak to|with|for|looking|reach|on behalf|don.t|isn.t|doesn.t|can.t|not|is not|aren.t|no|ask|get|let|find)\b",
        text,
        re.I,
    ):
        return "Staff · role unclear"
    for word, label in (
        ("chef", "Chef"),
        ("cook", "Cook"),
        ("owner", "Owner"),
        ("manager", "Manager"),
        ("manage", "Manager"),
        ("kitchen", "Kitchen staff"),
        ("server", "Server"),
        ("waiter", "Server"),
        ("host", "Host"),
        ("front", "Front of house"),
        ("cashier", "Cashier"),
    ):
        if re.search(r"\b" + word + r"\b", text.lower()):
            return label
    return "Staff · role unclear"


def uncertain(s):
    if (
        len(s.split()) < 3
        or re.search(
            r"\b(?:no (?:chance|possibility|danger)|100 (?:percent|per cent)|one hundred percent|shouldn.t be|never a problem|completely free|could change|can change|we.ll (?:do our best|try)|can.t promise|no way to be sure|unsure|it.s (?:ok|okay)|will be (?:ok|okay))\b|100\s*%",
            s,
            re.I,
        )
        or re.search(
            r"\b(?:we can (?:do|handle|manage) (?:it|that)|absolutely|totally|of course|allergen[ -]?free|no (?:worries|issues?|concerns?|risk)|you.re good|you.ll be|don.t worry|depends? on|have no (?:information|clue)|not familiar|hard to say|would have to|no way to|no guarantees?|not confident|i.d say|won.t promise|can.t remember|to my knowledge|it varies|can vary|most of the time|it.s okay|almost always|probably|unconfirmed|possible|occasionally|not 100|don.t remember|don.t recall|not aware|need to check|not quite sure|i suppose|no promises)\b",
            s,
            re.I,
        )
        or re.search(
            r"\b(safe|guaranteed|guarantee|fine|should|have to|can.t|cannot|might|could be|unclear|probably|unlikely|may|i.d need|i suppose|not really|hope|never had|no problem|all good)\b",
            s,
            re.I,
        )
    ):
        return True
    return bool(
        re.search(
            r"\b(unsure|maybe|probably|might|think|guess|depends|not sure|not certain|don.t know|no idea|not know|uncertain|can.t (say|confirm|guarantee)|possibly|sometimes|usually|normally|believe|unclear|ask|check|no clue|can.t tell|should be|not positive|as far as|generally|change[sd]?|it varies|have to see|not always|not entirely|no promises|allergy.free|risk.free|pretty sure|could have|i imagine|i assume|best to)\b",
            s.lower(),
        )
    )


def usable(s, confidence):
    # The transcript is never used to infer safety. Don't display low quality or potentially personal text.
    # Keep the privacy check for e.g. "contact me" without rejecting "cross-contact".
    screened = re.sub(
        r"\bcross[\s‐‑–-]+contact\b(?!\W+(?:me|him|her|them|us|info\w*|number|details|via)\b)",
        "crosscontact",
        s,
        flags=re.I,
    )
    return (
        0.85 <= confidence <= 1
        and 1 <= len(s) <= 260
        and not re.search(
            r"\b(?:contact|reach me|reach (?:him|her|us) at|ask for|address|cellphone|my (?:number|mobile)|i go by|name is|speaking here|this is (?!a\b|an\b|the\b|our\b)|(?:at|dot) (?:com|net|org|gmail|hotmail|yahoo|outlook)|(?:i.m|i am) (?!a\b|an\b|the\b|not\b|unsure\b|sure\b|certain\b|sorry\b|afraid\b|unable\b|checking\b|pretty\b|just\b|going\b|looking\b|happy\b))",
            screened,
            re.I,
        )
        and not re.search(
            r"@|https?:|www\.|\d[\d .()+-]{4,}\d|\b(my name|call me|at gmail|e-?mail|phone number|my address|i.m named|live at|this is my|speak to|text me|my cell)\b|\b(?:(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)[ ,.\-]+){4}",
            s,
            re.IGNORECASE,
        )
        and not any(ord(x) < 32 for x in s)
    )


def wants_repeat(text):
    return bool(
        re.search(
            r"\b(repeat|say (?:that|it) again|pardon|come again|which dish|couldn.t (?:hear|catch)|didn.t (?:hear|catch)|what was (?:that|the question)|say it slower)\b",
            text,
            re.I,
        )
    )


def context_request(text, payload):
    """Use only what the diner approved. A staff question is never a kitchen answer."""
    s = " ".join(re.sub(r"[^a-z' ]", " ", text.casefold().replace("’", "'")).split())
    s = s.replace("what's ", "what is ").replace("what're ", "what are ")
    if re.search(
        r"\b(how (?:serious|bad|severe|sensitive|allergic)|(?:is (?:this|it|that)|are they) (?:a )?(?:severe|life threatening|really allergic)|is (?:it|this) (?:just )?a preference|can they (?:eat|have|tolerate)|do they (?:carry|have) (?:an? )?epi)\b",
        s,
    ):
        return (
            "I can’t speak to severity or what they can eat. I’m only asking about the food and how it’s prepared."
        )
    if re.search(
        r"\b(who (?:is|are) (?:this|you|they|the diner)|who's (?:this|calling)|are you (?:an? )?(?:robot|person|human|bot|ai)|what is table ?call|why are you calling)\b",
        s,
    ):
        return "I’m Tablecall’s automated assistant. A diner asked me to check with your kitchen before ordering."
    if re.search(
        r"\b((?:whose|what|which) (?:is |s )?(?:the |their |your |the guest s )?(?:order|name|reservation|booking|party)|who is (?:it|this) for|when (?:are|will) they|who (?:placed|made)|what time (?:do|are|is)|(?:have|get) (?:a |the |their )?(?:name|phone number))\b",
        s,
    ):
        return "This isn’t an order or reservation. I don’t have personal details to share."
    if re.search(
        r"\b(?:what|which) (?:is |s |are |was |were )?(?:that |the |their |food |the food )?(?:allerg\w*|ingredient|nut|nuts|dish|item|food|plate|menu item)|\bwhat (?:are|were) they allergic to\b|\bwhat did you say (?:it|they)\b",
        s,
    ):
        allergens = say_list([a.lower() for a in payload["allergens"]])
        item = payload["dish"] or "the whole kitchen"
        return f"The question is about {allergens}. They’re asking about {item}."
    if re.search(r"\bwhat (?:is|does|do you mean by|s) (?:a |the )?cross ?contact\b", s):
        return (
            "By cross-contact, I mean small amounts of an ingredient getting into other food during preparation."
        )
    return None


def agreed(text, confidence):
    """Allow natural short replies, never a leading yes that has exceptions after it."""
    words = " ".join(re.sub(r"[.,!?]", " ", text.casefold().replace("’", "'")).split())
    return bool(
        0.85 <= confidence <= 1
        and re.fullmatch(
            r"(?:(?:yes|yeah|yep|yup|yes ma'am|yes sir) )?(?:yes|yeah|correct|right|yep|yup|that's right|that is right|that is correct|that's correct|that.s exactly right|exactly|you got it|that's it|that's what i said|you heard (?:me|that) right)",
            words,
        )
    )


def clarification(question, allergens):
    """Flag obvious gaps. Never turn a missing keyword or a transcript into ingredient facts."""
    t = question["text"].casefold()
    if uncertain(t):
        return "The wording may be uncertain or too brief. Ask staff to clarify."
    if question["topic"] in ("ingredients", "labels"):
        # For a multi-allergy question, a reply about one ingredient cannot close the others.
        words = [a.casefold() for a in allergens]

        def mentioned(word):
            return re.search(r"\b" + re.escape(word.removesuffix("s")) + r"s?\b", t)

        if not all(mentioned(word) for word in words):
            return "This reply may not address every allergy. Check each ingredient with staff."
        if question["topic"] == "labels" and not re.search(
            r"\b(labels?|packag\w*|supplier\w*|manufacturer\w*|warnings?|traces?|boxes|box|bag|bottle|list\w*)\b",
            t,
        ):
            return "It’s unclear which package or supplier information was checked. Ask about current labels."
    elif question["topic"] == "accommodations" and not re.search(
        r"\b(without|omit\w*|leave|alternative\w*|swap\w*|instead|substitut\w*|prepare\w*|replace\w*|remove\w*|separate\w*|option\w*|offer\w*|hold the|skip|on the side|fresh|change|different|dedicated|clean\w*|wash\w*)\b",
        t,
    ):
        return "The changes the kitchen can make are still unclear."
    elif question["topic"] == "cross_contact" and not re.search(
        r"\b(cross[ -]?(?:contact|contamination)|shared?|separate\w*|clean\w*|wash\w*|saniti[zs]\w*|dedicated|pans?|pots?|surfaces?|utensils?|knives|knife|gloves?|boards?|equipment|grills?|stations?|woks?|fryers?|tools?)\b",
        t,
    ):
        return "Ask how shared equipment is handled. The precautions are unclear."
    elif question["topic"] == "fryer" and not re.search(r"\b(fry\w*|fried|oil\w*|equipment|baskets?)\b", t):
        return "Check the fryer and oil separately with staff."
    elif question["topic"].startswith("followup-"):
        # A readback acknowledges wording only. Surface off-topic and generic
        # replies, without turning a shared word into an ingredient conclusion.
        filler = set(
            "what where when which else there with from before after into does this that then your today "
            "also same other list check have mine used using serve make about available someone anyone".split()
        )

        def words(text):
            return {
                s.removesuffix("s")
                for s in re.findall(r"\b[a-z]{3,}\b", text.casefold())
                if s not in filler and s not in {"are", "the", "you", "use", "can", "for", "our", "any", "how"}
            }

        if not words(t).intersection(words(question["question"])):
            return "It’s unclear whether this reply covers the specific follow-up. Please ask staff directly."
    return None


def outcome(p):
    if not p.get("consent"):
        return "unanswered"
    if (
        p.get("role")
        and "unclear" not in p["role"]
        and all(a.get("confirmed") and not a.get("unclear") for a in p["questions"])
    ):
        return "answered"
    return "inconclusive"


def handle(store, key, event, form, now=None):
    now = now or int(time.time())
    with store.db(True) as c:
        row = c.execute("SELECT * FROM requests WHERE id=?", (key,)).fetchone()
        if not row or row["status"] not in ("dialing", "ringing", "talking"):
            return bye()
        p = store.unpack(row)
        if (
            form.get("To") != p["number"]
            or form.get("From") != p["from"]
            or form.get("CallSid") != p.get("sid", form.get("CallSid"))
        ):
            return bye()
        p["sid"] = form["CallSid"]

        def save(status, xml):
            record(store, c, row, p, status, now)
            return xml

        def prompt(step, text, keys=False, pause=0):
            return save("talking", ask(key, p, step, text, keys, pause))

        def permission(pause=0):
            return prompt(
                "consent",
                p.get("opening") or introduction(row["place"], len(p["questions"])),
                True,
                pause,
            )

        def stop(block=False):
            if block:
                c.execute("UPDATE restaurants SET optout=1 WHERE place=?", (row["place"],))
                for digest in (store.digest("place", row["place"]), store.digest("phone", p["number"])):
                    c.execute("INSERT OR IGNORE INTO suppressed VALUES(?)", (digest,))
            discard_answers(p)
            return save("declined", bye("Of course. Thanks for your time. Goodbye."))

        partner = c.execute("SELECT * FROM restaurants WHERE place=?", (row["place"],)).fetchone()
        if (
            not registered(store, partner)
            or p.get("location") != location(row["place"])
            or partner["number"] != p["number"]
            or partner["verified"] != p["verified"]
            or partner["expires"] <= now
        ):
            # A withdrawal can arrive after dial dispatch. Stop gathering and withhold all wording.
            discard_answers(p)
            return save("declined", bye())
        if event == "status":
            state = form.get("CallStatus")
            if state not in ("no-answer", "busy", "completed", "failed", "canceled"):
                return bye()
            p["provider_status"] = state
            return save(
                "failed" if state in ("failed", "canceled") and not p.get("consent") else outcome(p), bye()
            )
        if event == "start":
            if p.get("step"):
                return bye()
            return permission()
        if not p.get("step") or event != f"turn-{p['turn']}":
            return bye()
        digits = form.get("Digits")
        s = " ".join(form.get("SpeechResult", "").split())
        try:
            confidence = float(form.get("Confidence", 0))
        except ValueError:
            confidence = 0
        step = p["step"]
        if digits == "9" or re.search(
            r"\b(stop calling|don.t call|do not call|remove (me|us)|never call|wrong number|wrong (restaurant|location)|take (us|me) off|stop (future |these )?calls)\b",
            s,
            re.IGNORECASE,
        ):
            return stop(True)
        if re.search(
            r"\b(stop|hang up|no more|decline|withdraw|rather not|don.t want to|don.t consent|do not (consent|agree|want)|can.t talk|too busy|not interested|call back|call (us )?later|end (this |the )?call|no time to|can.t help (you|right now)|delete (that|my))\b",
            s,
            re.IGNORECASE,
        ):
            return stop()
        if step == "consent":
            if digits != "1":
                if digits:
                    return stop()
                return save("unanswered", bye("Thanks anyway. Goodbye."))
            p["consent"] = now
            p["index"] = 0
            return prompt(
                "role",
                "Thanks. What's your role at the restaurant? Just your role, no names please.",
            )
        if not p.get("consent"):
            return bye()

        if re.search(
            r"\b(hold on|please hold|(?:can|could|would) you (?:please )?(?:hold|wait)|give me (?:a |one )?(?:sec|second|moment|minute)|just (?:a |one )?(?:sec|second|moment)|one (second|moment)|let me (get|grab|transfer|pass|check|take a look|look that up)|i.ll (get|transfer|pass)|switching you|transfer you|here.s (?:our |the )?(?:manager|chef|owner)|hand you (to|over)|put you (on hold|through))\b",
            s,
            re.I,
        ):
            # A colleague taking the phone has not consented. Stop speech capture, then
            # repeat the full disclosure before accepting any new voice input.
            if p.get("handed_off") or p.get("index", 0) > 0:
                return save("inconclusive", bye("That's okay, we'll leave it there. Thanks for helping."))
            p["handed_off"] = True
            p.pop("role", None)
            p.pop("consent", None)
            p["questions"] = [{k: a[k] for k in ("question", "topic")} for a in p["questions"]]
            return permission(8)

        help_text = context_request(s, p)
        if help_text:
            if now - p["started"] > 220 or p.get("clarifications", 0) >= 2:
                return save(
                    "inconclusive", bye("Let’s leave that open for the diner to check. Thank you for your time.")
                )
            p["clarifications"] = p.get("clarifications", 0) + 1
            if step == "role":
                return prompt("role", help_text + " What’s your role there? No names needed.")
            current = p["questions"][p["index"]]
            if step == "confirm":
                # Repeat the complete readback after any interruption before accepting a yes.
                return prompt(
                    "confirm",
                    help_text + " I heard, " + current["text"] + "|Did I hear you right? Please say yes or no.",
                )
            return prompt("answer", help_text + " " + current["question"])

        def next_question():
            if p["index"] >= len(p["questions"]):
                return save(
                    outcome(p),
                    bye(
                        "That's everything. I'll remind them to check again when they order. Thanks so much for your help!"
                    ),
                )
            if now - p["started"] > 235:
                return save("inconclusive", bye("I'll leave it there. Thank you for your time."))
            lead = (
                "One last question. "
                if p["index"] == len(p["questions"]) - 1
                else ("Thanks. " if p["index"] == 1 else "And, ")
            )
            return prompt("answer", lead + p["questions"][p["index"]]["question"])

        if step == "role":
            if wants_repeat(s) and not p.get("repeated_role"):
                p["repeated_role"] = True
                return prompt(
                    "role", "Of course. Do you work in the kitchen, manage the restaurant, or help out front?"
                )
            if not s:
                return save("inconclusive", bye("I couldn't hear you. Thank you for your time."))
            p["role"] = role(s) if 0.85 <= confidence <= 1 else "Staff · role unclear"
            return prompt(
                "answer", "Thanks. Feel free to say skip if you're unsure. " + p["questions"][0]["question"]
            )
        q = p["questions"][p["index"]]
        if re.fullmatch(
            r"(?:please )?(?:skip|next question|pass|let.s skip|can we skip|i.d like to skip)(?: (?:that|it|that one|this|this one|please|that question))?[.?! ]*",
            s,
            re.I,
        ):
            q.pop("text", None)
            q["reason"] = "Staff skipped this question. Please check directly."
            p["index"] += 1
            return next_question()
        if step == "answer":
            repeat = wants_repeat(s)
            if not usable(s, confidence) or repeat:
                if not q.get("retried"):
                    q["retried"] = True
                    lead = "Of course. " if repeat else "Sorry, I missed that. A short answer is fine. "
                    return prompt("answer", lead + q["question"])
                q["reason"] = "Couldn’t capture a clear answer."
                p["index"] += 1
                if not s:
                    return save("inconclusive", bye("Thanks for your time."))
                return next_question()
            q.update(text=s, heard=now)
            lead = ("Let me check I heard you right. ", "I heard, ", "Just to make sure. ", "One last check. ")[
                p["index"]
            ]
            return prompt("confirm", lead + s + "|Did I get that right? Please say yes or no.")
        if step == "confirm":
            if wants_repeat(s) and not q.get("repeated"):
                q["repeated"] = True
                return prompt("confirm", "Sure. I heard, " + q["text"] + "|Is that right? Please say yes or no.")
            yes = digits == "1" or agreed(s, confidence)
            if yes:
                q["confirmed"] = now
                reason = clarification(q, p["allergens"])
                q["unclear"] = reason is not None
                if reason:
                    q["reason"] = reason
            else:
                q.pop("text", None)
                q.pop("unclear", None)
                if s and not q.get("corrected"):
                    q["corrected"] = True
                    return prompt("answer", "Let's try that again. " + q["question"])
                q["reason"] = "Staff didn’t confirm the readback."
            p["index"] += 1
            return next_question()
        return bye()
