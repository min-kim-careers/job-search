<script>
  // The first-time setup, over the whole page until there is a profile. After that, Settings changes the same things. cv: the part that adds a resume, from the dashboard
  import { Button } from "$lib/ui/button"
  import Spinner from "../shared/Spinner.svelte"
  import { untrack } from "svelte"
  import Sparkles from "@lucide/svelte/icons/sparkles"
  import About from "./About.svelte"
  import Connect from "./Connect.svelte"
  import Provider from "./Provider.svelte"
  import WantsBox from "./WantsBox.svelte"

  let { status, api, copy, copied, cv, error, done } = $props()
  const muted = "text-muted-foreground"
  let keys = $state({ claude: "", adzuna_id: "", adzuna_key: "", gemini: "" }) // only while they are typed
  let picked = $state(untrack(() => status.ai.name)) // the AI to use
  const ai = $derived(status.ais.find((a) => a.name === picked))
  let want = $state("")
  let profile = $state(null) // the AI's draft, for you to fix. null = not written yet
  let busy = $state("")
  let problem = $state("")

  async function attempt(name, work) {
    busy = name
    problem = ""
    try {
      if (Object.values(keys).some((key) => key.trim())) {
        await api("/setup/keys", "PUT", keys)
        keys = { claude: "", adzuna_id: "", adzuna_key: "", gemini: "" }
        await done()
      }
      await work()
    } catch (e) {
      problem = e.message
    }
    busy = ""
  }
  const draft = () => attempt("draft", async () => {
    if (status.ai.name !== picked) await api("/model", "PATCH", { name: ai.model })
    profile = (await api("/setup/draft", "POST", { text: want }, "Write my profile")).profile
  })
  const save = () => attempt("save", async () => done(await api("/wants", "PATCH", { text: profile }, "Save and start")))
  async function saveKeys(fields) {
    await api("/setup/keys", "PUT", Object.fromEntries(fields.map((field) => [field, keys[field]])))
    await done()
  }
  async function test(name) {
    await api("/setup/test", "POST", { name })
    await done()
  }
  const missing = $derived(!ai.ready && !(picked === "Claude" && keys.claude.trim()) ? `Connect ${picked} first` : !status.cv ? "Add your resume first" : want.trim().length < 10 ? "Add your job preferences first" : "")
</script>

{#snippet step(title, body, name)}
  <section class="space-y-2 rounded-xl border bg-card p-4"><h2 class="text-base font-semibold">{title}</h2>{#if name}<About {name} ai={picked} />{/if}{@render body()}</section>
{/snippet}

{#snippet connect()}<Provider bind:picked {status} {api} {done} bind:keys {copy} {copied} save={saveKeys} />{/snippet}

{#snippet wants()}<WantsBox bind:value={want} {copy} {copied} />{/snippet}

{#snippet gemini()}<Connect name="Gemini" saved={status.gemini} bind:keys {copy} {copied} save={saveKeys} {test} result={status.tests?.Gemini} />{/snippet}

{#snippet sources()}
  <Connect name="Adzuna" saved={status.adzuna} bind:keys {copy} {copied} save={saveKeys} {test} result={status.tests?.Adzuna} />
  <p class="text-xs text-muted-foreground">Testing too often can get you blocked.</p>
{/snippet}

{#snippet check()}
  <p class={muted}>{picked} wrote this. Fix anything wrong.</p>
  <textarea maxlength="10000" aria-label="Your profile" bind:value={profile}
    class="h-[55dvh] min-h-60 w-full resize-none rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
{/snippet}

<div class="fixed inset-0 z-30 overflow-auto bg-background font-sans text-sm">
  <main class="mx-auto max-w-2xl space-y-4 p-4 sm:py-8">
    <h1 class="font-name text-2xl font-bold">Set up Job Search Copilot</h1>
    {#if profile === null}
      <p class={muted}><Sparkles class="inline size-3.5" aria-hidden="true" /> uses your {ai.plan}.</p>
      {@render step("1. Choose your AI provider", connect, "ai")}
      {@render step("2. Gemini API key (optional)", gemini, "gemini")}
      {@render step("3. Add your resume", cv, "cv")}
      {@render step("4. Add your job preferences", wants, "wants")}
      {@render step("5. Adzuna (optional)", sources, "adzuna")}
    {:else}
      {@render step("Check your profile", check)}
    {/if}
    {#if problem || error}<p role="alert" class="sticky bottom-4 rounded-lg border border-destructive bg-card px-3 py-2 text-destructive">{problem || error}</p>{/if}
    <div class="flex items-center justify-end gap-2">
      {#if profile === null}
        {#if missing}<span class={muted}>{missing}</span>{/if}
        <Button title={missing || `${picked} writes it, then you check it. Uses your ${ai.plan}`} disabled={!!missing || !!busy} onclick={draft}>{#if busy}<Spinner plain />{:else}<Sparkles class="size-3.5" aria-hidden="true" />{/if}{busy ? "Writing it…" : "Write my profile"}</Button>
      {:else}
        <Button variant="ghost" title="Drops this draft" disabled={!!busy} onclick={() => (profile = null)}>Back</Button>
        <Button title="Uses your {ai.plan}" disabled={!!busy || profile.trim().length < 50} onclick={save}>{#if busy}<Spinner plain />{:else}<Sparkles class="size-3.5" aria-hidden="true" />{/if}{busy ? "Saving…" : "Save and start"}</Button>
      {/if}
    </div>
  </main>
</div>
