# CLAUDE.md

## Working style

- If any steps of a plan can be parallelized, run them in parallel with
  subagents instead of one after another. Steps qualify when none needs
  another's result and they don't edit the same files. Give each subagent
  only its own files, then integrate and test the combined result yourself.
