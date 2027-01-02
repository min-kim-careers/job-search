<script>
  // One AI and how to connect it, in Settings and the first-time setup. Whichever is picked runs the app. The free Gemini key is apart from this, and helps either one
  // Laid out like Cline's: pick the API Provider, then sign in. https://docs.cline.bot/provider-config/openai-codex
  import { Button } from "$lib/ui/button"
  import Spinner from "../shared/Spinner.svelte"
  import Connect from "./Connect.svelte"
  let { picked = $bindable(), status, api, done, keys = $bindable(), copy, copied, save, remove } = $props()
  const RUN = "docker compose -f compose.dev.yml exec gemini "
  const SIGN_IN = RUN + "python /box/box.py login"
  const muted = "text-muted-foreground"
  const ai = $derived(status.ais.find((a) => a.name === picked))
  let busy = $state("")
  let problem = $state("")
  async function act(name, method) {
    busy = name
    problem = ""
    try {
      await api("/setup/google", method)
      await done()
    } catch (e) {
      problem = e.message
    }
    busy = ""
  }
</script>

{#snippet command(name, text)}
  <div class="flex items-center gap-2"><code class="min-w-0 flex-1 rounded-md bg-muted px-2 py-1.5 text-xs break-words">{text}</code>
    <Button variant="outline" size="sm" title="Copy, to run in a terminal" onclick={() => copy(name, text)}>{copied === name ? "Copied ✓" : "Copy"}</Button></div>
{/snippet}

<div class="space-y-1"><label class="font-medium" for="ai-provider">AI provider</label>
  <select id="ai-provider" class="block h-9 w-full rounded-md border bg-card px-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50" title="The AI that runs the app" bind:value={picked}>
    {#each status.ais as { name } (name)}<option value={name}>{name}</option>{/each}
  </select></div>

{#if picked === "Gemini"}
  <section class="space-y-2 rounded-lg border p-3"><h3 class="font-medium">Sign in with Google</h3>
    {#if status.google}
      <div class="flex flex-wrap items-center justify-end gap-2">
        <div class="min-w-48 flex-1"><p class="text-success">✓ Signed in{status.google_account ? `: ${status.google_account}` : ""}</p><p class="text-xs {muted}">Uses {status.google}</p></div>
        <Button variant="outline" size="sm" title="Finds your plan's best model. Uses a little of it" disabled={!!busy} onclick={() => act("check", "POST")}>{#if busy === "check"}<Spinner plain />{/if}{busy === "check" ? "Checking…" : "Check again"}</Button>
        <Button variant="outline" size="sm" title="Removes the login from this app" disabled={!!busy} onclick={() => act("out", "DELETE")}>Sign out</Button>
      </div>
    {:else}
      <p class={muted}>Google AI Pro gets the best model. Free accounts work too.</p>
      <ol class="list-decimal space-y-2 pl-5 {muted}">
        <li>Run this in the app's folder.{@render command("google", SIGN_IN)}</li>
        <li>Open the link, sign in, and paste the code back.</li>
      </ol>
    {/if}
    {#if problem}<p role="alert" class="text-destructive">{problem}</p>{/if}
    <p class="text-warning">Google may use your data, and people may read it. To stop that, run this, type /config and turn off Enable Telemetry.</p>
    {@render command("telemetry", RUN + "agy")}
    <p class="text-warning">Google's <a class="text-link underline" href="https://antigravity.google/docs/faq" target="_blank" rel="noopener noreferrer">rules</a> are unclear, so Google could block your Antigravity access.</p>
  </section>
  <p class={muted}>Indeed's search only works with Claude.{status.mailbox ? "" : " Alert emails need Gmail connected."}</p>
{:else}
  <section class="space-y-2 rounded-lg border p-3"><h3 class="font-medium">Your Claude plan</h3><Connect name="Claude" saved={ai.ready} installed={ai.installed} bind:keys {copy} {copied} {save} {remove} removing={status.ai.name === "Claude" ? "Stops matching and writing until you reconnect" : "Removes the login from this app"} /></section>
{/if}
