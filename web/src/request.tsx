import { useState, useEffect } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  MapPin,
  Check,
  Copy,
  PhoneCall,
  Info,
  LockKeyhole,
  ChevronDown,
  TriangleAlert,
  Trash2,
  Clock3,
  PhoneMissed,
  Share2,
  FileCheck2,
  IdCard,
} from "lucide-react";
import {
  Receipt,
  Review,
  Place,
  Venue,
  when,
  date,
  maps,
  tel,
  api,
  guide,
  message,
  topics,
  states,
  active,
  Shortlist,
  Example,
  ExampleKey,
  isFollowUp,
  matchedExamples,
  topicTitle,
} from "./api";
const toggle = (arr: string[], name: string) =>
  arr.includes(name) ? arr.filter((n) => n !== name) : [...arr, name];
function Address({ p }: { p: Venue }) {
  return (
    <a className="address" target="_blank" rel="noreferrer" href={maps(p)}>
      <MapPin size={15} />
      {p.street} · {p.area}
      <ArrowUpRight size={15} />
    </a>
  );
}
function Source({ r }: { r: Review }) {
  return (
    <div className="fine source">
      {tel(r.number)} ·{" "}
      <a href={r.source} target="_blank" rel="noreferrer">
        Business source <ArrowUpRight size={13} />
      </a>{" "}
      · Checked {date(r.verified)}
    </div>
  );
}
function Safety() {
  return (
    <p className="warning">
      <TriangleAlert size={20} />A reply can’t guarantee safety. Ingredients and
      prep can change. Confirm details with staff before ordering.
    </p>
  );
}
function StaffCard({
  r,
  allergens,
  dish,
  exit,
}: {
  r: Review;
  allergens: string[];
  dish: string;
  exit: () => void;
}) {
  useEffect(() => {
    const el = document.querySelector<HTMLElement>(".staffcard");
    el?.focus({ preventScroll: true });
    document.querySelector("dialog")?.scrollTo(0, 0);
  }, []);
  return (
    <>
      <section
        className="staffcard"
        aria-label="Allergy questions for staff"
        tabIndex={-1}
      >
        <div className="eyebrow">
          <IdCard size={20} /> Food allergy
        </div>
        <h2>{allergens.join(" · ")}</h2>
        <h3>{dish || "Your kitchen"}</h3>
        <p>Could you check with the kitchen before I order?</p>
        <ol>
          {r.questions.map((q) => (
            <li key={q.topic}>{q.question}</li>
          ))}
        </ol>
        <p>
          Please tell me if there’s anything you’re unsure about. Thank you!
        </p>
      </section>
      <button className="subtle" type="button" onClick={exit}>
        <ArrowLeft size={18} />
        Back to questions
      </button>
    </>
  );
}
function CopyQuestions({
  r,
  p,
  onCard,
  code,
}: {
  r: Review;
  p: Venue;
  onCard: () => void;
  code?: string;
}) {
  const [copied, setCopied] = useState(false),
    [select, setSelect] = useState(false);
  const text =
    p.name +
    " · " +
    p.street +
    "\n\nHi, could you help with a food allergy question?\n" +
    r.questions.map(({ question }) => question).join("\n") +
    "\nThanks for your help.";
  const count = (kind: "copy" | "share" | "card") => {
    if (!guide && code)
      void api("reel/" + encodeURIComponent(code) + "/use/" + kind, {}).catch(
        () => {},
      );
  };
  return (
    <>
      <button
        type="button"
        className={r.token ? "subtle" : "primary"}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            count("copy");
            setCopied(true);
            setTimeout(() => setCopied(false), 3000);
          } catch {
            setSelect(true);
          }
        }}
      >
        {copied ? (
          <>
            <Check size={19} />
            Copied
          </>
        ) : (
          <>
            <Copy size={18} />
            Copy questions
          </>
        )}
      </button>
      <button
        type="button"
        className="subtle"
        onClick={() => {
          onCard();
          count("card");
        }}
      >
        <IdCard size={19} />
        Show questions to staff
      </button>
      {typeof navigator.share === "function" && (
        <>
          <button
            type="button"
            className="subtle"
            onClick={async () => {
              try {
                await navigator.share({
                  text,
                  title: "Questions for " + p.name,
                });
                count("share");
              } catch (e) {
                if ((e as Error).name !== "AbortError") setSelect(true);
              }
            }}
          >
            <Share2 size={17} />
            Share questions
          </button>
          <span className="fine">
            Sharing includes the allergy and questions. Choose the recipient
            carefully.
          </span>
        </>
      )}
      {select && (
        <>
          <label className="block">
            Select and copy your questions
            <textarea
              className="input"
              readOnly
              value={text}
              rows={8}
              onFocus={(e) => e.target.select()}
            />
          </label>
        </>
      )}
    </>
  );
}
type Props = {
  p: Place;
  examples: Example[];
  example?: ExampleKey;
  allergens: string[];
  code: string;
  shortlist?: Shortlist;
  reuse: (value: Shortlist | undefined) => void;
  onSuccess: (r: Receipt) => void;
  onUncertain: () => void;
};
export function Ask({
  p,
  examples,
  example,
  allergens,
  code,
  onSuccess,
  onUncertain,
  shortlist,
  reuse,
}: Props) {
  const [card, show] = useState(false);
  const [again, keep] = useState(Boolean(shortlist));
  const [which, setWhich] = useState<string[]>(shortlist?.allergens || []),
    [more, setMore] = useState(false);
  const [kitchen, setKitchen] = useState(true),
    [dish, setDish] = useState("");
  const [fields, setFields] = useState(
      shortlist?.topics || Object.keys(topics).slice(0, 3),
    ),
    [review, setReview] = useState<Review>(),
    [busy, setBusy] = useState(false),
    [err, setErr] = useState(""),
    [approved, approve] = useState(false),
    [check, setCheck] = useState(false);
  const matched = kitchen ? [] : matchedExamples(examples, dish, which);
  const inspiration = Array.from(
    new Set(
      (examples || [])
        .filter((item) => which.includes(item.allergy))
        .map((item) => item.food),
    ),
  );
  const suggestion =
    example &&
    examples?.find(
      (e) => e.food === example.food && e.allergy === example.allergy,
    );
  const clearDetails = () =>
    setFields((old) => old.filter((t) => !isFollowUp(t)));
  function changeDish(value: string) {
    setDish(value);
    clearDetails();
  }
  const selection = {
    place: p.id,
    scope: kitchen ? "kitchen" : "dish",
    dish: kitchen ? "" : dish.trim(),
    allergens: which,
    topics: fields,
  };
  const invalid = !which.length
    ? "Pick at least one allergy."
    : !fields.length
      ? "Select at least one topic."
      : !kitchen && dish.trim().length < 2
        ? "Enter a dish or ingredient, or choose the whole kitchen."
        : "";
  const submit = async () => {
    if (invalid) {
      setErr(invalid);
      return;
    }
    setBusy(true);
    setErr("");
    try {
      if (review?.token && approved) {
        onSuccess(
          await api("requests", {
            ...selection,
            code,
            token: review.token,
            consent: true,
          }),
        );
      } else if (!review) {
        setReview(await api("review", { ...selection, code }));
        reuse(
          again
            ? { allergens: which, topics: fields.filter((t) => !isFollowUp(t)) }
            : undefined,
        );
        approve(false);
      }
    } catch (e) {
      if (review) setCheck(true);
      setErr(message(e));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    document.querySelector("dialog")?.scrollTo(0, 0);
    document
      .querySelector<HTMLElement>(".heading")
      ?.focus({ preventScroll: true });
  }, [review, card]);
  function back() {
    setReview(undefined);
    setErr("");
    setCheck(false);
    approve(false);
  }
  if (card && review)
    return (
      <StaffCard
        r={review}
        dish={selection.dish}
        allergens={which}
        exit={() => show(false)}
      />
    );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <div className="eyebrow">
        {review ? (
          <button type="button" className="text" onClick={back} disabled={busy}>
            <ArrowLeft size={17} />
            Edit choices
          </button>
        ) : (
          "Your questions"
        )}
      </div>
      <h2 className="heading" tabIndex={-1}>
        {review ? "Review your questions" : p.name}
      </h2>
      {review && <h3>{p.name}</h3>}
      <Address p={p} />
      <details className="record">
        <summary>Directory source</summary>
        <p>
          SF public records · {p.inspected} · permit {p.record}. This is a
          historical listing. It doesn’t confirm current operations or allergy
          practices.{" "}
          <a
            target="_blank"
            rel="noreferrer"
            href={
              "https://data.sf.gov/resource/tvy3-wexg.json?permit_number=" +
              encodeURIComponent(p.record)
            }
          >
            View records
          </a>
        </p>
      </details>
      {!review ? (
        <>
          {p.available ? (
            <p className="note">
              <Clock3 size={18} />
              {p.available < Date.now() / 1000 + 60
                ? "We can try one call now."
                : "Next call window · " + when(p.available) + "."}{" "}
              You’ll review the questions first.
            </p>
          ) : (
            <p className="note">
              <Info size={18} />
              {guide ? (
                "This guide creates questions you can copy. It doesn’t make calls."
              ) : (
                <>
                  Calls{" "}
                  {p.verified
                    ? "aren’t available right now"
                    : "haven’t opened here yet"}
                  . Build a list of questions you can copy.
                </>
              )}
            </p>
          )}
          {suggestion && !which.length && kitchen && !dish && (
            <div className="example-note">
              <span className="eyebrow">From the Reel</span>
              <h3>
                {suggestion.food} · {suggestion.allergy}
              </h3>
              <span className="fine">
                An example only. Check this menu and every allergy before using
                it.
              </span>
              <button
                type="button"
                className="text"
                onClick={() => {
                  setKitchen(false);
                  setDish(suggestion.food.toLowerCase());
                  setWhich([suggestion.allergy]);
                  setFields([
                    "ingredients",
                    ...suggestion.questions.map((q) => q.topic),
                    "cross_contact",
                  ]);
                }}
              >
                Try these questions <ArrowRight size={16} />
              </button>
            </div>
          )}
          <fieldset>
            <legend>What should we ask about?</legend>
            <div className="chips">
              {allergens
                .filter((a, i) => i < 10 || more || which.includes(a))
                .map((a) => (
                  <button
                    type="button"
                    className="pill"
                    key={a}
                    aria-pressed={which.includes(a)}
                    disabled={which.length >= 4 && !which.includes(a)}
                    onClick={() => {
                      setWhich(toggle(which, a));
                      clearDetails();
                    }}
                  >
                    {which.includes(a) && <Check size={15} />}
                    {a}
                  </button>
                ))}
              <button
                type="button"
                className="text"
                onClick={() => setMore(!more)}
                aria-expanded={more}
              >
                {more ? "Show less" : "More"}
                <ChevronDown size={15} />
              </button>
            </div>
            <span className="fine">
              Choose up to four. Peanuts and tree nuts are separate.
            </span>
          </fieldset>
          <fieldset>
            <legend>Where should we start?</legend>
            <div className="switch">
              {["Whole kitchen", "Dish or ingredient"].map((s, i) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={i === 0 ? kitchen : !kitchen}
                  onClick={() => {
                    if (kitchen !== (i === 0)) clearDetails();
                    setKitchen(i === 0);
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
            {!kitchen && (
              <>
                <label className="block" htmlFor="dish">
                  Dish, sauce or ingredient
                </label>
                <input
                  className="input"
                  id="dish"
                  placeholder="e.g. basil pesto"
                  list="menu"
                  maxLength={54}
                  value={dish}
                  onChange={(e) => changeDish(e.target.value)}
                />
                <datalist id="menu">
                  {p.dishes.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </datalist>
                {p.available && (
                  <div className="chips">
                    {p.dishes.map((s) => (
                      <button
                        type="button"
                        key={s}
                        className="pill"
                        onClick={() => changeDish(s)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                )}
                <span className="fine">
                  No personal details.{" "}
                  {p.available
                    ? p.dishes.length
                      ? "Only listed items can be read over the phone."
                      : "This location accepts whole-kitchen calls. You can copy a list for any dish."
                    : "We’ll use this wording in your questions."}
                </span>
                {!p.available && !dish && inspiration.length > 0 && (
                  <details className="record dish-examples">
                    <summary>Try a dish with follow-up questions</summary>
                    <p>
                      Examples only. Check what this restaurant actually offers.
                    </p>
                    <div className="chips">
                      {inspiration.map((food) => (
                        <button
                          type="button"
                          key={food}
                          className="pill"
                          onClick={() => {
                            changeDish(food.toLowerCase());
                            document
                              .querySelector<HTMLInputElement>("#dish")
                              ?.focus({ preventScroll: true });
                          }}
                        >
                          {food}
                        </button>
                      ))}
                    </div>
                  </details>
                )}
              </>
            )}
          </fieldset>
          <fieldset>
            <legend>What would you like to know?</legend>
            {Object.entries(topics).map(([k, label]) => (
              <label className="check" key={k}>
                <input
                  type="checkbox"
                  checked={fields.includes(k)}
                  disabled={
                    (fields.length >= 4 && !fields.includes(k)) ||
                    (k === "ingredients" && fields.some(isFollowUp))
                  }
                  onChange={() => setFields(toggle(fields, k))}
                />
                {label}
              </label>
            ))}
            {matched.length > 0 && (
              <div className="example-note followups">
                <h3>More to ask about {matched[0].food.toLowerCase()}</h3>
                <span className="fine">
                  Keep ingredients selected so staff hear the dish and all your
                  allergies first. These are example questions.
                </span>
                {matched.map((e) => (
                  <div key={e.allergy}>
                    <span className="eyebrow">{e.allergy}</span>
                    {e.questions.map((q) => (
                      <label className="check" key={q.topic}>
                        <input
                          type="checkbox"
                          checked={fields.includes(q.topic)}
                          disabled={
                            !fields.includes("ingredients") ||
                            (fields.length >= 4 && !fields.includes(q.topic))
                          }
                          onChange={() => setFields(toggle(fields, q.topic))}
                        />
                        {q.question}
                      </label>
                    ))}
                  </div>
                ))}
              </div>
            )}
            <span className="fine" aria-live="polite">
              {fields.length === 4
                ? "Four topics selected. Uncheck one to swap it."
                : "Choose up to four topics."}
            </span>
          </fieldset>
          <label className="check again">
            <input
              type="checkbox"
              checked={again}
              onChange={(e) => {
                keep(e.target.checked);
                if (!e.target.checked) reuse(undefined);
              }}
            />
            <div>
              Reuse these allergies and topics
              <span className="fine">
                For other restaurants in this tab until you refresh or clear
                your choices. Dish follow-ups stay here.
              </span>
            </div>
          </label>
          <span className="fine">
            {guide
              ? "Your questions stay on this device."
              : "Review sends your selections to Tablecall without saving them. Please leave out personal details."}
          </span>
        </>
      ) : (
        <>
          {review.token && <Source r={review} />}
          {review.questions.map((item, i) => (
            <div className="question" key={item.topic}>
              <small>
                {i + 1} · {topicTitle(item.topic)}
              </small>
              <p>{item.question}</p>
            </div>
          ))}
          <Safety />
          {review.token ? (
            <>
              <div className="note">
                <Clock3 size={19} />
                One call{" "}
                {review.due! < Date.now() / 1000 + 60
                  ? "as soon as you confirm"
                  : "around " + when(review.due)}
                . Check My requests in this browser for updates.
              </div>
              {review.opening && (
                <details className="record opening">
                  <summary>How the call starts</summary>
                  <p>“{review.opening}”</p>
                  <p>
                    We ask for a role only. Staff can skip any question. We read
                    answers back before sharing confirmed wording.
                  </p>
                </details>
              )}
              <label className="check agree">
                <input
                  type="checkbox"
                  checked={approved}
                  onChange={(e) => approve(e.target.checked)}
                />
                I authorize one automated call to this restaurant. Tablecall and
                Twilio will process these questions and, with staff consent,
                transcribe replies. No audio recording. My request stays here
                for seven days.
              </label>
              <div className="fine">
                <LockKeyhole size={14} /> We won’t share your name or number.{" "}
                {code && "Request outcome counted for Reel " + code + "."}
              </div>
            </>
          ) : (
            <p className="note">
              <Info size={18} />
              {review.reason} No call has been requested.
            </p>
          )}
        </>
      )}
      {err && (
        <p className="error" role="alert">
          {err}
          {check && (
            <>
              {" "}
              Check My requests before trying again.
              <button type="button" className="text" onClick={onUncertain}>
                View my requests
              </button>
            </>
          )}
        </p>
      )}
      {(!review || review.token) && (
        <button
          disabled={busy || (!!review && !approved) || check}
          className="primary"
          type="submit"
        >
          {busy ? (
            "One moment…"
          ) : review ? (
            <>
              <PhoneCall size={19} />
              Request one call
            </>
          ) : (
            <>
              Review questions <ArrowRight size={19} />
            </>
          )}
        </button>
      )}
      {review && (
        <CopyQuestions r={review} p={p} code={code} onCard={() => show(true)} />
      )}
    </form>
  );
}
const explain: Record<string, string> = {
  queued:
    "You can cancel until dialing starts. Come back to My requests on this browser for the result.",
  dialing: "We’re trying the restaurant. This page updates automatically.",
  ringing: "Waiting for staff to pick up. This page updates automatically.",
  talking:
    "We ask permission before transcribing and read each answer back for confirmation.",
  unanswered:
    "No staff response was confirmed. The line may have been busy or gone to voicemail. We won’t call again automatically.",
  declined: "We respect the restaurant’s choice. There’s no reply to rely on.",
  failed:
    "We couldn’t verify the call outcome. No automatic retry will be made.",
  inconclusive:
    "There are gaps or uncertain answers. Check the open questions directly with the kitchen.",
  answered:
    "These are speech transcripts that staff confirmed during a readback. They can still be wrong or incomplete.",
  cancelled: "Cancelled before dialing. No call was placed.",
  withdrawn:
    "The restaurant withdrew this reply. Don’t use any earlier wording or saved copies. Speak directly with staff before ordering.",
};
export function Result({
  r,
  p,
  onBack,
  refresh,
  offline,
}: {
  r: Receipt;
  p: Venue;
  onBack: () => void;
  refresh: () => Promise<Receipt[] | undefined>;
  offline: boolean;
}) {
  const [err, error] = useState(""),
    [confirm, set] = useState(false);
  const [card, show] = useState(false);
  useEffect(() => {
    if (active(r) || r.seen || offline || r.status === "withdrawn") return;
    let pending = false;
    const mark = () => {
      if (pending || document.visibilityState !== "visible") return;
      pending = true;
      void api("requests/" + r.id + "/seen", {})
        .then(() => refresh())
        .catch(() => {
          pending = false;
        });
    };
    const frame = requestAnimationFrame(mark);
    document.addEventListener("visibilitychange", mark);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("visibilitychange", mark);
    };
  }, [r.id, r.status, r.seen, offline]);
  async function act(action: string) {
    try {
      error("");
      await api("requests/" + r.id + "/" + action, {});
      if (action === "delete") onBack();
      await refresh();
      set(false);
    } catch (e) {
      error(message(e));
    }
  }
  if (offline && r.questions.some((q) => q.confirmed)) {
    return (
      <>
        <button className="text eyebrow" onClick={onBack}>
          <ArrowLeft size={16} />
          My requests
        </button>
        <h2>{p.name}</h2>
        <p role="alert" className="warning">
          We can’t check for updates to this reply. Don’t rely on an earlier
          copy. Confirm directly with staff.
        </p>
        <button className="primary" onClick={() => void refresh()}>
          Check for updates
        </button>
      </>
    );
  }
  if (card && r.status !== "withdrawn" && !r.provider_disputed)
    return (
      <StaffCard
        r={r}
        dish={r.dish}
        allergens={r.allergens}
        exit={() => show(false)}
      />
    );
  return (
    <>
      <button className="text eyebrow" onClick={onBack}>
        <ArrowLeft size={16} />
        My requests
      </button>
      <h2>{p.name}</h2>
      <Address p={p} />
      <p>
        {r.dish || "Whole kitchen"} · {r.allergens.join(", ")}
      </p>
      <div className="outcome" role="status">
        <h3>
          {active(r) ? (
            <Clock3 size={20} />
          ) : r.status === "answered" ? (
            <FileCheck2 size={21} />
          ) : (
            <PhoneMissed size={20} />
          )}
          {states[r.status]}
        </h3>
        <p>
          {r.status === "withdrawn"
            ? explain.withdrawn
            : r.provider_disputed
              ? "The provider’s call log doesn’t match this request. We’ve withheld the reply. Check the restaurant’s official contact details before asking again."
              : explain[r.status]}
        </p>
        {r.status === "queued" && <b>Scheduled · {when(r.due)}</b>}
        {offline && <p>Connection interrupted. Reconnecting…</p>}
        {r.withdrawn_at && <p>Withdrawn · {when(r.withdrawn_at)}</p>}
        {r.status === "withdrawn" && !r.seen && (
          <button
            className="primary"
            onClick={() => void act("acknowledge-withdrawal")}
          >
            I’ve seen this update
          </button>
        )}
      </div>
      {r.started && (
        <>
          <h3>Call details</h3>
          <p>
            {when(r.started)}
            <br />
            {r.role && !r.role.includes("unclear")
              ? r.role + " · role self-reported"
              : "No role confirmed"}
            {r.consent && (
              <>
                <br />
                Staff opted in · {when(r.consent)}
              </>
            )}
            {r.reference && (
              <>
                <br />
                Call reference · {r.reference}
              </>
            )}
            {r.provider_checked && (
              <>
                <br />
                Call log matched · {when(r.provider_checked)}
                {!!r.provider_seconds && " · " + r.provider_seconds + " sec"}
              </>
            )}
            {r.reference &&
              !active(r) &&
              !r.provider_checked &&
              !r.provider_disputed && (
                <>
                  <br />
                  Provider log not yet matched
                </>
              )}
          </p>
          {r.provider_checked && (
            <p className="fine">
              The log confirms the call details. It can’t verify an ingredient
              or kitchen practice.
            </p>
          )}
        </>
      )}
      <Source r={r} />
      {!active(r) && <Safety />}
      {r.questions.map((q) => (
        <div key={q.topic} className="question">
          <small>{topicTitle(q.topic)}</small>
          <p>{q.question}</p>
          {q.confirmed ? (
            <>
              <blockquote>“{q.text}”</blockquote>
              <span className="fine">
                Staff confirmed readback · {when(q.confirmed)}
              </span>
              {q.unclear && (
                <p className="caution">
                  {q.reason || "Needs clarification · Check with staff"}
                </p>
              )}
            </>
          ) : (
            <span className="caution">
              {active(r)
                ? "Waiting for reply"
                : q.reason || "Unanswered · Ask before ordering"}
            </span>
          )}
        </div>
      ))}
      {!active(r) && r.status !== "cancelled" && (
        <>
          <h3>Before you order</h3>
          <p>
            Tell staff about your allergy. Ask about any changes today, specific
            precautions and anything left unanswered. If unsure, don’t rely on
            this reply.
          </p>
          {!r.provider_disputed && (
            <a className="primary" href={"tel:" + r.number}>
              <PhoneCall size={18} />
              Call {tel(r.number)} yourself
            </a>
          )}
          <CopyQuestions p={p} r={r} onCard={() => show(true)} />
        </>
      )}
      {r.seen && r.questions.some((q) => q.confirmed) && (
        <div className="feedback">
          {r.feedback ? (
            <p role="status">
              Thanks for letting us know{" "}
              {r.feedback === "helped"
                ? "the reply helped you plan."
                : "you still had questions."}
            </p>
          ) : (
            <>
              <h3>Did this reply help you plan?</h3>
              <p>
                Optional. We save one choice with this request. If you chose a
                Reel, we also count it in that video’s totals.
              </p>
              <div>
                <button onClick={() => act("helped")}>Yes, it helped</button>
                <button onClick={() => act("missing")}>
                  Still missing details
                </button>
              </div>
            </>
          )}
        </div>
      )}
      <p className="fine">Private to this browser until {when(r.expires)}.</p>
      {err && <p role="alert">{err}</p>}
      {r.status === "queued" ? (
        <button className="subtle" onClick={() => act("cancel")}>
          Cancel call
        </button>
      ) : (
        !active(r) &&
        (confirm ? (
          <>
            <button className="primary" onClick={() => act("delete")}>
              Permanently delete request
            </button>
            <button className="subtle" onClick={() => set(false)}>
              Keep request
            </button>
          </>
        ) : (
          <button className="subtle" onClick={() => set(true)}>
            <Trash2 size={16} />
            Delete request
          </button>
        ))
      )}
    </>
  );
}
