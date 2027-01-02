<script module>
  // Small pieces of the page that more than one file draws
  import { Button } from "$lib/ui/button"
  import Spinner from "./Spinner.svelte"
  import Sparkles from "@lucide/svelte/icons/sparkles"
  import TriangleAlert from "@lucide/svelte/icons/triangle-alert"
  import { DASHED, OUTLINE, VERDICTS, estimate, muted } from "../state/text.js"
  import { app, api, attempt, showTip } from "../state/app.svelte.js"
  import { panel, addListed } from "../state/panel.svelte.js"

  export { ai, busy, copyAlert, guess, stop, takenOut }
</script>

<!-- inside a button while its work runs: a spinner for its icon, as in GitHub's loading button -->
{#snippet busy(text)}<Spinner plain /><span role="status">{text}</span>{/snippet}

<!-- title="" keeps the browser's own tooltip away -->
{#snippet guess(j, tag)}
  {@const { rank, verdict } = j.rough ?? j}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <span class="{tag} {DASHED} {OUTLINE[verdict]}" title="" data-estimate onpointerenter={(e) => e.pointerType === "mouse" && showTip(e.currentTarget, estimate(j))} onpointerleave={() => (app.tip = null)}>{rank}% match?<span class="sr-only">, {VERDICTS[verdict][0].toLowerCase()}. {estimate(j)}</span></span>
{/snippet}

{#snippet ai()}<Sparkles class="size-3.5" aria-hidden="true" />{/snippet}

{#snippet stop(size = "sm")}<Button variant="destructive" {size} title="What's done so far is kept" disabled={app.status.stop} onclick={() => attempt(() => api("/stop", "POST", undefined, "Stop"))}>{app.status.stop ? "Stopping…" : "Stop"}</Button>{/snippet}

<!-- shadcn-svelte's Alert, in the app's warning colour: https://www.shadcn-svelte.com/docs/components/alert -->
{#snippet copyAlert()}
  <div role="alert" class="grid w-full grid-cols-[1rem_1fr] items-start gap-x-3 rounded-lg border border-warning/50 bg-card px-4 py-3 text-sm text-warning"><TriangleAlert class="size-4 translate-y-0.5" aria-hidden="true" /><p>{app.status.copy_site?.text}</p></div>
{/snippet}

{#snippet takenOut(inJob)}
  {#if panel.cut?.inJob === inJob}
    {#if panel.cut.wrong && !panel.cut.copied}<p class="text-warning">The job's title isn't here. Wrong page?</p>{/if}
    {#if panel.cut.count > 50}<p class="flex flex-wrap items-center gap-x-2 {muted}">Took out {panel.cut.count.toLocaleString()} characters that weren't the ad.
      <Button variant="ghost" size="sm" title="Bring back everything you pasted" onclick={() => (inJob ? (panel.written = panel.cut.raw) : (panel.pasted = panel.cut.raw), (panel.cut = null))}>Put them back</Button></p>{/if}
    {#if panel.cut.listed}<p class="mb-2 flex flex-wrap items-center gap-2">{panel.cut.listed} jobs are listed on this page.
      <Button size="sm" title="Adds their titles, without the ads" disabled={app.status.running} onclick={() => addListed(panel.cut.html)}>Add {panel.cut.listed === 2 ? "both" : `all ${panel.cut.listed}`}</Button></p>{/if}
  {/if}
{/snippet}
