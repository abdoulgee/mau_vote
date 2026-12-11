# MAU VOTE pilot election

Before MAU VOTE runs a real election, one department runs a **mock election with real
students** on the staging server. The aim is to find out what breaks or confuses people while
nothing is at stake. This plan is for whoever organises the pilot: the System Administrator
together with the chair of the department's ELCOM.

## 1. Scope

| | |
|---|---|
| Department | One department whose ELCOM volunteers (for example NAITS, Information Technology) |
| Voters | 50–200 real students, on their own phones, over mobile data and campus Wi-Fi |
| Mode | **Registry** (registration with voting codes), the mode recommended for real elections |
| Ballot | Mock positions and candidates. Use volunteers, or clearly fictional names. Include one position with a single candidate, so students see the Yes/No question |
| Server | Staging ([DEPLOY.md](DEPLOY.md) §8), with a real domain and a real certificate |
| Length | Registration open 3–5 days, voting open 1 day |

## 2. Roles

| Role | Who | Does |
|---|---|---|
| System Administrator | Runs the server | Creates the department, watches the server and the oversight report, runs the restore drill afterwards |
| ELCOM | The department's committee, sharing one login | Builds the ballot, approves registrations, issues new codes, closes, verifies and publishes |
| Help desk | 1–2 ELCOM members, in person, during registration and voting | Helps students, writes down every problem (§5) |
| Observer | Someone outside the ELCOM, such as a staff adviser | Checks the published hash against the printout, and reads the audit log |

## 3. Timeline

| When | What |
|---|---|
| T−14 days | Staging deployed and the scripted rehearsal passed (DEPLOY.md §8). Restore drill done with the real key |
| T−10 | System Admin creates the department, and the ELCOM sets its password and turns on two-factor sign-in |
| T−9 | ELCOM builds the ballot, sets the voter form and the dates, and checks **Readiness** on the Overview tab |
| T−7 | Registration opens. Announcement to students (§6) |
| T−7 … T−2 | ELCOM approves registrations daily. Help desk open at fixed hours |
| T−2 | Registration closes. ELCOM schedules the election |
| T (voting day) | Voting opens automatically. Help desk open all day. System Admin watches (RUNBOOK.md §2) |
| T, at closing | Voting closes automatically. ELCOM verifies and publishes the same day. Print the results |
| T+1 | Feedback form to every registered student (§7) |
| T+3 | Retrospective meeting (§8) |
| T+7 | Decision: go, or fix and pilot again (§4). Staging wiped |

## 4. Success criteria (go / no-go)

The first real election goes ahead only if **all** of these hold:

1. **Integrity.** The result was counted without an integrity failure. `verify-results` and
   `verify-audit-chain` pass. The public result hash matches the printed one.
2. **One vote each.** The number of ballots equals the number of students marked as voted, and
   no student reports being refused unfairly or voting twice.
3. **Usability.** At least 90% of students who started voting finished without help, and nobody
   who wanted to vote was unable to.
4. **Codes.** Fewer than 10% of voters needed a new code. If more did, delivery of the codes
   needs fixing first.
5. **Operations.** No outage during voting, or the outage was handled by the runbook (extend,
   announce). The restore drill passed.
6. **ELCOM.** The committee could do every step without the System Administrator's help.

## 5. Help desk log

Write down every problem, even small ones: time, what the student was doing, what they saw (a
screenshot if possible), and what fixed it. **Never** write down a student's voting code or
their choices. Typical entries:

- lost voting code → **New code** on the Voters tab, after checking their ID;
- "not in a recognised format" → how they typed their matric number;
- "already voted" when they say they did not → escalate to the System Administrator at once
  (RUNBOOK.md §2).

## 6. Announcement to students (template)

> **NAITS mock e-voting: help us test MAU VOTE**
> We are testing the new online voting platform before the real election. It takes two minutes
> on your phone, and these votes do not count.
> 1. Register by **[date]** at **[link to /e/…/register]**. You need your matric number.
> 2. Save the voting code you receive. Screenshot it or write it down; it is shown once.
> 3. On **[date]**, from **[time] to [time]**, vote at **[link to /e/…/vote]**.
> Help desk: **[place, hours]**. Your vote is secret: nobody, including the ELCOM, can see who
> you voted for.

## 7. Feedback form (after voting)

Keep it short and anonymous, with no matric numbers:

1. Did you manage to vote? (Yes / No: what stopped you?)
2. How easy was it? (1–5)
3. Which phone and browser did you use?
4. Did anything confuse you? (free text)
5. Do you trust that your vote was counted and kept secret? (1–5, and why)
6. Would you use it for the real election? (Yes / No / Not sure)

## 8. Retrospective agenda

1. Numbers: registered, approved, voted, turnout, new codes issued, refused attempts (from the
   participation and oversight reports, and the Voters tab "By level").
2. Help desk log: group the problems, and decide for each whether it needs a code fix, wording,
   or communication.
3. Feedback form results.
4. ELCOM experience: which steps were unclear?
5. Server: any errors in the logs, the restore drill, and timing of the count.
6. Go / no-go against §4, plus the list of changes before the real election.

---

## Appendix A: How to vote (one page for students)

**Before voting day: register**

1. Open the registration link from your ELCOM.
2. Enter your matric number (for example IFT/23U/1234) and the details asked for.
3. You get a **voting code** like `K7QM-4XPD-2NRA`. **Save it now** (screenshot or paper). It is
   shown only once.
4. If the ELCOM must approve registrations, check later on the status page with your matric
   number and code.

**On voting day: vote**

1. Open the voting link, and enter your matric number and voting code.
2. Choose for each position, or tap **Abstain (skip this position)** if it is offered. For a position with one candidate, answer
   **Yes** or **No**.
3. Check the **Review your choices** page, then tap **Submit my vote**. You can vote only once,
   and you cannot change it afterwards.

**Lost your code?** Go to the ELCOM in person with your ID card. They will give you a new code,
and the old one stops working.

**Your vote is secret.** Your choices are stored separately from your identity. Nobody,
including the ELCOM and the administrators, can see how you voted.

## Appendix B: ELCOM quick guide

| Step | Where |
|---|---|
| Sign in, then set up two-factor sign-in | `/login`, then **Profile & security** |
| Create the election | **Elections → New election** |
| Positions and candidates | Election → **Positions & candidates** |
| Voting mode, dates, matric format | Election → **Settings** |
| Registration form, open or close registration | Election → **Voter form** |
| Approve or reject students; issue a **New code** (check their ID first) | Election → **Voters** |
| Check the readiness list, then **Schedule election** | Election → **Overview** |
| Watch turnout during voting (no results are visible) | Election → **Overview** |
| Extend voting after an outage | Overview → **Extend voting** (announce the new time) |
| After closing: **Verify**, then **Publish**, then **Print / Save as PDF** | Election → **Results** |

Rules worth remembering: the ballot and settings cannot change once the election is scheduled.
A cast vote cannot be undone. Ties are resolved under the department's own rules; write how in
the verification note.
