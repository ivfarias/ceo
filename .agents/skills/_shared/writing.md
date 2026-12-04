# Writing rules

For everything the workflow writes for a reader: handoffs, `inspect.md`, `ship.md`, `reflect.md`, `DECISIONS.md` and `STATUS.md` entries, commit messages, PR bodies, briefs. Rule ids are stable: other files cite them, and a removed rule leaves its number unused.

- **W1 Write about 80% of the way to ASD-STE100.** One idea per sentence, about 20 words at most, active voice, present tense, one term for one thing. The remaining 20% is for domain terms and short connective prose.
- **W2 Whole sentences, never compressed notes.** Keep the spaces, the verbs and the articles. "Latestreview5496511623 at22:15:52Z matcheshead" becomes "The latest review (5496511623, 22:15:52Z) matches the head." "Parser rejects bad date → exit 2" becomes "The parser rejects a bad date and exits 2." `check_prose.py` catches the glued tokens; the rest is on the writer.
- **W3 Evidence or a label in the same sentence.** Each claim says how it is known: measured (with the command), inferred (from what), or a guess. A test that did not run is "not run".
- **W4 No long dashes inside sentences.** Use a period, a comma or parentheses. The fixed separators in the handoff header and the finding format stay as they are.
- **W5 Colons only before a list, a command or a quote.** Not to join two clauses.
- **W6 No filler or hedging.** Cut "it is worth noting", "robust", "seamless", "leverage", "comprehensive", "should work", "looks fine", "basically", and the rule of three used for rhythm.
- **W7 Specific to this repo.** If the sentence could appear unchanged in another project's docs, it says nothing about this one. Cut it or name the file, the number, the command.
- **W8 No abstract metaphor nouns.** Not "surface", "substrate", "wedge", "north star", "flywheel" when the plain noun exists: say the file, the command, the page.
- **W9 One term for one thing.** Do not cycle synonyms for variety: a "verdict" stays a verdict, a "work item" stays a work item.
- **W10 Frame the impact for the reader.** Say what changes for the person who uses it and for the person who maintains it, before how it was done.
