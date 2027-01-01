<script>
  // Everything that is set once and rarely changed, one section at a time. What is used every day stays where it's used, and is never repeated here
  // parts: the sections the dashboard draws. unsaved: which of them have changes that aren't saved
  import { untrack } from "svelte"
  import { Dialog } from "bits-ui"
  import { Button } from "$lib/ui/button"
  import Check from "@lucide/svelte/icons/check"
  import About from "./About.svelte"
  import Connect from "./Connect.svelte"
  import Provider from "./Provider.svelte"

  // one thing in each, in groups with a one-word heading. Help is last, apart from the settings, as Microsoft's guide says
  const GROUPS = {
    Profile: { wants: "Job preferences", cv: "Resume", blocked: "Blocked companies" },
    Sources: { adzuna: "Adzuna", mail: "Job alert emails", indeed: "Indeed" },
    General: { ai: "AI provider", gemini: "Gemini API key", engine: "Search engine" },
    Help: { guide: "Setup guide", privacy: "Privacy" },
  }
  const SECTIONS = Object.assign({}, ...Object.values(GROUPS))
  const KEYS = { ai: ["claude"], gemini: ["gemini"], adzuna: ["adzuna_id", "adzuna_key"], mail: ["mail_address", "mail_password"] } // what is typed in each
  let { section = $bindable(), status, api, copy, copied, error, done, parts, unsaved, close } = $props()
  let keys = $state({ claude: "", gemini: "", adzuna_id: "", adzuna_key: "", mail_address: "", mail_password: "" }) // only while they are typed
  let leaving = $state(false) // asked to close with unsaved changes
  const left = $derived(Object.keys(SECTIONS).filter((name) => unsaved[name] || KEYS[name]?.some((key) => keys[key].trim())))
  const leave = () => (left.length ? (leaving = true) : close())
  // the setup guide: it only shows what's done and opens the section to do it in, so nothing is in two places
  const keyStep = (name, saved, help) => {
    const test = status.tests?.[name]
    return saved || test ? { done: test?.result === "ok", help: !test ? "Saved, but not tested yet." : test.result === "ok" ? help : test.text } : { done: false, help }
  }
  const STEPS = $derived([
    { to: "ai", label: "Connect an AI provider", help: "", done: !!status.ais.find((a) => a.name === status.ai.name)?.ready },
    { to: "gemini", label: "Add a Gemini API key (optional)", ...keyStep("Gemini", status.gemini, "Free. Uses less of your plan.") },
    { to: "cv", label: "Add your resume", help: "", done: !!status.cv },
    { to: "wants", label: "Add your job preferences", help: "", done: !status.setup },
    { to: "adzuna", label: "Add an Adzuna key (optional)", ...keyStep("Adzuna", status.adzuna, "Free. Finds many more jobs.") },
    { to: "mail", label: "Connect job alert emails (optional)", ...keyStep("Gmail", status.mailbox, "Adds jobs from SEEK, LinkedIn and Indeed.") },
  ])
  async function save(fields) {
    await api("/setup/keys", "PUT", Object.fromEntries(fields.map((field) => [field, keys[field]])))
    await done()
  }
  let shown = $state(untrack(() => status.ai.name)) // the AI whose settings are open. It's only used once you press Use
  const picked = $derived(status.ais.find((a) => a.name === shown))
  let switching = $state(false)
  let wrong = $state("") // why it couldn't switch
  // the choice is saved in the database (events, "model"), not with the keys. Opening another AI here changes nothing until then
  async function use() {
    switching = true
    wrong = ""
    try {
      await api("/model", "PATCH", { name: picked.model })
      await done()
    } catch (e) {
      wrong = e.message
    }
    switching = false
  }
  async function flip() {
    wrong = ""
    try {
      await api("/indeed", "PATCH", { on: !status.indeed.on })
      await done()
    } catch (e) {
      wrong = e.message
    }
  }
  async function remove(name) {
    await api(`/setup/keys/${name}`, "DELETE")
    await done()
  }
  async function test(name) {
    await api("/setup/test", "POST", { name })
    await done()
  }
</script>

{#snippet item(name, label)}<button type="button" class="block w-full border-l-3 py-1 pr-3 pl-5 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset {section === name ? "border-primary bg-accent font-semibold" : "border-transparent text-foreground/80 hover:text-foreground"}" title="Show {label}" aria-current={section === name ? "true" : undefined} onclick={() => (section = name)}>{label}</button>{/snippet}

{#snippet careful()}<p class="text-xs text-muted-foreground">Testing too often can get you blocked.</p>{/snippet}

{#snippet guide()}
  <ol class="divide-y rounded-lg border">
    {#each STEPS as { to, label, help, done }, n}<li><button type="button" class="flex w-full items-start gap-3 px-3 py-2.5 text-left outline-none hover:text-link focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset" title="Open {SECTIONS[to]}" onclick={() => (section = to)}>
      <span class="flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold {done ? 'bg-success/15 text-success' : 'border text-muted-foreground'}">{#if done}<Check class="size-3.5" aria-label="Done" />{:else}{n + 1}{/if}</span>
      <span class="min-w-0"><span class="block font-medium">{label}</span>{#if help}<span class="block text-muted-foreground">{help}</span>{/if}</span>
    </button></li>{/each}
  </ol>
{/snippet}

<!-- check the code before changing a line here: each one has to be true -->
{#snippet privacy()}
  {@const ai = status.ai.name}
  <p><b>Stays on this computer:</b> your resume file, keys, jobs and letters.</p>
  <p><b>{ai} sees:</b> your resume (without your name, email or phone), job ads, preferences, feedback and messages. Referees' names are included. <a class="text-link underline" href={status.ais.find((a) => a.name === ai)?.privacy} target="_blank" rel="noopener noreferrer">{ai}'s privacy page</a></p>
  {#if ai === "Gemini"}<p class="text-warning">Google may use this, and people may read it, unless Enable Telemetry is off.</p>{/if}
  {#if status.gemini}<p><b>Your Gemini API key sees:</b> job ads only. Google may use them, and people may read them. <a class="text-link underline" href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener noreferrer">Google's terms</a></p>{/if}
  <p><b>Job sites see:</b> job titles and places. Never your resume.</p>
  <p><b>Employers see:</b> nothing.</p>
  <p><b>Who can open this app:</b> {status.shared ? "anyone on your home network" : "only this computer"}. No password.</p>
  <details class="text-muted-foreground"><summary class="cursor-pointer">More detail</summary>
    <ul class="mt-2 list-disc space-y-1 pl-5">
      <li>Your name is only removed from the top of your resume. LinkedIn lines go too.</li>
      <li>{ai} sees words you keep out of letters. With a message, it also sees your job lists, schedule and blocked companies.</li>
      {#if status.gemini}<li>Emails, phone numbers and your name are removed from ads sent to your Gemini key.</li>{/if}
      <li>{ai === "Gemini" ? "Indeed searches are off. They need Claude." : "Indeed gets a job title and places from Claude, if set up."}</li>
      <!-- status.mailbox: true once the app reads the alert emails itself, without AI -->
      <li>{status.mailbox ? "Alert emails are read without AI. Only job alerts and emails with emails attached are opened." : ai === "Gemini" ? "Alert emails aren't read until you connect Gmail." : "Claude reads your alert emails, if set up. It's told to open only SEEK and LinkedIn ones."}</li>
      <li>Adzuna sees your job titles and cities. Himalayas and Jobicy see your countries. Company sites see neither.</li>
      <li>Search for ad sends the job's title, company and place. Web searches also get a line of the ad.</li>
      <li>Each key only goes to its own service.</li>
      <li>Backups stay on this computer.</li>
      <li>Anyone who can open the app can change it.</li>
    </ul>
  </details>
{/snippet}

<Dialog.Root bind:open={() => true, (open) => open || leave()}>
  <Dialog.Portal>
    <Dialog.Overlay class="fixed inset-0 z-40 bg-black/60" />
    <Dialog.Content class="fixed top-1/2 left-1/2 z-50 flex h-[min(85dvh,38rem)] w-[calc(100%-2rem)] max-w-3xl -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-xl border bg-popover font-sans text-sm shadow-lg outline-none" onInteractOutside={(e) => e.target.closest?.("[data-sonner-toaster]") && e.preventDefault()}>
      <div class="flex items-center justify-between border-b px-4 py-2"><Dialog.Title class="text-base font-semibold">Settings</Dialog.Title><Button variant="ghost" size="sm" title="Close" aria-label="Close" onclick={leave}>✕</Button></div>
      {#if leaving && left.length}
        <div role="alert" class="flex flex-wrap items-center gap-2 border-b bg-warning/12 px-4 py-2"><span class="mr-auto">Not saved: {left.map((name) => SECTIONS[name]).join(", ")}</span>
          <Button variant="outline" size="sm" title="Close without saving" onclick={close}>Close anyway</Button>
          <Button size="sm" title="Back to your changes" onclick={() => ((leaving = false), left.includes(section) || (section = left[0]))}>Keep editing</Button></div>
      {/if}
      <div class="flex min-h-0 flex-1 max-sm:flex-col">
        <!-- only the open one has a background, the same as in the list of jobs. Pointing at another only brightens its text -->
        <nav aria-label="Settings sections" class="w-44 shrink-0 overflow-y-auto border-r max-sm:hidden">
          {#each Object.entries(GROUPS) as [group, sections]}
            <div class="border-t py-3 first:border-t-0"><h2 class="px-3 pb-1.5 text-xs text-muted-foreground">{group}</h2>
            {#each Object.entries(sections) as [name, label]}{@render item(name, label)}{/each}</div>
          {/each}
        </nav>
        <select class="mx-4 mt-3 h-9 shrink-0 rounded-lg border border-input bg-card px-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 sm:hidden" title="Choose a section" aria-label="Settings section" bind:value={section}>
          {#each Object.entries(GROUPS) as [group, sections], n}{#if n}<hr />{/if}<optgroup label={group}>{#each Object.entries(sections) as [name, label]}<option value={name}>{label}</option>{/each}</optgroup>{/each}
        </select>
        <div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
          <h2 class="font-semibold max-sm:hidden">{SECTIONS[section]}</h2>
          {#if section !== "privacy" && section !== "guide"}<About name={section} ai={status.ai.name} />{/if}
          {#if section === "privacy"}{@render privacy()}
          {:else if section === "guide"}{@render guide()}
          {:else if section === "ai"}
            <Provider bind:picked={shown} {status} {api} {done} bind:keys {copy} {copied} {save} {remove} />
            {#if wrong}<p role="alert" class="text-destructive">{wrong}</p>{/if}
            {#if shown !== status.ai.name}<div class="flex items-center justify-end gap-3"><p class="text-muted-foreground">The app uses {status.ai.name} now.</p><Button size="sm" title={picked.ready ? `${shown} runs the app from now on` : `Connect ${shown} first`} disabled={!picked.ready || switching} onclick={use}>Use {shown}</Button></div>{/if}
          {:else if section === "gemini"}
            <!-- laid out like Android Studio's: the key, then a link to get one. https://developer.android.com/studio/gemini/add-api-key -->
            <section class="space-y-2 rounded-lg border p-3"><Connect name="Gemini" saved={status.gemini} bind:keys {copy} {copied} {save} {test} {remove} removing="{status.ai.name} reads the ads instead, which uses more of your plan" result={status.tests?.Gemini} /></section>
          {:else if section === "adzuna"}
            <section class="space-y-2 rounded-lg border p-3"><Connect name="Adzuna" saved={status.adzuna} bind:keys {copy} {copied} {save} {test} {remove} removing="Stops searching Adzuna" result={status.tests?.Adzuna} /></section>
            {@render careful()}
          {:else if section === "mail"}
            <section class="space-y-2 rounded-lg border p-3"><Connect name="Gmail" account={status.mail_address} saved={status.mailbox || status.tests?.Gmail?.result === "refused"} bind:keys {copy} {copied} {save} {test} {remove} removing={status.claude_mail ? "Claude reads alert emails instead, using your plan" : "Stops reading alert emails"} result={status.tests?.Gmail} /></section>
            {@render careful()}
          {:else if section === "indeed"}
            <div class="flex items-center gap-3"><Button variant={status.indeed.on ? "default" : "outline"} size="sm" title={status.indeed.on ? "Turn off" : "Turn on"} aria-pressed={status.indeed.on} disabled={!status.indeed.can && !status.indeed.on} onclick={flip}>{status.indeed.on ? "On" : "Off"}</Button>
              <p class="text-muted-foreground">{status.indeed.can ? "Uses ~45k Claude tokens each search, every 2 days." : "Needs Claude, logged in to Indeed. See the README."}</p></div>
            {#if wrong}<p role="alert" class="text-destructive">{wrong}</p>{/if}
          {:else}{@render parts[section]()}{/if}
          {#if error}<p role="alert" class="text-destructive">{error}</p>{/if}
        </div>
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
