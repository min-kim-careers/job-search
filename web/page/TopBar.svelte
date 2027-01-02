<script>
  // The bar at the top: getting new jobs, the schedule, Settings and Ask AI
  import { Button } from "$lib/ui/button"
  import { Input } from "$lib/ui/input"
  import { Switch } from "$lib/ui/switch"
  import { DropdownMenu, Popover } from "bits-ui"
  import Spinner from "../shared/Spinner.svelte"
  import CalendarClock from "@lucide/svelte/icons/calendar-clock"
  import ChevronDown from "@lucide/svelte/icons/chevron-down"
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical"
  import Plus from "@lucide/svelte/icons/plus"
  import RefreshCw from "@lucide/svelte/icons/refresh-cw"
  import Settings from "@lucide/svelte/icons/settings"
  import Sparkles from "@lucide/svelte/icons/sparkles"
  import { DAYS, ROW, WAIT, dayTime, muted, timeLeft, uses, when } from "../state/text.js"
  import { app, checkEmails, phone, run } from "../state/app.svelte.js"
  import { view } from "../state/view.svelte.js"
  import { openAdd } from "../state/panel.svelte.js"
  import { prefs, ZONES, loadSchedule, openSchedule, openSettings, setSchedule } from "../state/prefs.svelte.js"
  import { chat } from "../state/chat.svelte.js"
  import { ai, stop } from "../shared/parts.svelte"
</script>

<!-- in the top bar, as it isn't about the jobs ticked in the list (Cloudscape puts such buttons in the page's header). Getting new jobs is only here: the wait until it's allowed, the button, then how it's going -->
<!-- the name is shorter on a phone under 390 pixels wide, so the bar stays on one row -->
{#snippet jobsLabel()}<span class="max-[390px]:hidden">Get new jobs</span><span class="min-[390px]:hidden">New jobs</span>{/snippet}

{#snippet newJobs()}
  {#if app.getting}
    <span role="status" class="whitespace-nowrap"><Spinner class="mr-1.5" /><span class="max-sm:sr-only">Getting new jobs… </span>{#if app.status.progress != null}{Math.round(app.status.progress * 100)}%{/if}</span>{@render stop()}
  {:else if !app.status.fetch_at}
    <Button size="sm" class="max-sm:px-2" variant={view.matchable.length ? "outline" : "default"} title="{app.status.fetched_at ? `Last run ${dayTime(app.status.fetched_at)}. ` : ""}Adds jobs without matching them{app.status.alerts ? `. ${uses(app.status.alerts)}` : ""}" disabled={app.locked || app.status.running} onclick={() => run("Get new jobs", "/run")}><RefreshCw class="size-4" aria-hidden="true" />{@render jobsLabel()}</Button>
  {:else}{@render jobsMenu()}{/if}
{/snippet}

<!-- one thin line. Its arrow shows or hides the rest, and while that's hidden the whole line can be pressed -->
<!-- like Sync fork on GitHub, with an icon and verb as in Shopify's design guide: what it does is on the button, and why it has to wait is inside. A narrow list leaves the time off the button -->
{#snippet jobsMenu()}
  <Popover.Root>
    <Popover.Trigger class="flex h-7 items-center gap-1.5 rounded-lg border border-input bg-card px-2 text-sm whitespace-nowrap outline-none hover:bg-muted focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="When you can get new jobs">
      <RefreshCw class="size-4" aria-hidden="true" />{@render jobsLabel()}<span class="text-xs {muted} @max-[48rem]:hidden">in {timeLeft(app.status.fetch_at)}</span><ChevronDown class="size-4 max-sm:hidden" aria-hidden="true" />
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content side="bottom" align="end" sideOffset={6} collisionPadding={12} class="z-50 max-h-(--bits-popover-content-available-height) w-80 max-w-[calc(100vw-1.5rem)] space-y-3 overflow-auto rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        {@const done = Math.min(100, Math.max(0, ((Date.now() / 1000 - app.status.fetched_at) / (app.status.fetch_at - app.status.fetched_at)) * 100))}
        {@const alone = app.status.next_at >= app.status.fetch_at && app.status.next_at - app.status.fetch_at < 300}
        <!-- like the progress bar of a flight on Flightradar24. It ends when you can get new jobs, which is only the next run if the schedule starts one then -->
        <div class="space-y-2">
          <p class="text-base font-semibold">{timeLeft(app.status.fetch_at)} to go</p>
          <div class="h-1.5 overflow-hidden rounded-full bg-foreground/15" role="progressbar" aria-label="Time until you can get new jobs" aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(done)} aria-valuetext="{timeLeft(app.status.fetch_at)} to go"><div class="h-full rounded-full bg-linear-to-r from-primary to-primary-end" style:width="{done}%"></div></div>
          <div class="flex justify-between gap-3 text-xs">
            <p><span class={muted}>Last run</span><br />{dayTime(app.status.fetched_at)}</p>
            <p class="text-right"><span class={muted}>{alone ? "Next run" : "Ready"}</span><br />{dayTime(app.status.fetch_at)}</p>
          </div>
          <p class="text-xs {muted}">{WAIT}</p>
        </div>
        <!-- how the last check went takes the button's place until it can be pressed again -->
        {#if app.checking}<p role="status" class={muted}><Spinner class="mr-1.5" />Checking emails…</p>
        {:else if app.status.emails?.text}<p role="status" class={muted}>Alert emails: {app.status.emails.text}. Check again {when(app.status.emails.at)}.</p>
        {:else if app.status.mailbox && !app.status.emails?.at && !app.status.demo}<Button variant="outline" class="w-full" title="Adds jobs from alert emails. No AI" disabled={app.status.running} onclick={checkEmails}>Check emails</Button>{/if}
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<!-- seven equal days in one row, as in Android's Clock, and every row ends at the same edges -->
{#snippet scheduleBody()}
  <div class="grid gap-2">
    <div class="grid grid-cols-7 gap-1">
      {#each DAYS as name, n}
        {@const on = prefs.schedule.days.includes(n)}
        <Button variant={on ? "secondary" : "outline"} size="sm" class="w-full min-w-0 px-0 {on ? "bg-clip-border" : "text-muted-foreground hover:bg-transparent dark:hover:bg-transparent"}" title={on ? `Don't run on ${name}` : `Run on ${name}`} aria-pressed={on} onclick={() => setSchedule({ days: on ? prefs.schedule.days.replace(n, "") : prefs.schedule.days + n })}>{name}</Button>
      {/each}
    </div>
    <Input type="time" class="w-full" aria-label="Time" value={prefs.schedule.time} onchange={(e) => e.target.value && setSchedule({ time: e.target.value })} />
    <select class="h-8 w-full min-w-0 rounded-lg border border-input bg-card px-2 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="Timezone" aria-label="Timezone" value={prefs.schedule.timezone} onchange={(e) => setSchedule({ timezone: e.target.value })}>
      {#each ZONES as zone}<option value={zone}>{zone.replaceAll("_", " ")}</option>{/each}
      {#if !ZONES.includes(prefs.schedule.timezone)}<option value={prefs.schedule.timezone}>{prefs.schedule.timezone}</option>{/if}
    </select>
  </div>
  <p class={muted}>Only gets new jobs. You choose which to match.</p>
  {#if app.status.claude_mail}<p class={muted}><Sparkles class="mr-1 inline size-3.5" aria-hidden="true" />{app.status.mailbox ? "Indeed's search uses" : "Indeed's search and alert emails use"} AI on some runs.</p>{/if}
{/snippet}

<header class="@container flex flex-wrap items-center gap-2 max-sm:flex-nowrap">
  <h1 class="font-name text-lg font-bold whitespace-nowrap max-sm:min-w-0 max-sm:truncate sm:mr-2 sm:text-2xl">Job <span class="max-sm:hidden">Search</span> Copilot</h1>
  <div class="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-1 max-[379px]:gap-0.5 max-sm:shrink-0 max-sm:flex-nowrap sm:gap-2 order-last">
    <!-- on a phone, Add job, the schedule and Settings are in the three-dot menu at the end, as in Android's app bar: https://developer.android.com/training/appbar/actions.html -->
    <Button variant="outline" size="sm" class="max-sm:hidden" title="Paste a job from any site" aria-label="Add job" disabled={app.status.demo} onclick={openAdd}><Plus class="size-4" />Add job</Button>
    {#if app.otherRun}
      <span role="status" class="px-1 text-sm whitespace-nowrap {muted}"><Spinner class="sm:hidden" /><span class="max-sm:sr-only">{app.status.step || "Working"}…</span></span>
      {@render stop()}
    {/if}
    <!-- a phone has no room for it beside Stop, and it can't be used until that run ends -->
    <span class="contents {app.otherRun ? 'max-sm:hidden' : ''}">{@render newJobs()}</span>
    <Popover.Root bind:open={prefs.scheduleOpen} onOpenChange={(open) => open && loadSchedule()}>
      <Popover.Trigger disabled={app.status.demo}>
        {#snippet child({ props })}<Button {...props} variant="ghost" size="sm" class="px-1.5 max-sm:hidden" aria-label="Search schedule" title="Search schedule"><CalendarClock class="size-4.5" /></Button>{/snippet}
      </Popover.Trigger>
      <Popover.Portal>
        <!-- its own button is hidden on a phone, so there it opens under the three dots, and gives the focus back to them -->
        <Popover.Content customAnchor={phone.current ? app.moreButton : null} onCloseAutoFocus={(e) => phone.current && (e.preventDefault(), app.moreButton?.focus())} side="bottom" align="end" sideOffset={6} collisionPadding={12} class="z-50 max-h-(--bits-popover-content-available-height) w-80 max-w-[calc(100vw-1.5rem)] space-y-2 overflow-auto rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
          {#if prefs.schedule}
            <div class="flex items-center justify-between gap-3">
              <p class="text-base font-semibold">{!prefs.schedule.enabled ? "The schedule is off" : app.status.next_at ? `Next run ${dayTime(app.status.next_at)}` : "Pick at least one day"}</p>
              <Switch aria-label="Run on a schedule" title={prefs.schedule.enabled ? "Turn off" : "Turn on. Gets new jobs at the set time"} bind:checked={() => !!prefs.schedule.enabled, (enabled) => setSchedule({ enabled })} />
            </div>
            {#if prefs.schedule.enabled && app.status.next_at && app.status.next_at < app.status.fetch_at}<p class={muted}>Too early for new jobs, so that run will be skipped.</p>{/if}
            {@render scheduleBody()}
          {/if}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
    <Button variant="ghost" size="sm" class="px-1.5 max-sm:hidden" aria-label="Settings" title="Settings" aria-haspopup="dialog" disabled={app.status.demo} onclick={() => openSettings()}><Settings class="size-4.5" /></Button>
    <Button bind:ref={chat.askButton} variant={chat.askOpen ? "secondary" : "ghost"} size="sm" class="max-sm:px-1.5" aria-label="Ask AI" aria-expanded={chat.askOpen} title="Ask about your jobs, or tell the app what to do" onclick={() => (chat.askOpen = !chat.askOpen)}>{#if chat.asking && !chat.askOpen}<Spinner />{:else}{@render ai()}{/if}<span class={app.getting || app.otherRun ? "max-sm:hidden" : "max-[350px]:hidden"}>Ask AI</span></Button>
    <DropdownMenu.Root onOpenChangeComplete={(open) => !open && (app.afterMenu?.(), (app.afterMenu = null))}>
      <DropdownMenu.Trigger>
        {#snippet child({ props })}<Button {...props} bind:ref={app.moreButton} variant="ghost" size="sm" class="px-1.5 sm:hidden" aria-label="More" title="Add job, schedule and settings"><EllipsisVertical class="size-4.5" /></Button>{/snippet}
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={6} collisionPadding={12} preventScroll={false} class="z-50 w-44 rounded-xl border bg-popover p-1.5 text-sm shadow-lg outline-none">
          {#each [["Add job", Plus, openAdd], ["Schedule", CalendarClock, openSchedule], ["Settings", Settings, () => openSettings()]] as [label, Icon, open]}
            <DropdownMenu.Item class="{ROW} data-disabled:opacity-50" disabled={app.status.demo} onSelect={() => (app.afterMenu = open)}><Icon class="size-4" aria-hidden="true" />{label}</DropdownMenu.Item>
          {/each}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  </div>
</header>
