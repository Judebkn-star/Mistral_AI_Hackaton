# Sentinelle · 5-minute script

Three voices. Slide numbers match the deck (→ = next slide). Speak slowly; the slides animate on their own.

---

## KEVIN · 0:00 – 1:00 · slides 1 → 4

**[1 · Title]**
Hi, we're Sentinelle, Track 2. We built an on-call agent that sees the outage coming.

**[2 · 03:42]**
It's 3:42 a.m. Payments have been failing for 12 minutes. Nobody knows yet. *(pause)* Except your customers.

**[3 · The problem]**
Fixed thresholds fail both ways. On the Track 2 outage, a fixed threshold fired 11 false alerts before the real one. And once the real alert fires, on-call spends 15 to 40 minutes finding the cause.

**[4 · Meet Sentinelle]**
Sentinelle does three things. Timestral sees it coming. Mistral agents debate the cause. And a human decides. Assel, show them how.

---

## ASSEL · 1:00 – 2:30 · slides 5 → 9

**[5 · The band]**
Timestral forecasts every service for the next hour: 27 series, each with a q10 to q90 band. When reality leaves the band for two points in a row, an incident opens. Not before.

**[6 · Debate]**
Then the agents investigate. The Orchestrator, Mistral Large, says: errors come from version 2.3, 35% against 0.4% on 2.2. The Critic, Mistral Small, doesn't take its word for it: show me the SQL. Two rounds max; if they still disagree, a Judge decides.

**[7 · SQL]**
Every number has a source. The agents query ClickHouse read-only: 5 tables, 5-second timeout, 200 rows max. And the forecast isn't made up by the LLM: Timestral is called straight from SQL.

**[8 · The yes]**
The decision fits in one line: roll back payment to v2.2. One button, on your phone. Nothing runs without a yes, and actions run in a sandbox.

**[9 · Trace]**
Everything is traced in Langfuse, with personal data masked first. One investigation: 47 seconds, 4 cents. Jude, does it actually work?

---

## JUDE · 2:30 – 4:20 · slides 10 → 13 + live demo

**[10 · Proof]**
We tested it on the real Track 2 outage, on data Timestral had never seen. 4 false alerts against 11. About 47,800 failed payments avoidable. The right cause 2 times out of 3. And what we don't hide: on this outage we alert at the same minute as the threshold. We win on noise, not on speed.

**[11 · Backtest]** *(one line)* Same story across 48 series: 4 against 11.

**[12 · Architecture]** *(one line)* Telemetry into ClickHouse, Timestral from SQL, Mistral agents, your phone, a sandbox. Langfuse traces all of it.

**[13 · Live]**
Enough slides. Let's break our shop. *(switch to the app, click "Payment broken after v2.3")*
- The line leaves the band → incident opens.
- The agents start talking → point at the Critic asking for proof.
- The decision card appears → scan the QR code, tap **Yes** on the phone.
- Back inside the band.

*If the demo fails: press **V** for the recorded run and narrate over it.*

---

## KEVIN · 4:20 – 5:00 · slides 14 → 15

**[14 · Team]**
Four people, all code written today from 11:35.

**[15 · Close]**
Today you find out about an outage from your customers. With Sentinelle, you see it coming, with its cause and its fix, and you decide. *(pause)* Timestral sees it coming. The agents debate. A human decides. Thank you.

---

**Fallbacks**
- Running long? Kevin skips slide 11 and the team slide.
- Q&A hot answers: *Why not just a threshold?* 11 false alerts vs 4. *Is the cause made up?* Every number comes from read-only SQL, and the Critic checks it. *Is it safe?* Fixed menu (rollback, add capacity, do nothing), human yes, sandbox.
