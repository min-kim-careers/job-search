<script>
  // Every window over the page, and the first-time setup
  import { Button } from "$lib/ui/button"
  import { Dialog } from "bits-ui"
  import Setup from "../settings/Setup.svelte"
  import SettingsWindow from "../settings/Settings.svelte"
  import { diff, moved } from "./diff.js"
  import Spinner from "../shared/Spinner.svelte"
  import WantsBox from "../settings/WantsBox.svelte"
  import { muted, uses } from "../state/text.js"
  import { app, api, copy, run } from "../state/app.svelte.js"
  import { panel, DOCS, download, isCopy, runHere, unsure } from "../state/panel.svelte.js"
  import { prefs, ENGINES, clearCv, done, pickCv, saveBlocked, saveCv, saveWants } from "../state/prefs.svelte.js"
  import { ai, busy, copyAlert, takenOut } from "../shared/parts.svelte"
</script>

{#snippet addBody()}
  <p>On the job's page, press Ctrl+A, Ctrl+C, then paste here.</p>
  <p class={muted}>SEEK and LinkedIn search results work too.</p>
  {#if isCopy(panel.pasted)}{@render copyAlert()}{/if}
  {@render takenOut(false)}
  <textarea maxlength="30000" aria-label="The job's page" placeholder="Paste the whole page" bind:value={panel.pasted} bind:this={panel.pasteBox} {@attach (box) => void setTimeout(() => box.focus(), 50)}
    class="h-72 w-full resize-none rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
  <div class="flex justify-end"><Button title="Matches it too. {uses(app.used.check && app.used.check + (app.used.details ?? 0))}" disabled={!panel.pasted.trim() || app.status.running} onclick={() => run("Add a job", "/jobs", { text: panel.pasted.trim() })}>{@render ai()}Add job</Button></div>
{/snippet}

{#snippet uncopiedBody()}
  <p>Your browser blocked copying. Copy this yourself.</p>
  <textarea readonly aria-label="Text to copy" value={app.uncopied} {@attach (box) => void setTimeout(() => (box.focus(), box.select()), 50)}
    class="h-72 w-full resize-none rounded-lg border border-input bg-background px-3 py-2 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"></textarea>
{/snippet}

{#snippet dialog(title, close, body, wide = false)}
  <Dialog.Root open onOpenChange={(open) => !open && close()}>
    <Dialog.Portal>
      <Dialog.Overlay class="fixed inset-0 z-40 bg-black/60" />
      <Dialog.Content class="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] {wide ? "max-w-2xl" : "max-w-md"} -translate-x-1/2 -translate-y-1/2 space-y-3 overflow-auto rounded-xl border bg-popover p-4 font-sans text-sm shadow-lg outline-none">
        <div class="flex items-center justify-between"><Dialog.Title class="text-base font-semibold">{title}</Dialog.Title><Button variant="ghost" size="sm" title="Close" aria-label="Close" onclick={close}>✕</Button></div>
        {@render body()}
        {#if app.error}<p role="alert" class="text-destructive">{app.error}</p>{/if}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
{/snippet}

{#snippet cvAskBody()}
  <p>{prefs.cvAsk}</p>
  <div class="flex flex-wrap justify-end gap-2">
    <Button variant="outline" size="sm" title="Your saved resume stays" onclick={() => (prefs.cvAsk = "")}>Cancel</Button>
    <Button variant="outline" size="sm" title="For a small edit: they still count" disabled={app.status.running} onclick={() => saveCv(true)}>Keep scores</Button>
    <Button size="sm" title="Replaces it and marks them old" disabled={app.status.running} onclick={() => saveCv(false)}>Replace</Button>
  </div>
{/snippet}

{#snippet cvBody()}
  <input type="file" accept=".docx,.pdf" class="hidden" bind:this={prefs.picker} onchange={(e) => (e.target.files[0] && pickCv(e.target.files[0]), (e.target.value = ""))} />
  {#if app.status.cv && !prefs.replacing}
    <p role="status" class="flex flex-wrap items-baseline gap-x-2"><span class="text-base font-semibold text-success">✓ Your resume is saved</span><span class="text-xs {muted}">{prefs.cvAdded}</span></p>
    {#if prefs.cvSaved}<!-- svelte-ignore a11y_no_noninteractive_tabindex (so the arrow keys can scroll it) -->
      <div role="region" tabindex="0" aria-label="Your saved resume" class="h-80 min-h-24 flex-1 overflow-auto rounded-lg border bg-muted/40 px-3 py-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"><p class="mb-2 text-xs {muted}">What AI sees</p><p class="break-words whitespace-pre-wrap">{prefs.cvSaved}</p></div>{/if}
    <div class="flex justify-end"><Button variant="outline" size="sm" title="Keeps the old one until you save" disabled={app.status.running} onclick={() => (prefs.replacing = true)}>Replace resume</Button></div>
  {:else}
    {#if app.status.cv}<p class="font-medium text-warning">Replaces your saved resume.</p>{/if}
    {#if prefs.pdf === "read"}<p role="status">Check nothing is missing. Your name should come first.</p>{/if}
    {#if prefs.cvFile}<p role="status" class="rounded-lg border px-3 py-2 break-words"><b>{prefs.cvFile.name}</b> is ready. Press Save to use it.</p>
    {:else}
      <!-- tall boxes: h-80, or in Settings all the height that is left, so the button under them is always in view -->
      <textarea maxlength="30000" aria-label="Your resume as text" placeholder="Paste your resume's text, or choose a file" bind:value={prefs.cvText}
        class="h-80 min-h-24 w-full flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>{/if}
    <!-- like "This is a minor edit" beside Publish on Wikipedia -->
    {#if app.status.cv}<label class="flex cursor-pointer items-center justify-end gap-2" title="They won't be marked Old resume"><input type="checkbox" class="size-4 accent-primary" bind:checked={prefs.smallEdit} />Small edit, keep my match scores</label>{/if}
    <div class="flex flex-wrap items-center justify-end gap-2"><span class="text-xs {muted}">Use a Word file to keep the layout.</span>
      <Button variant="outline" size="sm" title="Use a file instead of pasting" disabled={app.status.running || prefs.pdf === "reading"} onclick={() => prefs.picker.click()}>{#if prefs.pdf === "reading"}<Spinner plain />{/if}{prefs.pdf === "reading" ? "Reading it…" : "Choose Word or PDF"}</Button>
      {#if app.status.cv || prefs.cvFile}<Button variant="ghost" size="sm" title={app.status.cv ? "Keep the saved one" : "Don't use this file"} onclick={clearCv}>Cancel</Button>{/if}
      <Button size="sm" title="Use this as your resume" disabled={app.status.running || !(prefs.cvFile || prefs.cvText.trim())} onclick={() => saveCv()}>Save</Button>
    </div>
  {/if}
{/snippet}

{#snippet savedMark(changed)}<span role="status" class="mr-auto {changed ? "text-warning" : "text-success"}">{changed ? "Not saved yet" : "✓ Saved"}</span>{/snippet}

{#snippet wantsBody()}
  <WantsBox bind:value={prefs.about} {copy} copied={app.copied} />
  {#if prefs.wants.left_out && prefs.about === prefs.wants.text}<div role="status" class="rounded-lg border p-3"><p class="font-medium">The app understood this</p>
    <p class={muted}>Searches for: {prefs.wants.titles.join(", ") || "junior developer jobs"}</p>
    <p class={muted}>In: {[...prefs.wants.city, ...(prefs.wants.elsewhere ? [`the rest of ${prefs.wants.elsewhere}`] : []), "remote"].join(", ")}</p>
    {#each prefs.wants.order.filter((key) => prefs.wants[key].length > 1) as key, n}<p class={muted}>{n ? "Then" : "First"}: {prefs.wants[key].join(", then ")}</p>{/each}
    {#if prefs.wants.left_out?.length}<p class="text-warning">Not used: {prefs.wants.left_out.join(", ")}. Limit: 8 job titles, 4 cities.</p>{/if}
  </div>{/if}
  <div class="flex items-center justify-end gap-2">{#if prefs.reading}<span role="status" class="mr-auto {muted}"><Spinner class="mr-1.5" />AI is reading it…</span>{:else}{@render savedMark(prefs.about.trim() !== prefs.wants.text.trim())}{/if}
    <Button size="sm" title="Updates your searches and list. {uses(app.used.wants)}" disabled={prefs.reading || prefs.about.trim() === prefs.wants.text || prefs.about.trim().length < 10} onclick={saveWants}>{@render ai()}Save</Button></div>
{/snippet}

{#snippet blockedBody()}
  <textarea aria-label="Blocked companies" bind:value={prefs.blocked}
    class="h-80 min-h-24 w-full flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-base leading-relaxed outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
  <div class="flex items-center justify-end gap-2">{#if prefs.blocked.trim() || prefs.blocked !== prefs.blockedNow}{@render savedMark(prefs.blocked !== prefs.blockedNow)}{/if}<Button size="sm" title="Hides their jobs. No AI" disabled={prefs.blocked === prefs.blockedNow} onclick={saveBlocked}>Save</Button></div>
{/snippet}

<!-- one row, as in Chrome's settings: the label on the left and the menu on the right -->
{#snippet engineBody()}
  <label class="flex items-center justify-between gap-3 rounded-lg border p-3"><span class="min-w-0 font-medium">Search for ad uses</span>
    <select class="field-sizing-content h-8 shrink-0 rounded-lg border border-input bg-card px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" title="Where to look for full ads" value={prefs.engine} onchange={(e) => (localStorage.engine = prefs.engine = e.target.value)}>
      {#each Object.keys(ENGINES) as name}<option>{name}</option>{/each}
    </select></label>
{/snippet}

{#snippet docBody()}
  {@const again = panel.news?.id === panel.job.id && panel.news.path === DOCS[panel.doc].path ? panel.news : null}
  {#if again && !again.running}
    <p role="status" class="rounded-lg border p-3 {again.failed ? "text-destructive" : "text-success"}">{again.failed ? `${again.failed}. The old ${panel.doc === "answers" ? "ones are" : "one is"} still here.`.replace("..", ".") : "Done"}</p>
  {/if}
  {@const isOld = panel.doc === "cv" ? panel.redo.cv : panel.redo.letter}
  {#if isOld && !again?.running}<p class="text-warning">Made with your old resume. {panel.doc === "cv" ? "Write it again to download it." : "Write again to use your new one."}</p>
  {:else if panel.doc === "cv" && panel.job.old?.cv && !again?.running}<p class={muted}>This used your old resume, so it can't be downloaded now.</p>{/if}
  <div class="space-y-3 {again?.running ? "opacity-50" : ""}">
  {#if panel.doc === "letter"}
    <!-- like the page it becomes -->
    <div class="space-y-3 rounded-md bg-white px-5 py-4 text-[15px] leading-relaxed text-neutral-900">{#each panel.job.message.split(/\n+/) as text}<p>{text}</p>{/each}</div>
  {:else if panel.doc === "cv"}
    {@const real = panel.job.cv.changes.filter((c) => !moved(c))}
    {@const order = panel.job.cv.changes.filter(moved)}
    {#if real.length}
      <p class={muted}>Check these are true. <span class="rounded bg-success/20 px-1 text-foreground">New words</span> <s>Old words</s></p>
      <ul class="divide-y rounded-lg border">{#each real as c}<li class="px-3 py-2 leading-relaxed">{#each diff(c.was, c.now) as part}{#if part.kind === "new"}<span class="rounded bg-success/20 px-0.5">{part.text}</span>{:else if part.kind === "gone"}<s class={muted}>{part.text}</s>{:else}{part.text}{/if}{" "}{/each}</li>{/each}</ul>
    {:else}<p>No wording was changed.</p>{/if}
    {#if order.length}
      <details class={muted}><summary class="cursor-pointer">{order.length} line{order.length === 1 ? " has" : "s have"} the same words in a new order</summary>
        <ul class="mt-2 list-disc space-y-1 pl-5">{#each order as c}<li>{c.now}</li>{/each}</ul></details>
    {/if}
  {:else}
    <ul class="divide-y rounded-lg border">
      {#each [...panel.job.pack.answers].sort((a, b) => unsure(b) - unsure(a)) as a (a.question)}
        <li class="flex items-start gap-2 px-3 py-2"><div class="min-w-0 flex-1"><p class={muted}>{a.question}</p><p>{a.answer}</p>{#if unsure(a)}<p class="text-warning">{a.note ?? "Guess"}. Check this</p>{/if}</div>
          <Button variant="outline" size="sm" aria-label="Copy the answer to: {a.question}" title="Copy this answer" onclick={() => copy(a.question, a.answer)}>{app.copied === a.question ? "Copied ✓" : "Copy"}</Button></li>
      {/each}
    </ul>
  {/if}
  </div>
  <div class="flex flex-wrap items-center justify-end gap-2">
    <Button variant={isOld ? "outline" : "ghost"} size="sm" class="mr-auto {again?.running ? "disabled:opacity-100" : ""}" title="{panel.doc === "cv" ? "Replaces this version" : "Replaces this letter and its form answers"}. {uses(app.used[DOCS[panel.doc].path])}" disabled={panel.cantWrite} onclick={() => runHere(DOCS[panel.doc].path)}>{#if again?.running}{@render busy("Writing…")}{:else}{@render ai()}Write again{/if}</Button>
    {#if panel.doc === "letter"}<Button variant="outline" size="sm" title="Copy this letter" onclick={() => copy("Cover letter", panel.job.message)}>{app.copied === "Cover letter" ? "Copied ✓" : "Copy"}</Button>{/if}
    {#if panel.doc !== "answers" && app.status.cv && !(panel.doc === "cv" && panel.job.old?.cv)}
      <Button variant="outline" size="sm" title="Opens in a new tab" href="/api/jobs/{panel.job.id}/{panel.doc}.pdf?view=1" target="_blank" rel="noopener">Open PDF</Button>
      <Button size="sm" title="A Word file you can edit" disabled={panel.saving} onclick={() => download(panel.doc)}>{#if panel.saving}<Spinner plain />{/if}{panel.saving ? "Making it…" : "Download Word"}</Button>
    {/if}
  </div>
{/snippet}

{#if panel.doc && panel.job}{@render dialog(DOCS[panel.doc].name, () => (panel.doc = ""), docBody, true)}{/if}
{#if prefs.settings}<SettingsWindow bind:section={prefs.section} status={app.status} {api} {copy} copied={app.copied} error={app.error} {done} parts={{ wants: wantsBody, cv: cvBody, blocked: blockedBody, engine: engineBody }}
  unsaved={{ wants: prefs.about.trim() !== prefs.wants.text.trim() && !prefs.reading, cv: !!(prefs.cvText.trim() || prefs.cvFile), blocked: prefs.blocked !== prefs.blockedNow }} close={() => ((prefs.settings = false), (app.error = ""))} />{/if}
{#if panel.adding}{@render dialog("Add a job", () => (panel.adding = false), addBody, true)}{/if}
{#if app.uncopied}{@render dialog("Copy this yourself", () => (app.uncopied = ""), uncopiedBody, true)}{/if}
{#if app.status.setup}<Setup status={app.status} {api} {copy} copied={app.copied} error={app.error} cv={cvBody} {done} />{/if}
<!-- after Settings and the setup, so it's on top of them -->
{#if prefs.cvAsk}{@render dialog("Replace your resume?", () => (prefs.cvAsk = ""), cvAskBody)}{/if}
