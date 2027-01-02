<script>
  // The list of jobs, its filters, and what can be done with the ticked ones
  import { Button } from "$lib/ui/button"
  import { DropdownMenu, ScrollArea } from "bits-ui"
  import Spinner from "../shared/Spinner.svelte"
  import Check from "@lucide/svelte/icons/check"
  import Clock from "@lucide/svelte/icons/clock"
  import ChevronDown from "@lucide/svelte/icons/chevron-down"
  import ExternalLink from "@lucide/svelte/icons/external-link"
  import Minus from "@lucide/svelte/icons/minus"
  import X from "@lucide/svelte/icons/x"
  import { OLD, ROW, SCORE, SOURCES, TABS, VERDICTS, ago, daysSince, estimate, hasScore, isLink, muted, result, showPay, tag, where } from "../state/text.js"
  import { app, matchIds, showTip } from "../state/app.svelte.js"
  import { view, FILTERS, NONE, canMatch, choices, leftOut, matchTicked, needsAd, picked, pill, setFilter, skipHere, skipTicked, tickAll, tickJob, toggle, untick, wheelAcross } from "../state/view.svelte.js"
  import { panel, pick } from "../state/panel.svelte.js"
  import { ai, busy, guess, stop } from "../shared/parts.svelte"
</script>

<!-- a thin line on the top edge of what is being worked on, over its border, so nothing moves. Material Design: a line attached to a container says the progress is about that container.
     part: 0 to 1, from real counts, or null if it can't be told -->
{#snippet edge(label, part = null)}
  <div role="progressbar" aria-label={label} aria-valuemin="0" aria-valuemax="100" aria-valuenow={part == null ? undefined : Math.round(part * 100)} class="absolute inset-x-0 top-0 z-10 h-[3px] overflow-hidden rounded-t-xl bg-accent">
    <div class="h-full bg-linear-to-r from-primary to-primary-end transition-[width] duration-700 motion-reduce:transition-none {part ? "" : "animate-pulse"}" style:width="{(part || 1) * 100}%"></div>
  </div>
{/snippet}

{#snippet badge(j)}
  <!-- in the score's place and as tall, like the status on each run in GitHub Actions -->
  {#if app.status.matching?.includes(j.id)}<span class="{tag} gap-1.5 bg-accent"><Spinner />Matching…</span>
  {:else if app.status.queued?.includes(j.id)}<span class="{tag} gap-1 bg-muted {muted}"><Clock class="size-3" aria-hidden="true" />Queued</span>
  {:else if estimate(j)}{@render guess(j, tag)}
  {:else if j.verdict}
    <span class="{tag} {VERDICTS[j.verdict][1]}" title={hasScore(j) ? `${VERDICTS[j.verdict][0]}. ${SCORE}` : undefined}>{result(j)}{#if hasScore(j)}<span class="sr-only">, {VERDICTS[j.verdict][0].toLowerCase()}</span>{/if}</span>
  {:else if view.toReview}
    <span class="{tag} bg-muted {muted}">{j.source.endsWith(" email") && !j.has_full ? "Title only" : j.weak ? "Weak match" : "Not matched yet"}</span>
  {/if}
{/snippet}

<!-- the menus above the list, with rows as in shadcn's Tasks table: a tick box (or a tick, if only one can be picked), the name, then how many jobs -->
{#snippet floating(rows)}
  <DropdownMenu.Portal>
    <DropdownMenu.Content align="start" sideOffset={6} collisionPadding={12} preventScroll={false} class="z-50 max-h-(--bits-floating-available-height) w-56 max-w-[calc(100vw-1.5rem)] overflow-auto rounded-xl border bg-popover p-1.5 text-sm shadow-lg outline-none">{@render rows()}</DropdownMenu.Content>
  </DropdownMenu.Portal>
{/snippet}

{#snippet row(on, label, count, box = false)}
  <span class="flex size-4 shrink-0 items-center justify-center {box ? `rounded border ${on ? "border-primary bg-primary text-primary-foreground" : "border-muted-foreground"}` : ""}" aria-hidden="true">{#if on}<Check class={box ? "size-3" : "size-4"} />{/if}</span>
  <span class="min-w-0 truncate">{label}</span><span class="ml-auto pl-3 tabular-nums {muted}">{count}</span>
{/snippet}

{#snippet tickBox(on, some = false, green = false)}
  <span class="flex size-4 items-center justify-center rounded border {green ? "border-success bg-success text-card" : on || some ? "border-primary bg-primary text-primary-foreground" : "border-muted-foreground bg-card"}" aria-hidden="true">{#if on}<Check class="size-3" />{:else if some}<Minus class="size-3" />{/if}</span>
{/snippet}

<!-- the box above the list and its menu, as in Gmail's inbox and PatternFly's bulk selection: https://www.patternfly.org/patterns/bulk-selection/ -->
{#snippet tickMenu()}
  {@const all = view.tickedJobs.length > 0 && view.tickedJobs.length === view.visible.length}
  {@const ready = view.visible.filter((j) => j.ready && canMatch(j))}
  {@const old = view.visible.filter((j) => j.old && canMatch(j))}
  <!-- its box is exactly above those in the list: both have their middle 21 pixels from the edge. Its arrow's background starts 6 pixels after the box, and the number of jobs 8 after that, so what you see of all three is about evenly spaced -->
  <div class="ml-2.25 flex shrink-0 items-center">
    <button type="button" role="checkbox" aria-checked={all ? "true" : view.tickedJobs.length ? "mixed" : "false"} class="grid h-8 w-6 place-items-center rounded-md outline-none hover:bg-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50" title={view.tickedJobs.length ? "Untick all" : "Tick all in this list"} aria-label="Tick all jobs" disabled={!view.visible.length} onclick={() => (view.tickedJobs.length ? untick() : tickAll(view.visible))}>{@render tickBox(all, view.tickedJobs.length > 0)}</button>
    <DropdownMenu.Root bind:open={view.tickMenuOpen}>
      <DropdownMenu.Trigger class="ml-0.5 grid h-8 w-6 place-items-center rounded-md outline-none hover:bg-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50" title={view.tickMenuOpen ? undefined : "Choose which to tick"} aria-label="Choose which to tick" disabled={!view.visible.length}><ChevronDown class="size-4" aria-hidden="true" /></DropdownMenu.Trigger>
      {#snippet which()}
        {#each [["All", view.visible], ["None", []], ["Ready to match", ready], ...(old.length ? [["Old resume", old]] : [])] as [label, list]}
          <DropdownMenu.Item class={ROW} disabled={label === "Ready to match" && !list.length} onSelect={() => tickAll(list)}><span>{label}</span>{#if label !== "None"}<span class="ml-auto pl-3 tabular-nums {muted}">{list.length}</span>{/if}</DropdownMenu.Item>
        {/each}
      {/snippet}
      {@render floating(which)}
    </DropdownMenu.Root>
  </div>
{/snippet}

<section class="flex h-full flex-col" aria-label="Job list">
  <div class="mb-2 flex h-8 items-center gap-2 text-sm max-[359px]:text-xs" role="group" aria-label="List and filters">
    <!-- shadcn-svelte's Scroll Area: https://shadcn-svelte.com/docs/components/scroll-area. type="auto": its bar shows whenever the pills don't fit, and only then.
         The bar hangs in the gap under the row, so it covers nothing and the height stays. The focus ring is inside the pills, as it would be cut off here -->
    <ScrollArea.Root type="auto" class="min-w-0">
    <ScrollArea.Viewport class="w-full" onwheel={wheelAcross}>
    <div class="flex w-max items-center gap-2">
    <!-- which list, before the filters, as in Shopify's orders: https://help.shopify.com/en/manual/shopify-admin/productivity-tools/searching-filtering-views. It's a heading and not a pill, as it isn't a filter: it never turns pink, and the X doesn't change it. Twice the pills' gap sets it apart, not a line: https://v4-archive.patternfly.org/v4/design-guidelines/usage-and-behavior/toolbar. Always here, as it's the only way to another list -->
    <DropdownMenu.Root>
      <DropdownMenu.Trigger class="mr-2 flex h-8 shrink-0 items-center gap-1 rounded-md text-base font-semibold whitespace-nowrap outline-none hover:text-link focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset" title="Which jobs to show">{TABS[view.tab]}<ChevronDown class="size-4 shrink-0" aria-hidden="true" /></DropdownMenu.Trigger>
      {#snippet lists()}
        <DropdownMenu.RadioGroup bind:value={() => view.tab, (name) => ((view.tab = name), (view.shown = null))}>
          {#each Object.entries(TABS).filter(([name]) => !["closed", "low"].includes(name) || view.tab === name || app.status.counts[name]) as [name, label]}
            <DropdownMenu.RadioItem value={name} class={ROW}>{#snippet children({ checked })}{@render row(checked, label, app.status.counts[name] ?? 0)}{/snippet}</DropdownMenu.RadioItem>
          {/each}
        </DropdownMenu.RadioGroup>
      {/snippet}
      {@render floating(lists)}
    </DropdownMenu.Root>
    {#each Object.entries(FILTERS) as [name, f]}
      <DropdownMenu.Root>
        <DropdownMenu.Trigger class="flex h-8 shrink-0 items-center gap-1 rounded-full border pr-2 pl-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset whitespace-nowrap {picked(name).length ? "border-primary bg-primary/15 font-medium text-link" : "border-input hover:bg-foreground/5"}" title={f.label} aria-label={f.many || !picked(name).length ? pill(name) : `${f.label}: ${pill(name)}`}>{pill(name)}<ChevronDown class="size-3.5 shrink-0" aria-hidden="true" /></DropdownMenu.Trigger>
        {#snippet options()}
          {#if f.many}
            {#each choices(name) as [value, label, count] (value)}
              <DropdownMenu.CheckboxItem closeOnSelect={false} class={ROW} bind:checked={() => picked(name).includes(value), (on) => toggle(name, value, on)}>{#snippet children({ checked })}{@render row(checked, label, count, true)}{/snippet}</DropdownMenu.CheckboxItem>
            {/each}
            {#if picked(name).length}
              <DropdownMenu.Separator class="my-1 h-px bg-border" />
              <DropdownMenu.Item closeOnSelect={false} class="{ROW} justify-center" onSelect={() => setFilter(name, [])}>Clear</DropdownMenu.Item>
            {/if}
          {:else}
            <DropdownMenu.RadioGroup bind:value={() => picked(name), (value) => setFilter(name, value)}>
              {#each choices(name) as [value, label, count] (value)}
                <DropdownMenu.RadioItem {value} class={ROW}>{#snippet children({ checked })}{@render row(checked, label, count)}{/snippet}</DropdownMenu.RadioItem>
              {/each}
            </DropdownMenu.RadioGroup>
          {/if}
        {/snippet}
        {@render floating(options)}
      </DropdownMenu.Root>
    {/each}
    </div>
    </ScrollArea.Viewport>
    <ScrollArea.Scrollbar orientation="horizontal" class="flex h-2 translate-y-full touch-none p-0.5 select-none"><ScrollArea.Thumb class="flex-1 rounded-full bg-muted-foreground/60 hover:bg-muted-foreground" /></ScrollArea.Scrollbar>
    </ScrollArea.Root>
    {#if view.filtered}<Button variant="ghost" size="icon-xs" class="ml-auto shrink-0 rounded-full" title={view.shown ? "Close these results, and go back to your list" : "Clear, and show the whole list"} aria-label={view.shown ? "Close these results" : "Clear the filters"} onclick={() => (view.shown ? (view.shown = null) : (view.filters = { ...NONE }))}><X class="size-4" /></Button>{/if}
  </div>
  {#if app.status.tally?.applied && (view.tab === "new" || view.tab === "applied")}
    {@const t = app.status.tally}
    <div class="mb-2 flex items-center justify-between gap-2 text-sm">
      <span class={muted}>{t.applied} applied{t.interviews ? ` · ${t.interviews} interview${t.interviews === 1 ? "" : "s"}` : ""}{t.offers ? ` · ${t.offers} offer${t.offers === 1 ? "" : "s"}` : ""}</span>
      {#if t.due && view.tab === "new"}<Button variant="outline" size="sm" title="See applications to follow up" onclick={() => ((view.tab = "applied"), (view.shown = null))}>Follow up {t.due}</Button>{/if}
    </div>
  {/if}
  <!-- one box: this row is its header and stays while the jobs scroll under it, as in GitHub's list of issues. It's as tall as the row and the gap under it were, so the jobs haven't moved -->
  <div class="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border bg-card">
  {#if app.matching}{@render edge("Matching jobs to your resume", app.status.done / app.status.total)}{/if}
  <!-- how many jobs, or how many are ticked, and what can be done with them. Each kind looks different: the list's name is a heading, a filter is a round pill, an action is a button -->
  <!-- Match and Skip are always here, greyed out until jobs are ticked, so people can see what the ticks are for: https://cloudscape.design/patterns/general/disabled-and-read-only-states/
       They use aria-disabled then, as a button with disabled gets no hover text or focus. Pink is for one button: Match here, or else Get new jobs, when it can be pressed -->
  <div class="@container flex h-10 shrink-0 items-center gap-2 border-b pr-3 text-sm">
    {#if view.toReview}{@render tickMenu()}{/if}
    {#if view.tickedJobs.length}
      <span role="status" class="min-w-0 truncate font-medium tabular-nums">{view.tickedJobs.length} selected</span>
    {:else}
    {#if app.matching}<span class="ml-auto flex items-center gap-2 whitespace-nowrap tabular-nums"><span role="status"><Spinner class="mr-1.5" />Matching {app.status.done} of {app.status.total}</span>{@render stop("xs")}</span>
    {:else}
      <!-- without room for all of it, the number wraps to a second line, which is hidden. The empty span is what stays on the first -->
      <span class="flex h-5 min-w-0 flex-1 flex-wrap overflow-hidden {view.toReview ? "" : "ml-3"} {muted}"><span class="h-5 w-0"></span><span class="whitespace-nowrap">{view.filtered ? `${view.visible.length} of ` : ""}{view.jobs.length} job{view.jobs.length === 1 ? "" : "s"}</span></span>
    {/if}
    {/if}
    {#if view.toReview && (view.tickedJobs.length || !app.matching)}
      {@const idle = !view.tickedJobs.length && !view.skipping}
      {@const grey = idle ? "cursor-not-allowed opacity-50 hover:bg-background active:not-aria-[haspopup]:translate-y-0 dark:hover:bg-input/30" : ""}
      <div class="ml-auto flex shrink-0 items-center gap-2">
        <Button variant={idle ? "outline" : "default"} size="sm" class="tabular-nums {grey}" title={idle ? "Tick jobs to match them" : app.status.running ? "Wait until this run ends" : view.matchTitle} aria-disabled={idle || undefined} disabled={!idle && (app.locked || app.status.running || view.skipping || !view.matchable.length)} onclick={() => idle || matchTicked()}>{@render ai()}{idle ? "Match" : app.status.running ? "Busy" : view.matchLabel}</Button>
        <Button variant="outline" size="sm" class={grey} title={idle ? "Tick jobs to skip them" : "Move to Skipped"} aria-disabled={idle || undefined} disabled={!idle && (app.locked || view.skipping)} onclick={() => idle || skipTicked()}>{#if view.skipping}{@render busy("Skipping…")}{:else}Skip{/if}</Button>
      </div>
    {/if}
  </div>
  <ul class="min-h-0 flex-1 divide-y overflow-auto" onscroll={() => (app.tip = null)}>
    {#each view.visible as j (j.id)}
      {@const link = isLink(j.url)}
      {@const quick = link || view.toReview}
      {@const noAd = view.toReview && needsAd(j)}
      <!-- the open job has a pink bar and fill. The one under the mouse is only a little lighter -->
      <li id="job-{j.id}" class="group relative">
        <!-- the same space on all sides: the bar is 3 of the left side's 12 pixels. The last line leaves room for the icons, so nothing moves -->
        <button data-open title="See this job" class="flex w-full flex-col gap-0.5 border-l-3 py-3 pr-3 {view.toReview ? "pl-9" : "pl-2.25"} text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset {quick ? "[@media(hover:hover)]:[&>span:last-child]:pr-14" : ""} {j.id === panel.openId ? "border-primary bg-accent" : "border-transparent group-hover:bg-foreground/7"}" onclick={() => pick(j.id)}
          onfocus={(e) => estimate(j) && !matchIds(app.status).includes(j.id) && e.currentTarget.matches(":focus-visible") && showTip(e.currentTarget.querySelector("[data-estimate]"), estimate(j))} onblur={() => (app.tip = null)} onkeydown={(e) => e.key === "Escape" && (app.tip = null)}>
          <!-- the right column goes down beside the company too, so a note under the score adds no height. Without one, the company has the whole width -->
          <span class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-0.5"><span class="min-w-0 leading-6 font-medium break-words">{j.title}</span>
            <span class="flex flex-col items-center {noAd || j.old ? "row-span-2" : ""}">{@render badge(j)}{#if noAd}<span class="-mx-3 text-xs font-medium whitespace-nowrap text-warning" title="Match needs the full ad">Full ad missing</span>{:else if j.old}<span class="text-xs font-medium text-warning" title="Scored with your old resume">Old resume</span>{/if}</span>
            <span class="truncate text-sm {muted} {noAd || j.old ? "" : "col-span-2"}">{[j.company, where(j)].filter(Boolean).join(" · ")}</span></span>
          {#if j.progress}<span class="block text-sm {j.progress.due ? 'text-warning' : j.outcome && j.outcome !== 'rejected' ? 'text-success' : muted}">{j.progress.text}</span>
          {:else}<span class="block text-sm {muted}">{[j.posted && (view.toReview && daysSince(j.posted) > OLD ? `${ago(j.posted)}, may be filled` : ago(j.posted)), SOURCES[j.source], showPay(j.pay)].filter(Boolean).join(" · ")}</span>{/if}
          {#if j.reason}<span class="block text-sm text-warning">{j.reason}</span>
          {:else if j.warnings[0]?.startsWith("you applied")}<span class="block text-sm text-warning">{j.warnings[0]}</span>{/if}
        </button>
        <!-- after the job in the code, as a button can't be inside another, and level with its title. Every job can be ticked: Match says how many it will do -->
        {#if view.toReview}<button type="button" role="checkbox" aria-checked={view.ticked.has(j.id)} class="absolute top-1.5 left-0.75 grid size-9 place-items-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset" title={leftOut(j) || "Tick to match or skip. Shift-click ticks a run"} aria-label="Tick: {j.title}{leftOut(j) && `. ${leftOut(j)}`}" onmousedown={(e) => e.shiftKey && e.preventDefault()} onclick={(e) => tickJob(e, j.id)}>{@render tickBox(view.ticked.has(j.id), false, !!leftOut(j))}</button>{/if}
        <!-- level with the last line, only with a mouse or keyboard: on a touch screen these are in the open job -->
        {#if quick}
          <div class="absolute right-3 bottom-3 hidden gap-2 opacity-0 group-hover:opacity-100 group-has-focus-visible:opacity-100 [@media(hover:hover)]:flex">
            {#if view.toReview}<Button variant="ghost" size="icon-xs" class="size-5" title="Skip" aria-label="Skip: {j.title}" onclick={(e) => skipHere(e, j)}><X class="size-4" /></Button>{/if}
            {#if link}<Button variant="ghost" size="icon-xs" class="size-5" title="Open ad in a new tab" aria-label="Open ad: {j.title}" href={j.url} target="_blank" rel="noopener noreferrer"><ExternalLink class="size-4" /></Button>{/if}
          </div>
        {/if}
      </li>
    {:else}
      <li class="p-6 text-center text-sm {muted}">{view.jobs.length ? "Nothing matches." : "Nothing here yet."}</li>
    {/each}
  </ul>
  </div>
</section>
