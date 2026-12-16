"use client";

import { useQuery } from "@tanstack/react-query";
import Image from "next/image";

import crest from "@/assets/mau/crest.png";
import gate from "@/assets/mau/gate.jpg";
import { api, type PersonOut, type UniversityOut } from "@/lib/api";

import { Skeleton } from "./skeletons";

// Same palette cards as "How it works" (Honestpoll), one per core value.
const VALUE_TONES = ["bg-mint text-ink", "bg-sand text-ink", "bg-citron text-ink", "bg-brand-500 text-white"] as const;

const H2 = "font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.03em] text-neutral-950 sm:text-[2.25rem]";
const H3 = "font-display text-xl font-semibold tracking-[-0.02em] text-neutral-950";

/** The profile the System Admin edits at /admin/university. */
export function useUniversity() {
  return useQuery({
    queryKey: ["public", "university"],
    queryFn: () => api<UniversityOut>("/public/university"),
    staleTime: 5 * 60_000,
  });
}

/** Home page: the university behind the elections, then its leadership. */
export function UniversitySections() {
  const university = useUniversity();
  if (university.isPending) return <UniversitySkeleton />;
  // The rest of the home page works without it; nothing to show on failure.
  if (university.isError) return null;
  return (
    <>
      <UniversitySection u={university.data} />
      <LeadershipSection u={university.data} />
    </>
  );
}

/** Footer contact line. */
export function UniversityContact() {
  const { data } = useUniversity();
  if (!data || (!data.address && !data.email)) return null;
  return (
    <span className="mt-1 block text-neutral-500">
      {data.address}
      {data.address && data.email && " · "}
      {data.email && (
        <a href={`mailto:${data.email}`} className="underline underline-offset-2">
          {data.email}
        </a>
      )}
    </span>
  );
}

function UniversitySection({ u }: { u: UniversityOut }) {
  const paragraphs = u.about.split(/\n\s*\n/).filter(Boolean);
  return (
    <section id="university" aria-labelledby="university-title" className="scroll-mt-4">
      <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
        {/* The main gate, full width */}
        <figure className="relative overflow-hidden rounded-[32px] bg-surface">
          <Image
            src={gate}
            alt={`The main gate of ${u.name}, with the university crest over the central arch`}
            placeholder="blur"
            sizes="(min-width: 1152px) 1088px, calc(100vw - 2.5rem)"
            className="aspect-[4/5] w-full object-cover object-[50%_70%] sm:aspect-[16/9] lg:aspect-[2/1]"
          />
          <div aria-hidden className="absolute inset-0 bg-[linear-gradient(to_top,rgb(0_0_0/0.85),rgb(0_0_0/0.25)_45%,transparent_70%)]" />
          <span className="absolute top-4 right-4 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-ink sm:top-6 sm:right-6">
            Established {u.established}
          </span>
          <figcaption className="absolute inset-x-0 bottom-0 flex items-end gap-4 p-5 text-white sm:p-8">
            <Image src={crest} alt="" className="hidden size-16 shrink-0 sm:block" />
            <span>
              <span id="university-title" className="block font-display text-[1.625rem] leading-[1.08] font-semibold tracking-[-0.03em] sm:text-[2.5rem]">
                {u.name}
              </span>
              {u.motto && <span className="mt-2 block text-sm font-medium text-white/75 sm:text-base">Motto: {u.motto}</span>}
            </span>
          </figcaption>
        </figure>

        {/* History, vision and mission */}
        <div className="mt-4 grid gap-4 md:grid-cols-[1.3fr_1fr]">
          <div className="rounded-[28px] bg-surface p-6 sm:p-8">
            <h2 className={H3}>About the university</h2>
            <div className="mt-4 space-y-3 leading-relaxed whitespace-pre-line text-neutral-700">
              {paragraphs.map((text, i) => (
                <p key={i}>{text}</p>
              ))}
            </div>
          </div>
          <div className="grid content-start gap-4">
            {u.vision && (
              <div className="rounded-[28px] bg-brand-500 p-6 text-white sm:p-7">
                <p className="text-sm font-semibold text-white/70">Vision</p>
                <p className="mt-2 font-display text-lg leading-snug font-semibold tracking-[-0.01em]">{u.vision}</p>
              </div>
            )}
            {u.mission && (
              <div className="rounded-[28px] bg-surface p-6 sm:p-7">
                <p className="text-sm font-semibold text-neutral-600">Mission</p>
                <p className="mt-2 font-display text-lg leading-snug font-semibold tracking-[-0.01em] text-neutral-950">{u.mission}</p>
              </div>
            )}
          </div>
        </div>

        {u.core_values.length > 0 && (
          <>
            <h3 className={`mt-12 ${H3}`}>Core values</h3>
            <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {u.core_values.map((value, i) => (
                <li key={value.name} className={`flex min-h-44 flex-col rounded-[28px] p-6 ${VALUE_TONES[i % VALUE_TONES.length]}`}>
                  <p className="font-display text-[1.25rem] leading-tight font-semibold tracking-[-0.02em]">{value.name}</p>
                  <p className="mt-auto pt-6 text-[0.9375rem] font-medium opacity-75">{value.text}</p>
                </li>
              ))}
            </ul>
          </>
        )}

        {u.faculties.length > 0 && (
          <>
            <h3 className={`mt-12 ${H3}`}>Faculties</h3>
            <ul className="mt-5 flex flex-wrap gap-2">
              {u.faculties.map((faculty) => (
                <li key={faculty} className="rounded-full bg-surface px-4 py-2.5 text-sm font-semibold text-neutral-800">
                  {faculty}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}

/** Initials for a person without a portrait, skipping titles such as "Prof." */
export function personInitials(name: string): string {
  return name
    .replace(/\b(Prof|Dr|Engr|Alhaji|Hajiya|Mrs|Mr|Ms|HRM|Hon)\b\.?/gi, "")
    .split(/\s+/)
    .filter((w) => /^[A-Za-z]/.test(w))
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");
}

export function Portrait({ person, sizes, className }: { person: PersonOut; sizes: string; className: string }) {
  if (!person.photo_url) {
    return (
      <span aria-hidden className={`grid place-items-center bg-neutral-200 font-display text-3xl font-semibold text-neutral-600 ${className}`}>
        {personInitials(person.name)}
      </span>
    );
  }
  return (
    <Image
      src={person.photo_url}
      alt={`${person.name}, ${person.role}`}
      width={480}
      height={600}
      sizes={sizes}
      // Uploaded portraits are already re-encoded and resized by the API.
      unoptimized={person.photo_url.startsWith("/media/")}
      className={`object-cover object-top ${className}`}
    />
  );
}

function LeadershipSection({ u }: { u: UniversityOut }) {
  const vc = u.people.find((p) => p.group === "vice_chancellor");
  const officers = u.people.filter((p) => p.group === "principal_officer");
  const governance = u.people.filter((p) => p.group === "governance");
  if (!vc && officers.length === 0 && governance.length === 0) return null;

  return (
    <section id="leadership" aria-labelledby="leadership-title" className="scroll-mt-4">
      <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
        <h2 id="leadership-title" className={H2}>
          University leadership
        </h2>
        <p className="mt-2 text-neutral-600">The principal officers of {u.name}</p>

        {vc && (
          <article className="mt-8 grid overflow-hidden rounded-[32px] bg-brand-500 text-white sm:grid-cols-[minmax(0,18rem)_1fr]">
            <Portrait person={vc} sizes="(min-width: 640px) 288px, 100vw" className="aspect-[4/5] h-full w-full sm:aspect-auto" />
            <div className="flex flex-col p-6 sm:p-10">
              <span className="w-fit rounded-full bg-volt px-3 py-1.5 text-xs font-semibold text-ink">{vc.role}</span>
              <p className="mt-5 font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.03em] sm:text-[2.25rem]">{vc.name}</p>
              <p className="mt-4 max-w-xl leading-relaxed text-white/80">
                The Vice-Chancellor is the university&apos;s chief executive, appointed by the Federal Government, and chairs the
                Senate.
              </p>
              {u.website && (
                <a
                  href={u.website}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-auto inline-flex w-fit items-center gap-2 pt-8 text-sm font-semibold text-white underline-offset-4 hover:underline"
                >
                  Read the Vice-Chancellor&apos;s welcome message
                  <span aria-hidden>↗</span>
                </a>
              )}
            </div>
          </article>
        )}

        {officers.length > 0 && (
          <ul className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-5">
            {officers.map((officer) => (
              <li key={officer.id} className="rounded-[28px] bg-surface p-2.5 pb-4">
                <Portrait person={officer} sizes="(min-width: 1024px) 200px, 45vw" className="aspect-[4/5] w-full rounded-[20px]" />
                <p className="mt-3 px-1.5 text-[0.9375rem] leading-snug font-semibold text-neutral-950">{officer.name}</p>
                <p className="mt-1 px-1.5 text-[0.8125rem] leading-snug text-neutral-600">{officer.role}</p>
              </li>
            ))}
          </ul>
        )}

        {governance.length > 0 && (
          <dl className="mt-4 grid gap-4 sm:grid-cols-2">
            {governance.map((person) => (
              <div key={person.id} className="rounded-[28px] bg-surface px-6 py-5">
                <dt className="text-sm font-medium text-neutral-600">{person.role}</dt>
                <dd className="mt-1 font-semibold text-neutral-950">{person.name}</dd>
              </div>
            ))}
          </dl>
        )}

        {u.website && (
          <p className="mt-6 text-sm text-neutral-500">
            More about the university on{" "}
            <a href={u.website} target="_blank" rel="noopener noreferrer" className="font-medium text-neutral-700 underline underline-offset-2">
              {u.website.replace(/^https:\/\/(www\.)?/, "").replace(/\/$/, "")}
            </a>
            .
          </p>
        )}
      </div>
    </section>
  );
}

function UniversitySkeleton() {
  return (
    <div aria-hidden className="mx-auto max-w-6xl space-y-4 px-5 py-14 sm:px-8">
      <Skeleton className="aspect-[4/5] rounded-[32px] sm:aspect-[16/9] lg:aspect-[2/1]" />
      <div className="grid gap-4 md:grid-cols-[1.3fr_1fr]">
        <Skeleton className="h-64 rounded-[28px]" />
        <Skeleton className="h-64 rounded-[28px]" />
      </div>
    </div>
  );
}
