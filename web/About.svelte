<script>
  // What a setting is for, and where its data goes. Used by Settings and the first-time setup. Check the code before changing a line: each one has to be true
  // ai: the AI in use
  import Lock from "@lucide/svelte/icons/lock"
  let { name, ai } = $props()
  const TEXT = $derived({
    wants: ["", `${ai} sees this. Job sites only see job titles and places.`],
    cv: ["", `${ai} sees it without your name, email or phone.`],
    blocked: ["One company on each line.", `${ai} sees this when you message it.`],
    adzuna: ["Finds many more local jobs.", "Adzuna sees your job titles and cities."],
    mail: ["Adds jobs from SEEK, LinkedIn and Indeed alerts.", "Your app password only goes to Google."],
    indeed: ["Free Indeed alerts work in Job alert emails instead.", "Claude gives Indeed a job title and places."],
    engine: ["", "It sees the job's title, company and place, and maybe a line of the ad."],
    gemini: [`Reads job ads, so ${ai} is used less.`, "It only gets job ads, never your resume."],
    ai: ["", "It sees your resume, job preferences and messages."],
  }[name])
</script>

{#if TEXT[0]}<p>{TEXT[0]}</p>{/if}
<p class="mb-2 text-xs text-muted-foreground"><Lock class="mr-1 inline size-3" aria-hidden="true" />{TEXT[1]}</p>
