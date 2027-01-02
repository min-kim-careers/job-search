<script>
  // The Ask panel, beside the jobs
  import { Button } from "$lib/ui/button"
  import * as Item from "$lib/ui/item"
  import * as Sidebar from "$lib/ui/sidebar"
  import { Popover } from "bits-ui"
  import Spinner from "../shared/Spinner.svelte"
  import ArrowUp from "@lucide/svelte/icons/arrow-up"
  import ChevronRight from "@lucide/svelte/icons/chevron-right"
  import X from "@lucide/svelte/icons/x"
  import { muted, uses, when } from "../state/text.js"
  import { app, setModel } from "../state/app.svelte.js"
  import { view } from "../state/view.svelte.js"
  import { panel } from "../state/panel.svelte.js"
  import { chat, FEW, ask, boxKey, closeAsk, dropTag, openFound, useIdea } from "../state/chat.svelte.js"
  import { ai } from "../shared/parts.svelte"
</script>

<!-- how much of the AI plan was used when the app last used it: the fullest of its limits, and all of them when you point at it -->
{#snippet ring()}
  {@const limits = app.status.ai.limits}
  {@const now = (limits?.each ?? []).map((l) => ({ ...l, over: l.resets && l.resets * 1000 < Date.now() }))}
  {@const share = Math.max(0, ...now.filter((l) => !l.over).map((l) => l.used))}
  {@const colour = (used) => (used >= 0.95 ? "text-destructive" : used >= 0.8 ? "text-warning" : "text-link")}
  <Popover.Root>
    <Popover.Trigger openOnHover openDelay={150} class="flex size-7 items-center justify-center rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50" aria-label="How much of your AI plan is used">
      <svg viewBox="0 0 20 20" class="size-4 -rotate-90 {colour(share)}" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true">
        <circle cx="10" cy="10" r="8" class="opacity-25" />
        {#if share}<circle cx="10" cy="10" r="8" pathLength="100" stroke-dasharray="{Math.min(100, share * 100)} 100" />{/if}
      </svg>
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content side="top" sideOffset={6} collisionPadding={12} class="z-50 w-72 space-y-3 rounded-xl border bg-popover p-3 text-sm shadow-lg outline-none">
        <div><p class="font-medium">Your AI plan</p><p class="flex items-center gap-1 text-xs {muted}">{@render ai()} and Send use it.</p></div>
        {#each now as l (l.name)}
          <div class="space-y-1">
            <p class="flex justify-between gap-2"><span>{l.name}</span>{#if !l.over}<span>{Math.round(l.used * 100)}% used</span>{/if}</p>
            <div class="h-1.5 overflow-hidden rounded-full bg-foreground/15 {colour(l.used)}" aria-hidden="true"><div class="h-full rounded-full bg-current" style="width: {l.over ? 0 : Math.min(100, l.used * 100)}%"></div></div>
            {#if l.over || l.resets}<p class="text-xs {muted}">{l.over ? "Has reset since" : `Resets ${when(l.resets)}`}</p>{/if}
          </div>
        {/each}
        <p class="text-xs {muted}">{!app.status.ai.has_limits ? "The limits aren't known yet." : now.length ? `As of ${when(limits.at)}. Other use shows up later.` : `Shows up after you next use AI.`}</p>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<!-- as in Gmail: closed until asked for, then beside the list and the open job. It slides over them where there's no room -->
<Sidebar.Root side="right" title="Ask AI" onkeydown={(e) => e.key === "Escape" && closeAsk()}>
  <Sidebar.Header class="flex-row items-center gap-1 p-4 pb-2">
    <h2 class="mr-auto text-base font-semibold">Ask AI</h2>
    {#if chat.said.length}<Button variant="ghost" size="sm" title="Clear messages" disabled={chat.asking} onclick={() => ((chat.said = []), (view.shown = null))}>Clear</Button>{/if}
    <Button variant="ghost" size="sm" class="px-1.5" title="Close" aria-label="Close" onclick={closeAsk}><X class="size-4" /></Button>
  </Sidebar.Header>
  <Sidebar.Content class="px-4 text-sm">
    <div class="min-h-0 flex-1 space-y-2 overflow-auto" role="log" {@attach (box) => void (chat.said.at(-1)?.app, (box.scrollTop = box.scrollHeight))}>
      {#each chat.said as s}
        {#if s.you}<p class="line-clamp-2 break-words {muted}">{s.you}</p>{/if}
        {#if s.found?.length}
          <!-- shadcn's Item, as its docs show it for a link: small, outlined, a title and a line under it -->
          <Item.Group class="gap-2">
            {#each s.all ? s.found : s.found.slice(0, FEW) as j}
              <div role="listitem">
                <Item.Root variant="outline" size="sm" class="w-full text-left hover:bg-accent/50">
                  {#snippet child({ props })}
                    <button type="button" {...props} title={j.ids ? "Show its jobs in the list" : "Open this job"} onclick={() => openFound(j)}>
                      <Item.Content><Item.Title>{j.title}</Item.Title><Item.Description>{j.note}</Item.Description></Item.Content>
                      <ChevronRight class="size-4 shrink-0" aria-hidden="true" />
                    </button>
                  {/snippet}
                </Item.Root>
              </div>
            {/each}
          </Item.Group>
          {#if s.found.length > FEW}<Button variant="ghost" size="sm" title={s.all ? "Show only the first few" : "Show the rest here"} onclick={() => (s.all = !s.all)}>{s.all ? "Show less" : `Show all ${s.found.length}`}</Button>{/if}
        {/if}
        {#if s.app || !s.found}<p class="break-words whitespace-pre-wrap">{#if !s.app}<Spinner class="mr-1.5" />{/if}{s.app || "Thinking…"}</p>{/if}
      {/each}
    </div>
  </Sidebar.Content>
  <Sidebar.Footer class="p-4 pt-2 text-sm">
    <!-- the first few of each group, then all, as in Gmail. Sparkles: it uses the AI plan -->
    {@const few = chat.said.length ? 0 : 3}
    <div class="flex max-h-[50dvh] min-w-0 flex-col items-start gap-3 overflow-x-hidden overflow-y-auto">
      {#each [["No AI", chat.ideas.filter((i) => i.find), "Answered from your saved jobs"], ["Uses AI", chat.ideas.filter((i) => !i.find), uses()]] as [heading, group, title] (title)}
        {#if group.length && (chat.allIdeas || few)}
          <div role="group" aria-label={heading} class="flex w-full min-w-0 flex-col items-start gap-1.5">
            <p class="text-xs font-medium {muted}">{heading}</p>
            {#each chat.allIdeas ? group : group.slice(0, few) as idea (idea.text)}
              <Button variant="secondary" size="sm" class="h-auto max-w-full shrink-0 py-1.5 text-left whitespace-normal" {title} disabled={app.locked || chat.asking} onclick={() => useIdea(idea)}>{#if !idea.find}{@render ai()}{/if}<span class="min-w-0 break-words">{idea.text}</span></Button>
            {/each}
          </div>
        {/if}
      {/each}
      {#if chat.ideas.length}<Button variant="ghost" size="sm" title={chat.allIdeas ? "Show fewer questions" : "Show every ready-made question"} aria-expanded={chat.allIdeas} onclick={() => (chat.allIdeas = !chat.allIdeas)}>{chat.allIdeas ? "Show less" : chat.said.length ? "Suggestions" : "Show all"}</Button>{/if}
    </div>
    <!-- one row: the text, then the AI and Send, which stay at the bottom as the text grows. Enter sends, Shift+Enter starts a new line -->
    <form class="rounded-2xl border border-input bg-card p-1.5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50" onsubmit={(e) => (e.preventDefault(), ask())}>
      {#if chat.chosen}<div class="flex flex-wrap gap-1.5 px-1 pt-0.5 pb-1">
        {#each [chat.chosen?.tag, chat.value].filter(Boolean) as tag, n}
          <button type="button" class="max-w-full truncate rounded-md bg-primary/15 px-2 py-0.5 font-medium text-link hover:bg-primary/25" title="Remove" aria-label="Remove {tag}" onclick={() => (n ? dropTag() : ((chat.preset = chat.value = ""), chat.box.focus()))}>{tag} <span aria-hidden="true">✕</span></button>
        {/each}
      </div>{/if}
      <div class="flex items-end gap-2">
        <textarea rows="1" maxlength="30000" aria-label="Ask AI" placeholder={chat.value ? "" : chat.chosen?.hint ?? (panel.openId ? "Ask about this job" : "Ask anything")} disabled={app.locked} bind:value={chat.typed} bind:this={chat.box} onkeydown={boxKey}
          class="field-sizing-content max-h-[min(12rem,30dvh)] min-w-0 flex-1 resize-none bg-transparent px-1.5 py-1 placeholder-shown:whitespace-nowrap placeholder-shown:overflow-hidden md:py-1.5 text-base outline-none md:text-sm"></textarea>
        <div class="flex shrink-0 items-center gap-1.5">
          {#if app.status.models && !app.status.demo}
            <select class="field-sizing-content h-8 min-w-0 rounded-md bg-card px-1 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50 {muted}" aria-label="AI model" title="AI model. The first uses the least of your plan" value={app.status.model} onchange={(e) => setModel(e.target.value)}>
              {#each Object.entries(app.status.models) as [name, label], i}<option value={name}>{app.tiers[i] ?? label}</option>{/each}
              {#if !(app.status.model in app.status.models)}<option value={app.status.model}>{app.status.model}</option>{/if}
            </select>
            {#if app.status.ai}{@render ring()}{/if}
          {/if}
          <Button type="submit" variant={chat.canSend ? "default" : "ghost"} class="size-8 rounded-full p-0 disabled:opacity-100 {chat.canSend ? "" : "bg-muted text-muted-foreground"}" aria-label={chat.asking ? "Waiting for the answer" : "Send"} title={!chat.chosen ? `${uses(app.used.ask)}` : chat.chosen.title} disabled={!chat.canSend}>{#if chat.asking}<Spinner class="text-lg" />{:else}<ArrowUp class="size-4.5" />{/if}</Button>
        </div>
      </div>
    </form>
  </Sidebar.Footer>
</Sidebar.Root>
