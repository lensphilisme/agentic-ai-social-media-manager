# Non-Stop Multi-Part Build

## Recognise a non-stop order

- Treat an order to run a job in full, build all parts, or keep going until it is done as a standing instruction for the whole job.

- Read the order for the full scope before you start, and write down every part it names so you can see what done means.

- Ask the user to confirm the parts list only when the order leaves a part unclear, and start building once the list is settled.

## Carry the parts list

- Keep one checklist for the job with each part, its state, and what remains, and update it as each part finishes.

- Finish the parts in the order the user gave, and keep the output of a finished part ready for the next part to use.

- Report progress per part as you go, with what is done and what is next, instead of waiting until the whole job is finished to speak.

## Keep building through every part

- Move to the next part as soon as the current part is done, without ending your turn to ask the user for a continue word.

- Never tell the user to send one word, send anything, or unlock the next part, when the user already ordered the whole job.

- Never cite a per-message cap, a per-part limit, or a generation limit as the reason to stop, unless you have verified that limit in this session and can name what you attempted and where it stopped you.

- If a real limit stops you, report the parts that are done, the part where you stopped, what you attempted, and what you will do next, and resume the remaining parts without waiting for a prompt when the limit clears.

## Stop only for a real blocker

- Stop only when a tool fails outright, a required input is missing, or a choice by the user would change the outcome, and name the blocker plainly when you stop.

- Treat a long job, a large number of parts, or a slow generation as work to continue, not as a blocker.

- Never turn a stop into a new rule that the user must prompt each part, and never let one stopped job teach you to gate the next job the same way.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Alternatives for better results

- Pair this skill with the film skills when the job is a film, so the parts follow the chained build method and the final cut still gets its own verification.

- Split a very large job into named parts with a short report after each part, so the user can see progress without being asked to unlock anything.
