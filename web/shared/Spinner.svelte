<!-- a small ring beside text that says the app is busy, as in Carbon's inline loading. The text says what it's doing, so screen readers skip this. plain: the text's colour, for buttons -->
<script>
  let { plain = false, class: more = "" } = $props()
</script>

<span aria-hidden="true" class="inline-block size-[0.9em] shrink-0 animate-spin rounded-full border-2 align-[-0.1em] motion-reduce:animate-none {plain ? "border-current/25 border-t-current" : "border-primary/25 border-t-primary"} {more}"></span>
