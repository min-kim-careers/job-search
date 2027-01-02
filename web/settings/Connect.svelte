<script>
  // One thing that has to be connected: Claude, Gemini, Adzuna or Gmail. Used by Settings and the first-time setup
  // keys: what is typed. save: saves these keys on their own. Without it, the first-time setup saves them with the rest
  // remove: forgets the saved key, and removing says what that means. Only in Settings
  // account: the saved address, to show
  // test: tests the saved keys again. result: how the last test went, { result, text, at }. For all but Claude
  import { Button } from "$lib/ui/button"
  import Spinner from "../shared/Spinner.svelte"
  import { Input } from "$lib/ui/input"
  let { name, saved, installed = true, keys = $bindable(), copy, copied, save, test, remove, removing, result, account } = $props()
  const COMMAND = "docker compose -f compose.dev.yml exec api python onboarding.py"
  const FIELDS = { Claude: { claude: "Claude token" }, Gemini: { gemini: "Gemini API key" }, Adzuna: { adzuna_id: "Adzuna app ID", adzuna_key: "Adzuna app key" }, Gmail: { mail_address: "Gmail address", mail_password: "App password (16 letters)" } }
  const fields = $derived(Object.keys(FIELDS[name] ?? {}))
  const muted = "text-muted-foreground"
  let replacing = $state(false)
  let busy = $state(false)
  let problem = $state("")

  function stop() {
    for (const field of fields) keys[field] = ""
    replacing = false
    problem = ""
  }
  async function send() {
    busy = true
    problem = ""
    try {
      await save(fields)
      stop()
    } catch (e) {
      problem = e.message
    }
    busy = false
  }
  async function again() {
    busy = true
    problem = ""
    try {
      await test(name)
    } catch (e) {
      problem = e.message
    }
    busy = false
  }
  async function drop() {
    busy = true
    problem = ""
    try {
      await remove(name)
    } catch (e) {
      problem = e.message
    }
    busy = false
  }
  const COLOURS = { ok: "text-success", part: "text-warning", untested: "text-warning", refused: "text-destructive" }
  const when = (at) => new Date(at * 1000).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })
</script>

{#if saved && !replacing && test}
  <div class="flex flex-wrap items-start justify-end gap-2">
    <div class="min-w-56 flex-1">
      <!-- one line at a time: testing, why it couldn't be tested, or how the last test went -->
      {#if account}<p class="font-medium break-all">{result?.result === "refused" ? "Not connected" : "Connected"}: {account}</p>{/if}
      {#if busy}<p role="status" class={muted}><Spinner class="mr-1.5" />Testing…</p>
      {:else if problem}<p role="alert" class="text-destructive">{problem}</p>
      {:else}<p role="status" class={COLOURS[result?.result] ?? "text-warning"}>{#if result}{result.result === "ok" ? "✓ " : result.result === "untested" ? "Saved, but not tested. " : ""}{result.text}{:else}Saved, but not tested yet{/if}</p>
        {#if result}<p class="text-xs {muted}">Last test: {when(result.at)}</p>{/if}{/if}
    </div>
    <Button variant="outline" size="sm" title={name === "Gmail" ? "One read-only login. No AI" : `One small request to ${name === "Gemini" ? "Google. Uses no tokens" : "Adzuna"}`} disabled={busy} onclick={again}>{result ? "Test again" : "Test"}</Button>
    <Button variant="outline" size="sm" title="Keeps the old one until you save" disabled={busy} onclick={() => ((replacing = true), (problem = ""))}>Replace</Button>
    {#if remove}<Button variant="outline" size="sm" title={removing} disabled={busy} onclick={drop}>Remove</Button>{/if}
  </div>
{:else if saved && !replacing}
  <div class="flex items-center gap-2"><p class="flex-1 text-success">{name === "Gemini" ? "Connected" : "Saved"} ✓</p>
    {#if fields.length}<Button variant="outline" size="sm" title="Keeps the old one until you save" onclick={() => (replacing = true)}>Replace</Button>{/if}
    {#if remove}<Button variant="outline" size="sm" title={removing} disabled={busy} onclick={drop}>Remove</Button>{/if}</div>
  {#if problem}<p role="alert" class="text-destructive">{problem}</p>{/if}
{:else if !installed}
  <p>Not ready yet</p>
{:else}
  {#if name === "Adzuna"}
    <ol class="list-decimal space-y-1 pl-5 {muted}">
      <li><a class="text-link underline" href="https://developer.adzuna.com/signup" target="_blank" rel="noopener noreferrer">Register with Adzuna</a>. It's free.</li>
      <li>Copy the app ID and key.</li>
      <li>Paste them here.</li>
    </ol>
  {:else if name === "Gemini"}
    <ol class="list-decimal space-y-1 pl-5 {muted}">
      <li><a class="text-link underline" href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Get a free Gemini API key</a> and keep billing off, or it can cost money.</li>
      <li>Paste it here.</li>
    </ol>
  {:else if name === "Gmail"}
    <p class={muted}>Use a mailbox just for job alerts, as this opens all of it.</p>
    <ol class="list-decimal space-y-1 pl-5 {muted}">
      <li>Turn on 2-Step Verification.</li>
      <li><a class="text-link underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer">Make an app password</a> and paste it here.</li>
      <li>Send your job alerts to that address.</li>
    </ol>
  {:else}
    <p class={muted}>Run this in the app's folder, sign in, then paste the token here. Needs Claude Pro or Max.</p>
    <div class="flex items-center gap-2"><code class="min-w-0 flex-1 rounded-md bg-muted px-2 py-1.5 text-xs break-words">{COMMAND}</code>
      <Button variant="outline" size="sm" title="Copy, to run in a terminal" onclick={() => copy(name, COMMAND)}>{copied === name ? "Copied ✓" : "Copy"}</Button></div>
  {/if}
  <div class="grid gap-2 {fields.length > 1 ? 'sm:grid-cols-2' : ''}">
    {#each fields as field}<Input type={field === "mail_address" ? "email" : "password"} autocomplete="off" aria-label={FIELDS[name][field]} placeholder={field === "claude" ? "sk-ant-oat…" : FIELDS[name][field]} bind:value={keys[field]} />{/each}
  </div>
  {#if problem}<p role="alert" class="text-destructive">{problem}</p>{/if}
  {#if replacing || (save && fields.length)}
    <div class="flex justify-end gap-2">
      {#if replacing}<Button variant="ghost" size="sm" title="Keep the saved one" disabled={busy} onclick={stop}>Cancel</Button>{/if}
      {#if save}<Button size="sm" title={test ? "Tests it, then saves it" : "Save it"} disabled={busy || fields.some((field) => !keys[field].trim())} onclick={send}>{#if busy && test}<Spinner plain />{/if}{busy && test ? "Testing…" : "Save"}</Button>{/if}
    </div>
  {/if}
{/if}
{#if name === "Gemini"}<p class="text-warning">Google may use the ads, and people may read them.</p>{/if}
