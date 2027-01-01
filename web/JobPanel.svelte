<script>
  // The open job: its match, the ad, what to send, then the decision
  import { Button } from "$lib/ui/button"
  import { Popover } from "bits-ui"
  import { bookmarklet, searchFor } from "./search.js"
  import Bookmark from "@lucide/svelte/icons/bookmark"
  import Calculator from "@lucide/svelte/icons/calculator"
  import Check from "@lucide/svelte/icons/check"
  import Clock from "@lucide/svelte/icons/clock"
  import Info from "@lucide/svelte/icons/info"
  import { MARKS, OUTCOMES, SCORE, SOURCES, VERDICTS, adSite, ago, estimate, hasScore, isLink, muted, result, showPay, uses, where } from "./state/text.js"
  import { app, copy, wide } from "./state/app.svelte.js"
  import { view, decide } from "./state/view.svelte.js"
  import { panel, DOCS, FORMS, cancelMatch, closeFeedback, mark, match, openForm, runHere, sendForm, unsure } from "./state/panel.svelte.js"
  import { prefs, ENGINES, openSettings } from "./state/prefs.svelte.js"
  import { use } from "./state/chat.svelte.js"
  import { ai, busy, copyAlert, guess, takenOut } from "./parts.svelte"
</script>

{#snippet score()}
  <Popover.Root>
    <Popover.Trigger class="rounded px-1 text-link underline underline-offset-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50" title="See where the points came from">Why?</Popover.Trigger>
    <Popover.Portal>
      <Popover.Content sideOffset={6} collisionPadding={12} class="z-50 w-72 space-y-2 rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        <p class="font-medium">{estimate(panel.job) ? "Estimate" : VERDICTS[panel.job.verdict][0]}: {(panel.job.rough ?? panel.job).rank}%{estimate(panel.job) ? "?" : ""}</p>
        <!-- what helps and what hurts, as Experian shows for a credit score -->
        {#each [["What helps", panel.job.score.parts.filter((p) => p.points > 0), "text-success"], ["What hurts", panel.job.score.parts.filter((p) => p.points < 0).reverse(), "text-destructive"]] as [name, parts, colour]}
          {#if parts.length}<p class="text-xs {muted}">{name}</p>
            <ul class="space-y-1">{#each parts as p}<li class="flex justify-between gap-3"><span>{p.name}</span><b class="font-semibold tabular-nums {colour}">{p.points > 0 ? "+" : "−"}{Math.abs(p.points)}</b></li>{/each}</ul>{/if}
        {/each}
        <p class="text-xs {muted}">Every job starts at {panel.job.score.start}.</p>
        <p class="text-xs {muted}">{SCORE}</p>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

{#snippet matchState()}{#if panel.matchingHere}{@render busy("Matching…")}{:else}<Clock aria-hidden="true" class="size-3.5" /><span role="status">Queued</span>{/if}{/snippet}

<!-- beside "Matching…" and "Queued", as Cancel workflow is for a run in GitHub Actions -->
{#snippet cancel(size)}<Button variant="outline" {size} title="Stops this match and keeps the old score" onclick={cancelMatch}>Cancel</Button>{/snippet}

{#snippet info(text)}
  <Popover.Root>
    <Popover.Trigger openOnHover openDelay={150} class="absolute inset-y-0 right-0 flex w-8 items-center justify-center rounded-lg outline-none hover:text-link focus-visible:ring-3 focus-visible:ring-ring/50 {muted}" aria-label="What does this do?"><Info class="size-4" /></Popover.Trigger>
    <Popover.Portal>
      <Popover.Content sideOffset={6} collisionPadding={12} class="z-50 max-w-72 rounded-xl border bg-popover px-3 py-2 text-sm shadow-lg outline-none">{text}</Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

{#snippet docButton(what, text)}
  {@const now = panel.busyWith === DOCS[what].path}
  {@const about = app.status.demo ? text : !app.status.cv ? "Add your resume first" : panel.cutOff ? "Paste the full ad first." : `${text} ${uses(app.used[DOCS[what].path])}.`}
  <!-- one button to look at, but two to press: a button can't hold another. The (i) is for phones, which can't hover -->
  <span class="relative inline-flex"><Button variant="outline" class="pr-9 {app.status.cv ? '' : 'opacity-50'} {now ? "disabled:opacity-100" : ""}" title={about} disabled={app.status.cv ? panel.cantWrite : app.status.demo} onclick={() => (app.status.cv ? runHere(DOCS[what].path) : openSettings("cv"))}>{#if now}{@render busy("Writing…")}{:else}{@render ai()}{DOCS[what].name}{/if}</Button>{@render info(about)}</span>
{/snippet}

{#snippet openDoc(what, text, note = "")}
  <Button variant="outline" title={text} aria-haspopup="dialog" onclick={() => ((panel.doc = what), panel.news?.running || (panel.news = null))}>{#if panel.busyWith === DOCS[what].path}{@render busy(`Writing ${DOCS[what].name.toLowerCase()}…`)}{:else}<Check class="size-4 text-success" />{DOCS[what].name}{/if}{#if note && panel.busyWith !== DOCS[what].path}<span class="text-warning">{note}</span>{/if}</Button>
{/snippet}

{#snippet jobForm(name)}
  {#if name === panel.shownForm}
    {@const f = FORMS[name]}
    {@const locked = name === "check" && (panel.matchingHere || panel.queuedHere)}
    {@const now = locked && panel.pastedIn === panel.job.id}
    <form class="space-y-2 text-sm" onsubmit={(e) => (e.preventDefault(), sendForm())}>
      {#if f.help}<p class={muted}>{f.help}</p>{/if}
      {@render takenOut(true)}
      <textarea maxlength={f.max ?? 30000} aria-label={f.hint} placeholder={f.ad && panel.job.copied ? "Paste the original ad" : f.hint} bind:value={panel.written} bind:this={panel.area} disabled={locked}
        onkeydown={(e) => (e.isComposing ? undefined : e.key === "Escape" && name === "feedback" ? closeFeedback() : e.key === "Enter" && !e.shiftKey && (e.preventDefault(), sendForm()))}
        class="{f.ad ? "h-72" : "h-28"} w-full resize-none rounded-lg border border-input bg-background px-3 py-1.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm disabled:cursor-not-allowed disabled:opacity-50"></textarea>
      <div class="flex justify-end gap-2">{#if now}{@render cancel()}{:else if name === "feedback"}<Button variant="ghost" title="Closes this and keeps your text" onclick={closeFeedback}>Cancel</Button>{/if}<Button class={now ? "disabled:opacity-100" : ""} title="{f.title}{f.ai ? `. ${uses(app.used.check)}` : ""}" type="submit" disabled={!panel.written.trim() || locked}>{#if now}{@render matchState()}{:else}{#if f.ai}{@render ai()}{/if}{f.send}{/if}</Button></div>
    </form>
  {/if}
{/snippet}

{#snippet part(name, text)}
  <div class="flex items-center justify-between"><h3 class="font-medium">{name}</h3><Button variant="outline" size="sm" title="Copy this text" aria-label="Copy: {name}" onclick={() => copy(name, text)}>{app.copied === name ? "Copied ✓" : "Copy"}</Button></div>
{/snippet}

<section class="h-full overflow-auto rounded-xl border bg-card p-4" aria-label="Job details">
  {#if panel.job}
    {@const a = panel.job.answer}
    {@const inReview = view.toReview || view.tab === "applied"}
    <!-- in the order you use it: is it worth it, the ad, what to send, then your decision -->
    <div class="flex min-h-full flex-col">
    <div class="flex-1 space-y-4">
      <div>
        <Button variant="ghost" size="sm" title="Back to the list" class="mb-2 md:hidden" onclick={() => (panel.openId = null)}>← Back to the list</Button>
        <h2 class="text-lg font-bold break-words">{panel.job.title}</h2>
        <p class={muted}>{[panel.job.company, where(panel.job), showPay(panel.job.pay) || "pay not stated", panel.job.posted && `posted ${ago(panel.job.posted)}`].filter(Boolean).join(" · ")}</p>
        {#if panel.job.warnings.length}<p class="mt-1 text-sm text-warning">{panel.job.warnings.join(", ")}</p>{/if}
      </div>
      <div class="flex flex-wrap items-center gap-2">
        {#if !panel.job.copied && isLink(panel.job.url)}<Button variant="outline" title="Opens in a new tab" href={panel.job.url} target="_blank" rel="noopener noreferrer"><span>Open ad on <span class="text-link">{adSite(panel.job)}</span></span></Button>{/if}
        <Button variant="outline" title="Opens in a new tab" href={ENGINES[prefs.engine] + searchFor(panel.job, prefs.engine)} target="_blank" rel="noopener noreferrer"><span>Search for ad on <span class="text-link">{prefs.engine}</span></span></Button>
      </div>
      {#if panel.job.status === "applied" && panel.job.progress}
        <div class="space-y-2 rounded-lg bg-background p-3 text-sm">
          {#if !panel.job.outcome}<p class={panel.job.progress.due ? "text-warning" : ""}>{panel.job.progress.text}</p>{/if}
          <div class="flex flex-wrap items-center gap-2">
            {#each Object.entries(OUTCOMES) as [name, label]}<Button variant={panel.job.outcome === name ? "default" : "outline"} size="sm" title={panel.job.outcome === name ? "Press again to clear" : `Mark as ${label.toLowerCase()}`} aria-pressed={panel.job.outcome === name} onclick={() => mark(name)}>{label}</Button>{/each}
            {#if !panel.job.outcome && !panel.job.followed_at}<Button variant="outline" size="sm" title="Stops the reminder" onclick={() => mark("followed")}>I followed up</Button>{/if}
          </div>
          {#if panel.job.progress.due}
            {@render part("Follow-up message", panel.job.follow_up)}
            <p class="whitespace-pre-wrap">{panel.job.follow_up}</p>
          {/if}
        </div>
      {/if}
      {#if panel.job.rough}
        <!-- an estimate: only part of the ad is known, so it's kept apart from a real match -->
        <div class="relative space-y-2 rounded-lg bg-background p-3 text-sm">
          <div class="flex flex-wrap items-center gap-2">{@render guess(panel.job, "rounded-md px-2 py-0.5 font-medium whitespace-nowrap")}{#if panel.job.score}{@render score()}{/if}<span class={muted}>{estimate(panel.job)}</span></div>
          <p>{panel.job.rough.why}</p>
          <p class={muted}>{!panel.cutOff ? "Match it for a real score." : panel.job.rough.verdict === "apply" ? "Worth getting the full ad." : panel.job.rough.verdict === "skip" || panel.job.rough.rank < 45 ? "Probably skip it." : "Get the full ad if you like it."}</p>
        </div>
      {:else if a}
        <div class="relative space-y-3 rounded-lg bg-background p-3 text-sm">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              {#if estimate(panel.job)}{@render guess(panel.job, "rounded-md px-2 py-0.5 font-medium whitespace-nowrap")}{:else}<span class="rounded-md px-2 py-0.5 font-medium whitespace-nowrap {VERDICTS[panel.job.verdict][1]}" title={hasScore(panel.job) ? `${VERDICTS[panel.job.verdict][0]}. ${SCORE}` : undefined}>{result(panel.job)}{#if hasScore(panel.job)}<span class="sr-only">, {VERDICTS[panel.job.verdict][0].toLowerCase()}</span>{/if}</span>{/if}
              {#if hasScore(panel.job) && panel.job.score}{@render score()}{/if}{#if estimate(panel.job)}<span class={muted}>{estimate(panel.job)}</span>{/if}
              {#if panel.redo.match}<span class="text-warning">Old resume</span>{/if}
            </div>
            {#if !panel.cutOff || panel.redo.match || ((panel.matchingHere || panel.queuedHere) && panel.pastedIn !== panel.job.id)}{@const now = (panel.matchingHere || panel.queuedHere) && panel.pastedIn !== panel.job.id}<span class="flex items-center gap-2">{#if now}{@render cancel("sm")}{/if}<Button variant={panel.redo.match ? "outline" : "ghost"} size="sm" class="max-sm:px-1 {panel.redo.match ? "" : muted} {now ? "disabled:opacity-100" : ""}" title="{panel.redo.match ? "Uses your new resume" : "Read this ad again"}. {uses(app.used.check)}" disabled={app.status.demo || panel.matchingHere || panel.queuedHere} onclick={() => match()}>{#if now}{@render matchState()}{:else}{@render ai()}Match again{/if}</Button></span>{/if}
          </div>
          <!-- a poor match can have more points than a better one, so say why -->
          {#if panel.job.down}<p class="text-destructive"><b>Marked down:</b> {panel.job.down}</p>{/if}
          <p>{a.day_to_day}</p>
          <!-- cut off before its requirements: the rest of the answer would only be guesses -->
          {#if panel.job.verdict !== "open"}
            <ul class="flex flex-wrap gap-x-4 gap-y-1">
              {#each a.must_haves as m}<li title={m.why}><b class={MARKS[m.mark][1]} title={m.mark}>{MARKS[m.mark][0]}</b> {m.need}</li>{/each}
            </ul>
            {#if panel.job.last_choice && !panel.job.down?.startsWith("its work and place")}<p class={muted}>The work, on-site and city are your last choices.</p>{/if}
            {#if a.against_feedback && !panel.job.down?.includes(a.against_feedback.trim())}<p class="text-destructive"><b>Your rule:</b> {a.against_feedback}</p>{/if}
            {#if a.deal_breaker && panel.job.down !== a.deal_breaker.trim()}<p class="text-destructive"><b>Problem:</b> {a.deal_breaker}</p>{/if}
            {#if a.check_first}<p class="text-warning"><b>Check first:</b> {a.check_first}</p>{/if}
            <p><b>Likely reason for a no:</b> {a.rejection}</p>
          {/if}
        </div>
      {/if}

      {#if panel.job.copied || panel.cutOff || !a || panel.job.rough}<div class="flex flex-wrap items-center gap-2">
        {#if panel.job.copied || panel.cutOff}
          <span class="relative inline-flex"><Button variant="outline" class="pr-9 pl-2.5" aria-label={app.copied === "bookmarklet" ? "Bookmarklet copied" : "Copy bookmarklet"} title="Copies whole job pages in one click" onclick={() => copy("bookmarklet", bookmarklet)}>{#if app.copied === "bookmarklet"}<Check class="size-4" />{:else}<Bookmark class="size-4" />{/if}</Button>{@render info("Press the icon, then paste as the URL of a new browser bookmark. Click that on a job's page, then paste below.")}</span>
        {/if}
        {#if !panel.cutOff && (!a || panel.job.rough) && panel.shownForm !== "check"}<Button variant="outline" class={panel.matchingHere || panel.queuedHere ? "disabled:opacity-100" : ""} title="See how well this job suits you. {uses(app.used.check)}" disabled={app.status.demo || panel.matchingHere || panel.queuedHere} onclick={() => match()}>{#if panel.matchingHere || panel.queuedHere}{@render matchState()}{:else}{@render ai()}Match to my resume{/if}</Button>{#if panel.matchingHere || panel.queuedHere}{@render cancel()}{/if}{/if}
      </div>{/if}
      {#if panel.copyHere}{@render copyAlert()}{/if}
      {@render jobForm("check")}
      {#if app.status.match_failed?.[panel.job.id] && !panel.matchingHere && !panel.queuedHere}<p role="status" class="text-sm text-destructive">{app.status.match_failed[panel.job.id]}</p>{/if}

      {#if inReview}
        {@const answers = panel.job.pack?.answers ?? []}
        {@const mine = answers.filter(unsure).length}
        <!-- the same buttons before and after: once written, each opens what was written -->
        <div class="flex flex-wrap items-center gap-2">
          {#if panel.job.message}{@render openDoc("letter", "Read, copy or download it", panel.redo.letter ? "Old resume" : "")}{:else}{@render docButton("letter", "Writes a letter and form answers.")}{/if}
          {#if panel.job.cv}{@render openDoc("cv", "See the changes, or download it", panel.redo.cv ? "Old resume" : "")}{:else}{@render docButton("cv", "Rewords your resume, adding nothing new.")}{/if}
          {#if answers.length}{@render openDoc("answers", "Copy them into the application form", mine ? `${mine} to check` : "")}{/if}
        </div>
      {/if}
      {#if view.tab === "applied"}
        <Button variant="outline" class={panel.busyWith === "prep" ? "disabled:opacity-100" : ""} title="Likely questions, with answers from your resume. {uses(app.used.prep)}" disabled={app.status.running || app.status.demo} onclick={() => runHere("prep")}>{#if panel.busyWith === "prep"}{@render busy("Writing…")}{:else}{@render ai()}Interview practice{/if}</Button>
      {/if}
      {#if panel.job.prep}
        <div class="space-y-3 rounded-lg border p-3 text-sm">
          <h3 class="font-medium">Interview practice</h3>
          <!-- answers stay hidden, so you can try first -->
          {#each panel.job.prep.questions as p}
            <details><summary class="cursor-pointer">{p.question}</summary><p class="mt-1 pl-4 {p.say ? muted : 'text-warning'}" title={p.proof && `From: ${p.proof}`}>{p.say || "Not in your resume. Say so, then name something close."}</p></details>
          {/each}
          {#if panel.job.prep.ask.length}<p class="font-medium">Ask them</p><ul class="list-disc space-y-1 pl-5">{#each panel.job.prep.ask as text}<li>{text}</li>{/each}</ul>{/if}
        </div>
      {/if}

      {#if panel.job.notes.length}
        <div class="space-y-1 rounded-lg border p-3 text-sm">
          <h3 class="font-medium">Your feedback</h3>
          {#each panel.job.notes as n (n.id)}<p class="break-words {muted}">{n.text}</p>{/each}
        </div>
      {/if}
      <!-- left as you last had it when you go to another job -->
      <details class="text-xs {muted}">
        <summary class="w-fit cursor-pointer">Ad text{panel.cutOff ? " (cut off)" : ""}</summary>
        <p class="mt-2 text-sm text-foreground break-words whitespace-pre-wrap">{panel.job.full_text || panel.job.text || "Only the title is known."}</p>
      </details>
    </div>
    <!-- like the footer of a shadcn card: at the bottom of the panel when the job is short, otherwise just last -->
    <div class="-mx-4 mt-4 space-y-3 border-t px-4 pt-3">
      <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div class="flex flex-wrap items-center gap-x-1.5 text-xs {muted}">
          <span>Job {panel.job.id} ·</span>
          <!-- Adzuna's terms ask for this on each ad (at least 116 by 23 pixels), and for the next one on pay it guessed -->
          {#if panel.job.source === "Adzuna"}
            <a class="inline-flex h-[23px] min-w-[116px] items-center text-sm text-link underline" href="https://www.adzuna.com.au" target="_blank" rel="noreferrer">Jobs by Adzuna</a>
            {#if panel.job.pay?.endsWith(" estimate")}<a class="flex w-fit items-center gap-1.5 text-sm text-link underline" title="Salary estimate powered by Adzuna Jobsworth" href="https://www.adzuna.co.uk/jobs/salary-predictor.html" target="_blank" rel="noreferrer"><Calculator class="size-5" aria-hidden="true" />Adzuna Jobsworth</a>{/if}
          {:else if panel.job.source === "Himalayas"}
            <a class="text-link underline" href="https://himalayas.app" target="_blank" rel="noreferrer">From Himalayas</a>
          {:else if panel.job.source === "Jobicy"}
            <a class="text-link underline" href="https://jobicy.com" target="_blank" rel="noreferrer">From Jobicy</a>
          {:else}<span>{SOURCES[panel.job.source] ?? panel.job.source}</span>{/if}
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" title="Later matching uses it" disabled={app.status.demo} aria-expanded={panel.form === "feedback"} onclick={() => (panel.form === "feedback" ? closeFeedback() : openForm("feedback"))}>Give feedback</Button>
          {#if !panel.job.company.includes("not named")}<Button variant="secondary" size="sm" title="Hide its jobs. You confirm it below" disabled={app.status.demo} onclick={() => use("block", panel.job.company)}>Block company</Button>{/if}
        </div>
      </div>
      {@render jobForm("feedback")}
    </div>
    <!-- stays in view while you read. Side by side with the list, the buttons are on the right with the main one last. On a phone they start from the left with it first -->
    {#snippet applied()}{#if view.toReview}<Button title="Move to Applied. Nothing is sent" onclick={() => decide("applied")}>I applied</Button>{/if}{/snippet}
    {#snippet skip()}{#if view.toReview}<Button variant="outline" title="Move to Skipped" onclick={() => decide("skipped")}>Skip</Button>{/if}{/snippet}
    {#snippet review()}{#if view.tab !== "new"}<Button variant="outline" title="Back to To review, and it stays there" onclick={() => decide("new")}>Move to review</Button>{/if}{/snippet}
    <div class="sticky -bottom-4 -mx-4 mt-4 -mb-4 flex gap-2 border-t bg-card px-4 py-3 md:justify-end">
      {#each wide.current ? [review, skip, applied] : [applied, skip, review] as button}{@render button()}{/each}
    </div>
    </div>
  {:else}
    <p class="p-6 text-center text-sm {muted}">Pick a job from the list.</p>
  {/if}
</section>
