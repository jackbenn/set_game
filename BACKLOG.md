# Backlog — set_game

Prefix: SET · Next ID: 7 · Schema: v1

## [SET-1] Try the five-attribute deck with real players and tune it

- **Status:** done
- **Priority:** unknown
- **Size:** session
- **Depends on:** none
- **Tags:** design
- **Related:** SET-2

Play a few games and see whether orientation reads as easily as the other four
attributes, whether rotated diamonds are mistaken for another shape, and
whether 18 cards and 15 seconds feel right.

### Notes
- 2026-12-21: closed after the first games; the follow-ups are SET-2 to SET-5.

## [SET-2] Lengthen the symbols to make orientation stand out

- **Status:** idea
- **Priority:** unknown
- **Size:** quick
- **Depends on:** none
- **Tags:** cards, ui
- **Related:** SET-1

Try lengthening the symbols a bit, to emphasize the orientation more.

The shapes are 96 long and about 42 wide in a 200×200 card, 54 apart
(`SHAPE_PATHS` and `SPACING` in `static/cards.js`). Three symbols turned 60°
have to stay inside the card, so longer symbols probably mean narrower ones or
closer spacing. Worth checking that a long, thin diamond still doesn't read as
a different shape, and that stripes stay visible.

## [SET-3] Animate cards into the gaps, or keep the gaps blank longer

- **Status:** idea
- **Priority:** unknown
- **Size:** session
- **Depends on:** none
- **Tags:** ui

Use an animation to move the cards, or increase the time the spaces are blank.

Now, after a set is found, its spaces are blank for 0.4 seconds (`GAP_SECONDS`
in `main.py`, `GAP` in `templates/game.html`, which must match), with the cards
about to move outlined, and then the board is redrawn with them in place.

- **Longer gap:** change the two constants. Nobody can call Set during it, so
  it also lengthens the pause in play.
- **Animation:** slide each moving card from its old place into its gap (for
  example by measuring both positions and animating a transform). When extra
  cards are out the board loses a column on a wide screen, so the other cards
  change size at the same moment, which the animation would need to handle.

## [SET-4] Make it more obvious when someone says "no sets"

- **Status:** idea
- **Priority:** unknown
- **Size:** quick
- **Depends on:** none
- **Tags:** ui, voting
- **Related:** SET-5

Make it more obvious when someone says "no sets".

Now the player gets a small "no sets" tag in the players list, and everyone
who hasn't said it yet sees their No-sets button turn gold and pulse. Possible
additions: a line in the status bar ("Ann says no sets"), shown the same way as
"Jack called Set!".

## [SET-5] Option to deal more cards automatically when there's no set

- **Status:** idea
- **Priority:** unknown
- **Size:** session
- **Depends on:** none
- **Tags:** voting, rules
- **Related:** SET-4

Add an option to automatically deal out more cards when there isn't a set.

The server can already tell (`find_set` in `main.py`); it's how the game knows
to end when the deck runs out. This would be a host setting at game creation,
next to the penalty, that deals three more cards whenever the board changes
and has no set, instead of waiting for everyone to press No sets. The deal
should wait until a found set has been shown and replaced, so it doesn't land
in the middle of that.

## [SET-6] A simpler 27-card deck with three attributes

- **Status:** idea
- **Priority:** unknown
- **Size:** session
- **Depends on:** none
- **Tags:** rules, cards, docs

Add a simpler 27-card version with three attributes, as a third choice of deck
next to the 81 and 243. The rules page (`templates/how_to_play.html`) has to
be updated along with it: its subtitle ("Set, in four or five attributes"),
the paragraph listing the attributes, and the note on how many cards are dealt.

**Which three attributes.** Open question. The likely choice is number, color
and shape, with every symbol solid: shading is the hardest attribute to read,
especially stripes on a small phone card, and it is the one the commercial
junior version leaves out. The cost is that cards are base-3 digits in the
order number, color, shading, shape (`digits` in `main.py` and
`static/cards.js`), so a 3-digit card would be number, color, shading; keeping
shape instead needs a per-deck mapping from digit to attribute in `cards.js`
(fixing shading at solid). Dropping shape instead would need no mapping, but
keeps the weakest attribute.

**Cards dealt.** Any 10 cards of 27 always contain a set (the largest set-free
group in the 27-card deck is 9), so the No sets vote would only matter below
that. A default of 9 seems natural; check by simulation how often 9 have no set.

Places that assume 4 or 5 today: `DEFAULT_START_CARDS` and `dims = 5 if dims
== 5 else 4` in `main.py`, the deck radios and the 18/12 default in
`templates/index.html`, the example cards on the rules page, and the README's
description of the decks.
