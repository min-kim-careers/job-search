<script>
  // Every pop-up. Laid out like Jira's: https://atlassian.design/components/flag. A finished match has its score where the others have an icon
  import CircleAlert from "@lucide/svelte/icons/circle-alert"
  import X from "@lucide/svelte/icons/x"

  // score: { text, look, more }. open: what the Open link does. closeToast comes from svelte-sonner
  let { title, text = "", note = "", score = null, warning = false, open = null, closeToast } = $props()
</script>

<div class="flex w-(--width) items-start gap-3 rounded-lg border bg-popover p-4 font-sans text-sm text-popover-foreground shadow-lg max-[600px]:w-full">
  {#if !score}<CircleAlert class="mt-0.5 size-4 shrink-0 {warning ? "text-warning" : "text-destructive"}" aria-hidden="true" />{/if}
  <div class="min-w-0 flex-1">
    {#if score}<p class="mb-2 flex items-center gap-2"><span class="inline-flex h-7 items-center rounded-md px-2.5 text-sm font-semibold whitespace-nowrap {score.look}">{score.text}</span>{#if score.more}<span class="text-muted-foreground">{score.more}</span>{/if}</p>{/if}
    <p class="line-clamp-2 font-medium wrap-anywhere">{title}</p>
    {#if text}<p class="text-muted-foreground wrap-anywhere {score ? "truncate" : ""}">{text}</p>{/if}
    {#if note}<p class="mt-1">{note}</p>{/if}
    {#if open}<button type="button" class="mt-2 cursor-pointer font-medium text-link hover:underline" onclick={() => (open(), closeToast())}>Open</button>{/if}
  </div>
  <button type="button" class="-mt-1 -mr-1 shrink-0 cursor-pointer rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground" aria-label="Close" onclick={() => closeToast()}><X class="size-4" /></button>
</div>
