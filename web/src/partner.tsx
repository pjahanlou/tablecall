import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  Clock3,
  LockKeyhole,
  PhoneCall,
  ShieldCheck,
  ArrowLeft,
} from "lucide-react";
import { api, base, logo, message, tel, when } from "./api";

type Invite = {
  name: string;
  street: string;
  number: string;
  source: string;
  dishes: string[];
  options: number[];
  slot?: number;
  duration: number;
  state: "pending" | "accepted" | "active" | "declined" | "withdrawn";
  terms: string;
};
const headline = {
  pending: "Could we call your kitchen?",
  accepted: "Thanks for choosing a time.",
  active: "One call is authorized.",
  declined: "We won’t call.",
  withdrawn: "Permission withdrawn.",
};
const inviteKey = () => {
  const key = window.location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
  return key;
};
function slotTime(t: number, seconds: number) {
  return (
    when(t).replace(/ P[DS]T$/, "") +
    " – " +
    new Intl.DateTimeFormat("en-US", {
      timeZone: "America/Los_Angeles",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }).format((t + seconds) * 1000)
  );
}
export function Partner() {
  const [token] = useState(inviteKey);
  const [info, update] = useState<Invite>();
  const [slot, choose] = useState<number>();
  const [agree, authorize] = useState(false);
  const [check, confirm] = useState(false);
  const [busy, lock] = useState(false);
  const [err, error] = useState("");
  async function act(action: "read" | "accept" | "decline" | "withdraw") {
    if (!/^[a-zA-Z0-9_-]{30}$/.test(token)) {
      error("Open the complete private link from your invitation.");
      return;
    }
    lock(true);
    error("");
    try {
      const v = await api<Invite>("partner", {
        token,
        action,
        ...(action === "accept" ? { slot, agree } : {}),
      });
      update(v);
      choose(undefined);
      authorize(false);
      confirm(false);
      window.scrollTo(0, 0);
      document.querySelector<HTMLElement>("#partner-title")?.focus();
    } catch (e) {
      error(message(e));
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    document.title = "Tablecall · Restaurant invitation";
    void act("read");
  }, []);
  const waiting = info?.state === "pending";
  const locked = info?.state === "withdrawn" || info?.state === "declined";
  return (
    <main className="partner">
      <a className="brand" href={base}>
        <img src={logo} alt="" />
        Tablecall
      </a>
      <article className="sheet">
        <div className="eyebrow">
          <LockKeyhole size={15} /> Restaurant invitation
        </div>
        <h1 id="partner-title" tabIndex={-1}>
          {info
            ? headline[info.state]
            : err
              ? "Link unavailable"
              : "Opening invitation…"}
        </h1>
        {info && (
          <>
            <section className="location">
              <h2>{info.name}</h2>
              <p>{info.street} · San Francisco</p>
              <a target="_blank" rel="noreferrer" href={info.source}>
                Business line · {tel(info.number)} <ArrowUpRight size={16} />
              </a>
            </section>
            {waiting && (
              <>
                <p>
                  Tablecall helps diners ask about food allergies before they
                  order. We’re inviting your team to try one call at a quiet
                  time you choose. Participation is optional.
                </p>
                <div className="step">
                  <PhoneCall size={19} />
                  <div>
                    <h3>Up to four questions</h3>
                    <p>
                      We’ll ask about{" "}
                      {info.dishes.length
                        ? "your kitchen or one of the dishes below"
                        : "your kitchen"}
                      , ingredients, possible changes and cross-contact. The
                      call ends in under five minutes.
                    </p>
                    {info.dishes.length > 0 && (
                      <p className="menu-items">{info.dishes.join(" · ")}</p>
                    )}
                  </div>
                </div>
                <div className="step">
                  <ShieldCheck size={20} />
                  <div>
                    <h3>Your team can say no</h3>
                    <p>
                      We’ll identify ourselves as automated. Staff can press 1
                      to take part, hang up or press 9 to stop future calls.
                      They can say “I don’t know” at any point. No one has to
                      promise a meal is safe.
                    </p>
                  </div>
                </div>
                {info.options.length > 0 ? (
                  <fieldset>
                    <legend>Choose a half hour</legend>
                    {info.options.map((t) => (
                      <label className="check window" key={t}>
                        <input
                          type="radio"
                          checked={slot === t}
                          onChange={() => {
                            choose(t);
                            authorize(false);
                          }}
                          name="slot"
                        />
                        {slotTime(t, info.duration)}
                      </label>
                    ))}
                    <p className="fine">
                      Pacific time. If the number or location is wrong, please
                      decline and reply to the person who sent your invitation.
                    </p>
                  </fieldset>
                ) : (
                  <p className="warning">
                    No future times remain. Please let the person who invited
                    you know if you’d like a different window.
                  </p>
                )}
                {info.options.length > 0 && !check && (
                  <>
                    <label className="check agree">
                      <input
                        type="checkbox"
                        checked={agree}
                        disabled={!slot}
                        onChange={(e) => authorize(e.target.checked)}
                      />
                      {info.terms}
                    </label>
                    <button
                      type="button"
                      className="primary"
                      disabled={busy || !slot || !agree}
                      onClick={() => void act("accept")}
                    >
                      Allow one call
                    </button>
                  </>
                )}
              </>
            )}
            {info.slot && !locked && (
              <>
                <div className="note">
                  <Clock3 size={20} />
                  {slotTime(info.slot, info.duration)}
                </div>
                <p>
                  {info.state === "accepted"
                    ? "Before enabling calls we’ll check this permission with your business. Your invitation hasn’t placed a call."
                    : "A diner can request one automated call during this window. No request means no call."}
                </p>
                <details className="record">
                  <summary>What you agreed to</summary>
                  <p>{info.terms}</p>
                </details>
              </>
            )}
            {locked ? (
              <p>
                We’ve marked this location and business number as opted out.
                We’ve cancelled any queued attempt. If a call was already
                dialing, you can hang up.
              </p>
            ) : check ? (
              <>
                <p className="warning">
                  We’ll cancel queued calls and mark this location and number as
                  opted out. A call already dialing may still ring.
                </p>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => void act(waiting ? "decline" : "withdraw")}
                >
                  Confirm opt-out
                </button>
                <button
                  className="subtle"
                  disabled={busy}
                  onClick={() => confirm(false)}
                >
                  <ArrowLeft size={18} />
                  Go back
                </button>
              </>
            ) : (
              <button
                className="subtle"
                disabled={busy}
                onClick={() => confirm(true)}
              >
                {waiting ? "Decline and opt out" : "Withdraw permission"}
              </button>
            )}
            {!locked && (
              <p className="fine">
                Keep the original link private. Reopen it to check your choice
                or opt out. We store the invitation until seven days after it
                expires. We keep the business authorization reference and
                opt-out record separately. We do not need your name or personal
                number.
              </p>
            )}
          </>
        )}
        {err && (
          <>
            <p className="warning" role="alert">
              {err}
            </p>
            {token && (
              <button
                type="button"
                className="subtle"
                disabled={busy}
                onClick={() => void act("read")}
              >
                Check again
              </button>
            )}
          </>
        )}
      </article>
    </main>
  );
}
