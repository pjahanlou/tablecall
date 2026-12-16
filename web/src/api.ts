declare global {
  interface Window {
    localGuide?: {
      directory: Directory;
      art: Record<string, string>;
      logo: string;
    };
  }
}
const local = import.meta.env.MODE === "guide" ? window.localGuide : undefined;
export const base = local ? location.pathname : import.meta.env.BASE_URL;
export const picture = (key: string) =>
  local ? local.art[key] : base + "art/" + key + ".webp";
export const logo = local ? local.logo : base + "phone.svg";
export const guide = import.meta.env.MODE === "guide";
type Directory = Data & { dish: Question[]; kitchen: Question[] };
let directory: Directory;
export function buildList(choice: {
  dish: string;
  allergens: string[];
  topics: string[];
}) {
  const words = choice.allergens.map((a) => a.toLowerCase());
  const allergens =
    words.length === 1
      ? words[0]
      : words.slice(0, -1).join(", ") + " or " + words[words.length - 1];
  const items = choice.dish ? directory.dish : directory.kitchen;
  const standard = items
    .filter((q) => choice.topics.includes(q.topic))
    .map((q) => ({
      ...q,
      question: q.question
        .replaceAll("allergylist", allergens)
        .replaceAll("DISHNAME", () => choice.dish),
    }));
  if (!choice.topics.includes("ingredients")) return standard;
  const followUps = matchedExamples(
    directory.examples,
    choice.dish,
    choice.allergens,
  )
    .flatMap((ex) => ex.questions)
    .filter((q) => choice.topics.includes(q.topic));
  return [...standard.slice(0, 1), ...followUps, ...standard.slice(1)];
}
export type Place = {
  id: string;
  inspected: string;
  record: string;
  name: string;
  street: string;
  area: string;
  art: string;
  cuisine: string;
  dishes: string[];
  verified: number | null;
  available: number | null;
};
export type ExampleKey = { food: string; allergy: string };
export type Example = ExampleKey & { names: string[]; questions: Question[] };
export type Data = {
  places: Place[];
  allergens: string[];
  examples: Example[];
};
export const matchedExamples = (
  items: Example[] = [],
  dish: string,
  allergens: string[],
) =>
  items.filter(
    (e) =>
      allergens.includes(e.allergy) &&
      e.names.includes(dish.trim().toLowerCase()),
  );
export const isFollowUp = (topic: string) => topic.startsWith("followup-");
export const topicTitle = (key: string) =>
  isFollowUp(key) ? "Dish follow-up" : topics[key];
export type Venue = Pick<Place, "name" | "street" | "area">;
export type Question = {
  question: string;
  topic: string;
  reason?: string;
  text?: string;
  confirmed?: number;
  unclear?: boolean;
};
export type Review = {
  token: string | null;
  questions: Question[];
  reason?: string;
  source?: string;
  number?: string;
  verified?: number;
  due?: number;
  opening?: string;
};
export type Receipt = Review & {
  id: string;
  place: string;
  location?: Venue;
  status: string;
  role?: string;
  consent?: number;
  started?: number;
  changed: number;
  expires: number;
  created: number;
  allergens: string[];
  dish: string;
  reference?: string;
  provider_status?: string;
  provider_checked?: number;
  provider_seconds?: number;
  provider_disputed?: boolean;
  withdrawn_at?: number;
  feedback?: "helped" | "missing";
  seen: boolean;
};
export type Shortlist = { allergens: string[]; topics: string[] };
export const topics: Record<string, string> = {
  ingredients: "Ingredients & hidden sources",
  accommodations: "Changes the kitchen can make",
  cross_contact: "Cross-contact on shared surfaces",
  fryer: "Shared fryers & cooking oil",
  labels: "Package warnings & supplier labels",
};
export const states: Record<string, string> = {
  queued: "Call scheduled",
  dialing: "Placing the call",
  ringing: "Calling the restaurant",
  talking: "On the line",
  cancelled: "Call cancelled",
  withdrawn: "Reply withdrawn",
  answered: "Staff replied",
  inconclusive: "More to confirm",
  declined: "Staff declined",
  unanswered: "No answer",
  failed: "Call not confirmed",
};
export const active = (r: Receipt) =>
  ["queued", "dialing", "ringing", "talking"].includes(r.status);
export const when = (time?: number) =>
  time
    ? new Intl.DateTimeFormat("en-US", {
        timeZone: "America/Los_Angeles",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZoneName: "short",
      }).format(time * 1000)
    : "";
export const date = (time?: number) =>
  time
    ? new Intl.DateTimeFormat("en-US", {
        timeZone: "America/Los_Angeles",
        month: "short",
        day: "numeric",
        year: "numeric",
      }).format(time * 1000)
    : "";
export const tel = (str?: string) =>
  str?.replace(/^\+1(\d{3})(\d{3})(\d{4})$/, "($1) $2-$3");
export const maps = (p: Venue) =>
  "https://www.google.com/maps/search/?api=1&query=" +
  encodeURIComponent([p.name, p.street, "San Francisco CA"].join(", "));
export async function api<T>(path: string, body?: unknown): Promise<T> {
  if (guide) {
    if (path === "bootstrap") {
      if (local) {
        directory = local.directory;
        return directory as T;
      }
      const res = await fetch(base + "directory.json");
      if (!res.ok) throw Error("Directory unavailable. Please refresh.");
      directory = await res.json();
      return directory as T;
    }
    if (path === "review")
      return {
        questions: buildList(body as Parameters<typeof buildList>[0]),
        token: null,
        reason: "The public guide only prepares questions.",
      } as T;
    throw Error("This guide works on your device only.");
  }
  const response = await fetch("/api/" + path, {
    ...(body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Tablecall": "1" },
          body: JSON.stringify(body),
        }),
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => null))?.detail ||
        "Connection interrupted. Please try again.",
    );
  return response.json();
}
export function message(e: unknown) {
  return e instanceof Error && e.name === "Error"
    ? e.message
    : "We couldn’t connect. Check your connection and try again.";
}
