<script>
  // Every pop-up. Laid out like Jira's: https://atlassian.design/components/flag, and stacked by Sonner. A finished match has its score where the others have an icon
  import CircleCheck from "@lucide/svelte/icons/circle-check"
  import OctagonX from "@lucide/svelte/icons/octagon-x"
  import TriangleAlert from "@lucide/svelte/icons/triangle-alert"
  import X from "@lucide/svelte/icons/x"

  const KINDS = { done: [CircleCheck, "text-success"], warning: [TriangleAlert, "text-warning"], error: [OctagonX, "text-destructive"] }
  // score: { text, look, more }. action: { label, title, run(event, close) }, its button. closeToast comes from svelte-sonner
  let { kind = "error", title, text = "", note = "", score = null, action = null, closeToast } = $props()
  const [Icon, colour] = $derived(KINDS[kind])
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="notice flex h-full w-(--width) items-start gap-3 rounded-lg border bg-popover p-4 font-sans text-sm text-popover-foreground shadow-lg max-[600px]:w-full" onkeydown={(e) => e.key === "Escape" && closeToast()}>
  {#if !score}<Icon class="mt-0.5 size-4 shrink-0 {colour}" aria-hidden="true" />{/if}
  <div class="min-w-0 flex-1">
    {#if score}<p class="mb-2 flex items-center gap-2"><span class="inline-flex h-7 items-center rounded-md px-2.5 text-sm font-semibold whitespace-nowrap {score.look}">{score.text}</span>{#if score.more}<span class="text-muted-foreground">{score.more}</span>{/if}</p>{/if}
    <p class="line-clamp-2 font-medium wrap-anywhere">{title}</p>
    {#if text}<p class="text-muted-foreground wrap-anywhere {score || kind === "done" ? "truncate" : ""}">{text}</p>{/if}
    {#if note}<p class="mt-1">{note}</p>{/if}
    {#if action}<button type="button" class="mt-2 cursor-pointer font-medium text-link hover:underline" title={action.title} onclick={(e) => action.run(e, closeToast)}>{action.label}</button>{/if}
  </div>
  <button type="button" class="-mt-1 -mr-1 shrink-0 cursor-pointer rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground" title="Close" aria-label="Close" onclick={() => closeToast()}><X class="size-4" /></button>
</div>

<style>
  /* Sonner makes the toasts behind as tall as the front one, and hides what is in them, but only for its own design. This does the same for ours,
     or a tall one would stick out behind a short one */
  .notice > :global(*) {
    transition: opacity 400ms;
  }
  :global([data-sonner-toast][data-expanded="false"][data-front="false"]) > .notice {
    overflow: hidden;
  }
  :global([data-sonner-toast][data-expanded="false"][data-front="false"]) > .notice > :global(*) {
    opacity: 0;
    pointer-events: none;
  }
</style>
