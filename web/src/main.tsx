import { Partner } from "./partner";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Search,
  MapPin,
  PhoneCall,
  Heart,
  ArrowUpRight,
  ArrowRight,
  X,
  ReceiptText,
  Info,
  Menu,
  ChefHat,
  ChevronRight,
  Check,
  ShieldCheck,
  Utensils,
  Instagram,
  PhoneOff,
  BookOpen,
  Smartphone,
} from "lucide-react";
import {
  api,
  guide,
  base,
  picture,
  logo,
  Data,
  ExampleKey,
  Place,
  Receipt,
  Shortlist,
  active,
  when,
  states,
  message,
} from "./api";
import { Ask, Result } from "./request";
import "./style.css";
type Panel =
  | { name: "how" | "requests" | "privacy" | "reel" | "nav" }
  | { name: "ask"; place: Place }
  | { name: "result"; id: string };
const path = guide ? "/" : location.pathname;
const nextCall = (when: number) => {
  if (when < Date.now() / 1000 + 60) return "Taking calls";
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "America/Los_Angeles",
  })
    .format(when * 1000)
    .replace(",", "");
};
const tidy = (s: string) =>
  s
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/['’]/g, "")
    .replace(/[^a-z0-9]/g, " ");
const savedKey = "tablecall.favorites.v1";
const readFavorites = (): string[] => {
  try {
    const value = JSON.parse(localStorage.getItem(savedKey) || "null");
    return Array.isArray(value)
      ? value.filter((id) => typeof id === "string").slice(0, 100)
      : [];
  } catch {
    return [];
  }
};
function Brand() {
  return (
    <a className="brand" href={base} aria-label="Tablecall home">
      <img src={logo} alt="" />
      Tablecall
    </a>
  );
}
function App() {
  const [data, setData] = useState<Data>(),
    [error, setError] = useState(""),
    [receipts, setReceipts] = useState<Receipt[]>([]);
  const [q, setQ] = useState(""),
    [area, setArea] = useState("All areas"),
    [saved, setSaved] = useState<string[]>(readFavorites),
    [onlySaved, setOnlySaved] = useState(false),
    [limit, setLimit] = useState(12),
    [onlyAvailable, setOnlyAvailable] = useState(false);
  const [panel, setPanel] = useState<Panel | undefined>(() =>
    path === "/privacy"
      ? { name: "privacy" }
      : path === "/ig" || path.startsWith("/r/")
        ? { name: "reel" }
        : undefined,
  );
  const [reel, setReel] = useState(""),
    [offline, setOffline] = useState(false);
  const [notice, setNotice] = useState("");
  const [offlineGuide, setOfflineGuide] = useState(false);
  const [shortlist, setShortlist] = useState<Shortlist>();
  const [example, setExample] = useState<ExampleKey>();
  const input = useRef<HTMLInputElement>(null),
    dialog = useRef<HTMLDialogElement>(null);
  const live = receipts.some(active);
  const checkingLog = receipts.some(
    (r) =>
      r.reference &&
      !r.provider_checked &&
      !r.provider_disputed &&
      Date.now() / 1000 - r.changed < 120,
  );
  const unseen = (r: Receipt) =>
    !r.seen && !active(r) && r.status !== "cancelled";
  const updated = receipts.some(unseen);
  const withdrawal = receipts.some(
    (r) => unseen(r) && r.status === "withdrawn",
  );
  const requestOrder = useRef(0);
  const applied = useRef(0);
  async function refresh() {
    const seq = ++requestOrder.current;
    try {
      const r = await api<Receipt[]>("requests");
      if (applied.current >= seq) return;
      applied.current = seq;
      setReceipts(r);
      setOffline(false);
      return r;
    } catch {
      if (seq > applied.current) {
        applied.current = seq;
        setOffline(true);
      }
    }
  }
  async function load() {
    setError("");
    try {
      const current = await api<Data>("bootstrap");
      setData(current);
      setSaved((previous) => {
        const remaining = previous.filter((id) =>
          current.places.some((p) => p.id === id),
        );
        return remaining.length === previous.length ? previous : remaining;
      });
      if (!current.places.some((p) => p.available)) setOnlyAvailable(false);
      if (!guide) await refresh();
    } catch (e) {
      setError(message(e));
      if (!guide) setOffline(true);
    }
  }
  useEffect(() => {
    void load();
    if (guide && !window.localGuide && "serviceWorker" in navigator) {
      void navigator.serviceWorker
        .register(base + "guide-sw.js", { scope: base, updateViaCache: "none" })
        .then(() => navigator.serviceWorker.ready)
        .then(() => setOfflineGuide(true))
        .catch(() => {}); // The online guide still works in restricted browsers.
    }
    const shortcut = (e: KeyboardEvent) => {
      if (
        e.key === "/" &&
        !dialog.current?.open &&
        document.activeElement !== input.current
      ) {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    if (
      guide ||
      (!live && !offline && !checkingLog && panel?.name !== "result")
    )
      return;
    const timer = setInterval(
      () => {
        if (!document.hidden) void refresh();
      },
      offline || !live ? 10000 : 4000,
    );
    return () => clearInterval(timer);
  }, [live, offline, checkingLog, panel?.name]);
  useEffect(() => {
    if (guide) return;
    const resume = () => {
      if (!document.hidden) void load();
    };
    const disconnected = () => {
      applied.current = ++requestOrder.current;
      setOffline(true);
    };
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) resume();
    };
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("offline", disconnected);
    window.addEventListener("online", resume);
    window.addEventListener("pageshow", restored);
    const timer = window.setInterval(resume, 60000);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("offline", disconnected);
      window.removeEventListener("online", resume);
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (panel) {
      if (!d.open) d.showModal();
      d.scrollTo(0, 0);
      d.querySelector<HTMLElement>(".close")?.focus({ preventScroll: true });
      document.body.style.overflow = "hidden";
    } else {
      d.close();
      document.body.style.overflow = "";
    }
  }, [panel]);
  const announce = (text: string) => {
    setNotice(text);
    window.setTimeout(() => setNotice(""), 2300);
  };
  function favorite(id: string) {
    const next = saved.includes(id)
      ? saved.filter((v) => v !== id)
      : [...saved, id];
    setSaved(next);
    try {
      if (next.length) localStorage.setItem(savedKey, JSON.stringify(next));
      else localStorage.removeItem(savedKey);
    } catch {
      announce("Saved until you close this page.");
    }
  }
  const close = () => {
    setPanel(undefined);
    if (!guide && location.pathname !== "/") history.replaceState({}, "", "/");
  };
  const showRequests = () => {
    void refresh();
    setPanel({ name: "requests" });
  };
  const all = data?.places || [];
  const areas = ["All areas", ...new Set(all.map((p) => p.area))];
  const available = all.filter((p) => p.available).length;
  const filtered = all.filter(
    (p) =>
      (area === areas[0] || p.area === area) &&
      (!onlySaved || saved.includes(p.id)) &&
      (!onlyAvailable || p.available) &&
      tidy(q)
        .trim()
        .split(/ +/)
        .every((v) =>
          tidy(
            [p.name, p.area, p.cuisine, p.street, ...p.dishes].join(" "),
          ).includes(v),
        ),
  );
  function reset() {
    setQ("");
    setArea("All areas");
    setOnlySaved(false);
    setOnlyAvailable(false);
    setLimit(12);
  }
  const receipt =
    panel?.name === "result" ? receipts.find((r) => r.id === panel.id) : null;
  const resultPlace =
    receipt?.location || all.find((p) => p.id === receipt?.place);
  return (
    <>
      <header className="wrap">
        <Brand />
        <nav>
          <button className="how" onClick={() => setPanel({ name: "how" })}>
            How it works
          </button>
          <button
            className="history pill"
            onClick={guide ? () => setPanel({ name: "privacy" }) : showRequests}
          >
            {guide ? <ShieldCheck size={18} /> : <ReceiptText size={18} />}
            {guide ? "Privacy" : "My requests"}{" "}
            {(live || updated) && (
              <span
                role="img"
                className="pulse"
                aria-label={updated ? "New update" : "Active"}
              />
            )}
          </button>
          <button
            className="hamburger"
            aria-label="More options"
            onClick={() => setPanel({ name: "nav" })}
          >
            <Menu />
          </button>
        </nav>
      </header>
      <main className="wrap">
        <section className="hero">
          <div className="pitch">
            <div className="eyebrow">
              <MapPin size={15} strokeWidth={2.5} /> San Francisco
            </div>
            <h1>
              Food allergies?
              <br />
              <em>{available ? "We’ll call ahead." : "Ask the kitchen."}</em>
            </h1>
            <p>
              {available
                ? "Choose a participating restaurant. We’ll ask about ingredients and cross-contact, then show you what staff confirmed."
                : "Choose a restaurant and build a list of questions about ingredients and cross-contact."}
            </p>
          </div>
          <img
            className="phone"
            src={picture("phone")}
            alt="A red rotary phone with a spaghetti cord wrapped around a fork"
          />
        </section>
        <section className="directory" aria-label="Restaurant directory">
          {updated && !panel && (
            <button className="inbox" onClick={showRequests}>
              <ReceiptText size={19} />{" "}
              {withdrawal
                ? "Reply withdrawn · Check before ordering"
                : "A call update is ready"}
              <ChevronRight size={19} />
            </button>
          )}
          {shortlist && (
            <div className="repeat">
              <span>Using choices for this visit</span>
              <button className="text" onClick={() => setShortlist(undefined)}>
                Clear choices <X size={15} />
              </button>
            </div>
          )}
          <div className="search">
            <Search size={23} />
            <input
              ref={input}
              type="search"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setLimit(12);
              }}
              placeholder="Search restaurants or cuisines"
              aria-label="Search restaurants or cuisines"
            />
            {q ? (
              <button
                className="tiny"
                aria-label="Clear search"
                onClick={() => {
                  setQ("");
                  input.current?.focus();
                }}
              >
                <X size={20} />
              </button>
            ) : (
              <kbd>/</kbd>
            )}
          </div>
          <div className="filters" role="group" aria-label="Filter restaurants">
            {available > 0 && (
              <button
                className="pill callable"
                aria-pressed={onlyAvailable}
                onClick={() => setOnlyAvailable(!onlyAvailable)}
              >
                <PhoneCall size={16} /> Taking calls ({available})
              </button>
            )}
            {areas.map((a) => (
              <button
                key={a}
                aria-pressed={a === area}
                className="pill"
                onClick={() => {
                  setArea(a);
                  setLimit(12);
                }}
              >
                {a}
              </button>
            ))}
            <button
              className="pill saved"
              aria-pressed={onlySaved}
              onClick={() => setOnlySaved(!onlySaved)}
            >
              <Heart size={17} fill={onlySaved ? "currentColor" : "none"} />{" "}
              Saved{saved.length > 0 ? " (" + saved.length + ")" : ""}
            </button>
          </div>
          {data && (
            <>
              <div className="count">
                <h2 aria-live="polite">
                  {filtered.length}{" "}
                  {filtered.length === 1 ? "restaurant" : "restaurants"}
                </h2>
                <button
                  className="text muted"
                  onClick={() => setPanel({ name: "how" })}
                >
                  <Info size={15} />
                  {available
                    ? "How calls work"
                    : guide
                      ? "Question guide only"
                      : "Calls not yet available"}
                </button>
              </div>
              <div className="grid">
                {filtered.slice(0, limit).map((p) => (
                  <article key={p.id} className="card">
                    <button
                      className="restaurant"
                      onClick={() => setPanel({ name: "ask", place: p })}
                    >
                      <div className="picture">
                        <img
                          width="504"
                          height="333"
                          src={picture(p.art)}
                          alt=""
                          loading="lazy"
                        />
                        {p.available && (
                          <span
                            className="open"
                            aria-label={"Call window · " + when(p.available)}
                          >
                            <PhoneCall size={13} />
                            {nextCall(p.available)}
                          </span>
                        )}
                      </div>
                      <div className="desc">
                        <div>
                          <h3>{p.name}</h3>
                          <p>
                            {p.cuisine} <span>·</span> {p.area}
                          </p>
                        </div>
                        <ArrowUpRight size={19} />
                      </div>
                    </button>
                    <button
                      className="like"
                      aria-label={"Save " + p.name + ", " + p.area}
                      aria-pressed={saved.includes(p.id)}
                      onClick={() => favorite(p.id)}
                    >
                      <Heart
                        size={18}
                        fill={saved.includes(p.id) ? "currentColor" : "none"}
                      />
                    </button>
                  </article>
                ))}
              </div>
              {filtered.length === 0 && (
                <div className="empty">
                  <Utensils />
                  <h3>
                    {onlySaved && !saved.length
                      ? "No favorites yet"
                      : "No matches here"}
                  </h3>
                  <p>
                    {onlySaved && !saved.length
                      ? "Tap the heart on any restaurant to keep it here."
                      : "Try a different name, cuisine or neighborhood."}
                  </p>
                  <button className="pill" onClick={reset}>
                    Show all restaurants
                  </button>
                </div>
              )}
              {limit < filtered.length && (
                <button
                  className="more pill"
                  onClick={() => setLimit(limit + 12)}
                >
                  Show more restaurants{" "}
                  <span>({filtered.length - limit} left)</span>
                </button>
              )}
              <p className="fine disclaimer">
                Directory based on a{" "}
                <a
                  href="https://data.sf.gov/d/tvy3-wexg"
                  target="_blank"
                  rel="noreferrer"
                >
                  December 2026 SF public data snapshot
                </a>
                . Food photos illustrate cuisines, not restaurant dishes. Check
                locations before visiting. A staff reply can’t guarantee safety.
                Always confirm with the kitchen when ordering.
              </p>
            </>
          )}
          {!data && (
            <div className="empty" role="status">
              {error ? (
                <>
                  <p>{error}</p>
                  <button className="pill" onClick={load}>
                    Try again
                  </button>
                </>
              ) : (
                <>Finding restaurants…</>
              )}
            </div>
          )}
        </section>
      </main>
      <footer className="wrap">
        <Brand />
        <button onClick={() => setPanel({ name: "how" })}>How it works</button>
        <button onClick={() => setPanel({ name: "privacy" })}>Privacy</button>
        {!guide && (
          <button onClick={() => setPanel({ name: "reel" })}>
            <Instagram size={15} />
            {reel ? "Reel · " + reel : "Reel code"}
          </button>
        )}
      </footer>
      <dialog
        ref={dialog}
        aria-label="Tablecall"
        onCancel={(e) => {
          e.preventDefault();
          close();
        }}
        onClick={(e) => {
          if (e.target === dialog.current) {
            const b = dialog.current.getBoundingClientRect();
            if (
              e.clientX < b.left ||
              e.clientX > b.right ||
              e.clientY < b.top ||
              e.clientY > b.bottom
            )
              close();
          }
        }}
      >
        <div className="sheet">
          <div className="tool">
            <button aria-label="Close" className="close tiny" onClick={close}>
              <X size={21} />
            </button>
          </div>
          {panel?.name === "ask" && data && (
            <Ask
              key={panel.place.id}
              p={
                data.places.find((p) => p.id === panel.place.id) ?? panel.place
              }
              allergens={data.allergens}
              examples={data.examples}
              example={example}
              shortlist={shortlist}
              reuse={setShortlist}
              code={reel}
              onSuccess={(r) => {
                applied.current = ++requestOrder.current;
                setReceipts((list) => [
                  r,
                  ...list.filter((old) => old.id !== r.id),
                ]);
                setPanel({ name: "result", id: r.id });
                void load();
              }}
              onUncertain={showRequests}
            />
          )}
          {panel?.name === "result" && receipt && resultPlace && (
            <Result
              r={receipt}
              p={resultPlace}
              onBack={showRequests}
              refresh={refresh}
              offline={offline}
            />
          )}
          {panel?.name === "result" && !receipt && (
            <>
              <h2>Request removed</h2>
              <button className="primary" onClick={showRequests}>
                My requests
              </button>
            </>
          )}
          {panel?.name === "requests" && (
            <>
              <div className="eyebrow">
                <ReceiptText size={16} />
                Private to this browser
              </div>
              <h2>My requests</h2>
              <p>
                Call updates and replies stay here for 7 days. Clearing cookies
                removes your access.
              </p>
              {offline && (
                <p className="warning" role="alert">
                  Updates paused. Reconnecting…
                </p>
              )}
              {receipts.map((r) => (
                <button
                  key={r.id}
                  className="row"
                  onClick={() => setPanel({ name: "result", id: r.id })}
                >
                  <div>
                    <small>{when(r.created)}</small>
                    <h3>
                      {r.location?.name ||
                        all.find((p) => p.id === r.place)?.name}
                    </h3>
                    <span>
                      {unseen(r) ? "New · " : ""}
                      {states[r.status]}
                    </span>
                  </div>
                  <ChevronRight />
                </button>
              ))}
              {!offline && !receipts.length && (
                <div className="empty">
                  <PhoneCall />
                  <h3>No requests yet</h3>
                  <p>
                    Choose a restaurant to prepare your first questions. You’ll
                    review them before any call.
                  </p>
                  <button className="primary" onClick={close}>
                    Find a restaurant <ArrowRight size={19} />
                  </button>
                </div>
              )}
            </>
          )}
          {panel?.name === "how" && (
            <>
              <div className="eyebrow">Tablecall in a minute</div>
              <h2>How it works</h2>
              {guide ? (
                <>
                  <Step icon={<ChefHat />} title="Choose a place">
                    This public project guide helps you prepare questions. It
                    can’t place calls or collect replies.
                  </Step>
                  <Step icon={<BookOpen />} title="Write your list">
                    Pick the allergy, choose a dish or the whole kitchen and
                    review your questions. Copy them to use with staff.
                  </Step>
                  {offlineGuide && (
                    <Step icon={<Smartphone />} title="Ready offline">
                      Reopen this guide in the same browser to make a new list
                      without a signal. Use your browser’s Add to Home Screen
                      option for faster access. Maps and source links need a
                      connection.
                    </Step>
                  )}
                </>
              ) : (
                <>
                  <Step icon={<ChefHat />} title="Pick a kitchen">
                    Search by name or cuisine. Filter by “Taking calls” to find
                    participating restaurants. Call times are in San Francisco
                    time. Other listings can help you make a question list.
                  </Step>
                  <Step icon={<BookOpen />} title="Make it specific">
                    Choose the allergy and a dish or the whole kitchen. Review
                    the exact questions. Copy them for yourself or request one
                    automated call where available.
                  </Step>
                  <Step icon={<PhoneCall />} title="Hear what staff said">
                    We identify ourselves and ask permission before
                    transcribing. We read answers back. Your private request
                    shows confirmed wording, gaps and the reported staff role.
                  </Step>
                  <Step icon={<PhoneOff />} title="If nobody answers">
                    We show “No answer” with each question left open. If staff
                    are unsure or a readback fails, you’ll see “More to
                    confirm.” We won’t keep calling.
                  </Step>
                </>
              )}
              <p className="warning">
                No answer guarantees safety. Recipes, suppliers and kitchen
                practices change. Always discuss your allergy again when
                ordering.
              </p>
              <button className="primary" onClick={close}>
                Got it
              </button>
            </>
          )}
          {panel?.name === "privacy" && (
            <>
              <div className="eyebrow">
                <ShieldCheck size={16} />
                Your information
              </div>
              <h2>Privacy</h2>
              <p>
                If you choose to reuse allergies and topics, they stay in this
                tab until you clear them, refresh or close the page. Dish names
                never carry over.
              </p>
              {guide ? (
                <>
                  <h3>On this device</h3>
                  <p>
                    Search, allergy selections and questions stay in this
                    browser. Favorites are saved here until you remove them. If
                    you copy questions, other apps may be able to read your
                    clipboard.
                  </p>
                  {offlineGuide && (
                    <p>
                      This browser stores a copy of the public guide and its
                      directory for offline use. The copy contains no personal
                      choices. Clearing site data removes the copy and
                      favorites.
                    </p>
                  )}
                  <p>
                    When hosted on GitHub Pages, GitHub can log page and file
                    requests. Map and source links open external sites. The
                    guide doesn’t call restaurants or collect responses.
                  </p>
                </>
              ) : (
                <>
                  <h3>Before a call</h3>
                  <p>
                    Search runs on this device. Favorites stay in this browser.
                    To preview questions, your choices go to our server without
                    being saved. Please leave out names, contact details and
                    medical history.
                  </p>
                  <h3>If you request a call</h3>
                  <p>
                    We send only the restaurant, food and allergy questions to
                    Twilio for the call. We ask staff to agree by keypad before
                    processing speech. Twilio and its speech providers process
                    replies. We don’t record audio. Twilio may retain service
                    records under its policies.
                  </p>
                  <h3>Private results</h3>
                  <p>
                    A first-party cookie gives this browser access. Anyone using
                    it can see requests. We encrypt question and reply content
                    and delete requests after seven days. Delete a finished
                    request earlier in My requests. We retain billing totals and
                    short-lived limits to prevent unwanted calls.
                  </p>
                  <p>
                    Optional feedback stays with your private reply until you
                    delete it or it expires. We never ask for an account, an
                    order history or your medical records.
                  </p>
                  <h3>Optional attribution</h3>
                  <p>
                    Choosing a Reel lets us count visits, question previews,
                    card opens, copying, sharing, request outcomes and optional
                    feedback for that video in aggregate. These counts can
                    remain after deletion. No allergy details or request
                    identifiers go to Instagram. No ad pixels. Codes last for
                    this page session.
                  </p>
                </>
              )}
              <button className="primary" onClick={close}>
                Close
              </button>
            </>
          )}
          {panel?.name === "nav" && (
            <>
              <h2>Tablecall</h2>
              {(
                [
                  ["how", "How it works"],
                  ["privacy", "Privacy"],
                  ["reel", "Reel code"],
                ] as const
              )
                .filter(([name]) => !guide || name !== "reel")
                .map(([name, label]) => (
                  <button
                    key={name}
                    className="row"
                    onClick={() => setPanel({ name })}
                  >
                    {label}
                    <ChevronRight />
                  </button>
                ))}
            </>
          )}
          {panel?.name === "reel" && (
            <Reel
              code={reel}
              done={(v, hint) => {
                setReel(v);
                setExample(hint);
                close();
                announce(
                  hint
                    ? "Choose a restaurant to try these questions."
                    : v
                      ? "Thanks for supporting Tablecall!"
                      : "Code cleared.",
                );
              }}
              skip={close}
            />
          )}
        </div>
      </dialog>
      <div className={"toast " + (notice ? "visible" : "")} role="status">
        {notice}
      </div>
    </>
  );
}
function Step({
  icon,
  title,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="step">
      {icon}
      <div>
        <h3>{title}</h3>
        <p>{children}</p>
      </div>
    </div>
  );
}
function Reel({
  code,
  done,
  skip,
}: {
  code: string;
  done: (s: string, example?: ExampleKey) => void;
  skip: () => void;
}) {
  const [value, set] = useState(code || path.split("/")[2] || ""),
    [err, error] = useState("");
  const [recent, setRecent] = useState<{ code: string; hook: string }[]>([]);
  const [pending, wait] = useState(false);
  useEffect(() => {
    void api<{ code: string; hook: string }[]>("reels")
      .then(setRecent)
      .catch(() => {});
  }, []);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const clean = value.trim().toLowerCase();
        if (!/^[a-z0-9][a-z0-9-]{1,23}$/.test(clean)) {
          error("Check the code on the Reel.");
          return;
        }
        wait(true);
        try {
          const result = await api<{ example?: ExampleKey | null }>(
            "reel/" + encodeURIComponent(clean),
            {},
          );
          done(clean, result.example ?? undefined);
        } catch (e) {
          error(message(e));
          wait(false);
        }
      }}
    >
      <div className="eyebrow">
        <Instagram size={16} />
        Tablecall on Instagram
      </div>
      <h2>Seen a Reel?</h2>
      <p>
        Choose a video or enter its code to help us count visits, question
        previews, card opens, copies, shares and call outcomes. It’s optional.
        We never send your choices to Instagram.
      </p>
      <button type="button" className="text browse" onClick={skip}>
        Skip and browse <ArrowRight size={16} />
      </button>
      {recent.length > 0 && (
        <fieldset className="recent">
          <legend>Recent Reels</legend>
          {recent.map((r) => (
            <button
              type="button"
              className="row"
              key={r.code}
              aria-pressed={value.toLowerCase() === r.code}
              onClick={() => {
                set(r.code);
                error("");
              }}
            >
              <span>{r.hook}</span>
              <small>{r.code.toUpperCase()}</small>
            </button>
          ))}
        </fieldset>
      )}
      <label className="block" htmlFor="code">
        Reel code
      </label>
      <input
        className="input"
        id="code"
        value={value}
        placeholder="Enter code"
        required
        maxLength={24}
        onChange={(e) => set(e.target.value)}
      />
      {err && <p role="alert">{err}</p>}
      <button className="primary" disabled={pending}>
        <Check size={19} />
        Use code
      </button>
      {code && (
        <button type="button" className="subtle" onClick={() => done("")}>
          Remove code
        </button>
      )}
    </form>
  );
}
createRoot(document.getElementById("root")!).render(
  !guide && path === "/partner" ? <Partner /> : <App />,
);
