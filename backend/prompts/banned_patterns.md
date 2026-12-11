<!-- version: 2 -->
# Banned patterns

This file is the single source of truth for AI tells in this pack. The loader
in `loader.py` reads it at runtime and parses the backticked pattern in each
bullet below. Do not add a pattern here in prose without a backticked bullet,
and do not list a pattern anywhere else as the source of truth.

How to read an entry: the backticked text is the pattern that must never
appear in a draft. The text after it is a one-line why, in plain words.
Entries marked "cluster-only" are common enough in human writing that one
use alone is not proof of AI text; they still count as a tell, and the
judge only fails a draft on two or more tells at once, so a lone
cluster-only use costs points but never fails a draft by itself.

96 entries (54 original + 42 added 2026-11-29 from docs/research/facebook-x.md §10(a)).

Rules for the scanner: a single word also matches its plain forms (for
example, a word ending in "e" also matches the form without the "e" plus a
suffix). A phrase must match as written. A pattern with X and Y matches any
words in those slots. `landscape` and `navigate` are flagged in any use, even
though a literal landscape photo or a literal map direction is not the tell;
the stricter rule keeps drafts safe.

- `_word_`: underscores used to stress a word read as markup, not as a person typing.
- `it's not about X, it's about Y`: a fake contrast that sounds like a script, not a thought.
- `not just X, but Y`: the same fake contrast in a shorter coat.
- `delve`: almost nobody says this out loud; models say it all the time.
- `in today's fast-paced world`: a stock opener that says nothing about the topic.
- `unlock`: sales talk dressed up as advice.
- `elevate`: a vague lift word with no concrete meaning.
- `game-changer / game-changing`: hype that claims a win before showing one.
- `moreover`: a formal link word people almost never use in a post.
- `furthermore`: the same formal link word, one step stiffer.
- `it's important to note`: padding that tells the reader to care instead of giving a reason to care.
- `in conclusion`: a school essay closer, not a post ending.
- `navigate / navigating`: used as a verb for coping or handling, it reads as corporate filler.
- `tapestry`: a stock pretty word that stands in for a real description.
- `landscape`: used as a metaphor for a field or a scene, it reads as filler.
- `crucial`: an inflated adjective that claims weight instead of showing it.
- `—`: the em dash used as a crutch to join thoughts that should be separate sentences.
- `As an AI`: a self label that breaks the voice at once.
- `as a language model`: the same self label in other words.
- `leverage`: a boardroom verb; people say use.
- `harness`: a boardroom verb; people say use or put to work.
- `seamless`: praise with no detail behind it.
- `robust`: praise with no detail behind it.
- `pivotal`: praise with no detail behind it.
- `foster`: a formal verb for a plain act like help or grow.
- `showcase`: a formal verb for show.
- `streamline`: a boardroom verb for make simpler.
- `empower`: a slogan verb, not a plain one.
- `transformative`: a claim of change with no change shown.
- `groundbreaking`: a claim of newness with no proof shown.
- `synergy`: a word that hides what actually happened.
- `paradigm`: a word that hides what actually happened.
- `embark`: a formal verb for start.
- `intricate`: a stock pretty adjective that stands in for detail.
- `vibrant`: a stock pretty adjective that stands in for colour or life.
- `realm`: a stock pretty noun that stands in for a real place or field.
- `testament`: a formal noun that praises instead of describing.
- `utilize`: a formal verb for use.
- `facilitate`: a formal verb for help or make happen.
- `comprehensive`: a claim of completeness with no list shown.
- `nuanced`: a filler adjective that claims depth without showing it.
- `multifaceted`: a filler adjective that claims many sides without naming one.
- `unleash`: hype that claims force before showing any.
- `supercharge`: hype that claims force before showing any.
- `let's dive in`: a stock opener that starts a lecture, not a post.
- `it's worth noting`: padding that tells the reader to care instead of giving a reason to care.
- `in the world of`: a stock opener that says nothing about the topic.
- `at the end of the day`: a filler closer that adds no point.
- `here's the thing`: a stock opener that sounds like a script.
- `in a nutshell`: a closer that shrinks the point instead of landing it.
- `take it to the next level`: a slogan with no concrete step in it.
- `move the needle`: a slogan with no concrete step in it.
- `bridge the gap`: a slogan with no concrete step in it.
- `great question`: a canned opener for a reply, not a real reaction.
- `underscore / underscores`: the word itself, as in "underscores the importance of" — a top excess-frequency marker in the 2025 studies.
- `meticulous / meticulously`: a stock precision adjective that claims care without showing it.
- `commendable`: a praise word with no content behind it.
- `bolster / bolstered`: a formal verb for strengthen.
- `garner`: a formal verb for get or win.
- `resonate / resonated`: a vague emotional claim, as in "resonated with audiences".
- `illuminate / illuminating`: a pretty verb for explain.
- `encompass`: a formal verb for include.
- `unveil`: a press-release verb for show or announce.
- `catalyze`: a boardroom verb for cause.
- `holistic`: a filler adjective claiming completeness without naming a part.
- `cutting-edge`: a hype adjective with no proof shown.
- `profound / profoundly`: an inflated depth claim.
- `invaluable`: praise with no detail behind it.
- `notably`: a formal connective in the moreover/furthermore family.
- `additionally`: a formal connective in the moreover/furthermore family.
- `subsequently / consequently`: formal connectives in the moreover/furthermore family.
- `significantly`: adverb inflation that claims weight instead of showing it.
- `journey`: "my journey" as a noun for any experience.
- `insight / insights`: a vague noun, as in "key insights", with no fact attached.
- `ecosystem`: a metaphor noun hiding the real thing.
- `milestone`: a press-release noun for any event.
- `prowess`: an inflated noun for skill.
- `it's important to remember`: a sibling of banned "it's important to note" — padding that tells the reader to care.
- `it's important to consider`: the same sibling padding, for a decision instead of a fact.
- `in today's digital age / in today's world`: a sibling of "in today's fast-paced world" — a stock opener that says nothing about the topic.
- `when it comes to`: a stock throat-clearing opener.
- `in order to`: formal filler for "to".
- `a wide range of`: a vague completeness claim.
- `it is worth considering`: a hedging artifact that delays the point.
- `the truth is`: a fake-reveal opener, often before a platitude.
- `the reality is`: a fake-reveal opener, often before a platitude.
- `at its core`: a stock summariser that summarises nothing.
- `in summary / to sum up`: siblings of banned "in conclusion" — essay closers, not post endings.
- `firstly, secondly, thirdly`: essay scaffolding in a post.
- `on the other hand`: cluster-only — a mechanical pivot with no real contrast; a single use with a real contrast is fine.
- `that's a fascinating point`: a sycophantic reply opener, an RLHF artifact.
- `absolutely`: a sycophantic reply opener ("Absolutely!") — cluster-only, since the plain word alone is common in human speech.
- `hope this helps`: chat-mode leakage in a closer.
- `feel free to`: chat-mode leakage, as in "feel free to reach out".
- `rest assured`: corporate reassurance filler.
- `it's a game of / it's not a sprint, it's a marathon`: a dead metaphor pair.
