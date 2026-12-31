<script module>
  // Shown in the empty box, and put in it with one click. What it covers is what the app acts on: see rules.wants() and "Leave out" in judge.py
  const EXAMPLE = `- Junior web developer or IT support jobs. The kind of work matters most, then remote, then the city.
- Remote first, then hybrid in Perth, then Adelaide.
- I can work in Australia. At least A$70,000 a year, full time.
- One year of paid work with Python and React. Docker only in my own projects.
- Leave out: senior jobs, night shifts, sales on commission.`

  // For any chatbot, copied by the owner. The app sends it nowhere
  const PROMPT = `Help me write my job preferences. They're for a job search app, where an AI uses the text to search job sites and to judge each job ad.

Interview me first. Ask one short question at a time, wait for my answer, and ask no more than 10. Start by asking if I already have a text for you to improve, and skip whatever I've answered. Cover:
- the job titles to search for (up to 8), and my level
- the cities I'd work in (up to 4), and whether I prefer remote, hybrid or on-site
- which matters most: the kind of work, remote or on-site, or the city
- the countries where I can work
- the lowest pay I'd accept, the hours, and how much travel is fine
- what a job must have, and what rules one out
- my experience and main skills, and which I've used at work or only in my own projects

Don't ask for my name, contact details or employers' names, and leave them out of the text.

Then write the text in plain English: short lines that start with "- ", what I want most first, under 200 words. Use only what I told you. Put everything that rules a job out on one line that starts with "Leave out:". Reply with only the text, so I can paste it into the app.`
</script>

<script>
  // The one text box for what the owner wants, used by Job preferences and the first-time setup. Whoever shows it saves it: PATCH /api/wants with { text }
  import { Button } from "$lib/ui/button"
  let { value = $bindable(""), copy, copied } = $props()
</script>

<p class="text-muted-foreground">Jobs, places, lowest pay and skills, most important first. Use "Leave out:" for what you don't want.</p>
<div class="flex flex-wrap items-center gap-2">
  <Button variant="outline" size="sm" title="A chatbot writes this with you" onclick={() => copy("wants prompt", PROMPT)}>{copied === "wants prompt" ? "Copied ✓ Paste it in any chatbot" : "Copy a prompt for your AI"}</Button>
  {#if !value.trim()}<Button variant="ghost" size="sm" title="Fill the box, then change it" onclick={() => (value = EXAMPLE)}>Use the example</Button>{/if}
</div>
<textarea maxlength="10000" aria-label="Job preferences" bind:value placeholder={EXAMPLE}
  class="h-80 min-h-24 w-full flex-1 resize-none rounded-lg border border-input bg-background px-3 py-2 text-base leading-relaxed outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"></textarea>
