# Raw-Footage Topic Video

## Source each side separately

- Search for raw footage for one subject at a time and never search for a finished video on the topic itself.

- Choose long-form raw footage with no commentary and no edit, such as uncut free-roam or gameplay, over a short clip or a highlight reel.

- Record the source for each side before you download anything, with the title and the link you used, so the delivery can name its raw sources.

- Download the raw sources with yt-dlp and use --no-check-certificate when the download otherwise fails certificate verification on this machine.

- Reject any source that is already a comparison, a review, a ranking or a finished edit on the topic, even when it looks like a shortcut to the finished video.

## Watch and match the moments

- Watch the raw footage yourself before you cut anything and pick the moments that match across the sides.

- Match by the same kind of moment on each side, such as the same kind of street, water, skyline, terrain or beach, and keep the pairs in the same order on both sides.

- Note the start and end time of each matched moment for each side before you build the edit.

- Keep only moments you actually watched and can describe, and drop a pair when one side has no true match.

## Build the comparison from your clips

- Cut the matched moments with ffmpeg from the timestamps you recorded and assemble them in a fixed layout.

- Place the two sides in a fixed layout for the whole video, such as one subject on the left and the other on the right, and label each side on screen.

- Choose one audio track for the finished video and name that choice in the delivery, rather than mixing audio from both sides.

- Build the base cut first and add overlays, grade and mix only after the matched pairs are set.

## Verify the finished cut

- Check that the finished file decodes cleanly and pull frames from the start, the middle and the end to confirm the labels and the sides are correct.

- Confirm every clip in the finished video came from the raw sources you recorded and that no segment came from a finished video on the topic.

- Deliver the video with the raw sources named and the matched pairs listed, so the user can see what each side came from.

- Follow a per-video waiver when the user waives the frame check for that video only, and run a basic sanity check instead, without treating the waiver as a change to this rule.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Websites

- [YouTube](https://www.youtube.com/) for finding raw long-form footage for each subject. Search one subject at a time, carry the raw no-commentary requirement into the search, and verify the upload is uncut source footage rather than a finished comparison or edit.

## Alternatives for better results

- Ask the user which moments or kinds of scene matter most before you source footage when the topic leaves that choice open, rather than guessing the pairs after the download.

- Pair this skill with video-editing for the cut, pacing, overlays and loudness once sourcing and matching are done.
