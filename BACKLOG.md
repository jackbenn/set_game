# Backlog — set_game

Prefix: SET · Next ID: 8 · Schema: v1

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
- **Priority:** P4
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

- **Status:** done
- **Priority:** P3
- **Size:** session
- **Depends on:** none
- **Tags:** ui
- **Commits:** daa043e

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

### Acceptance criteria
- [x] On a computer, cards that stay keep their place and size when the table
      gains or loses a column beyond the starting deal
- [x] After a found set, its cards fade out, then cards that move slide into
      the gaps, then new cards turn over
- [x] New cards glow for about 3 seconds, also after No sets or an automatic
      deal, and Set can be called while they do
- [x] Nobody can call Set until the changes are over
- [x] With reduced motion set, nothing slides or turns; moved and new cards
      are still marked

### Notes
- 2026-12-24: started. Rather than a longer gap: keep the table still, change
  one thing at a time, and mark new cards. Decided against dealing cards
  across the screen (they'd cross the cards you're remembering) and against
  leaving gaps unfilled (the table gets ragged and stays bigger).

## [SET-4] Make it more obvious when someone says "no sets"

- **Status:** done
- **Priority:** P2
- **Size:** quick
- **Depends on:** none
- **Tags:** ui, voting
- **Related:** SET-5
- **Commits:** 6939028

Make it more obvious when someone says "no sets".

Now the player gets a small "no sets" tag in the players list, and everyone
who hasn't said it yet sees their No-sets button turn gold and pulse. Possible
additions: a line in the status bar ("Ann says no sets"), shown the same way as
"Jack called Set!".

### Acceptance criteria
- [x] When someone else says no sets, the background pulses light blue twice
      and the status bar says who
- [x] Your own vote, a withdrawn vote and votes clearing don't flash
- [x] The vote that completes the count deals without a flash
- [x] With automatic dealing on, the status bar says the player wants more
      cards
- [x] With reduced motion set, there's one steady tint instead of pulses

### Notes
- 2026-12-24: started. Blue because yellow and red already mean someone is
  picking.

## [SET-5] Option to deal more cards automatically when there's no set

- **Status:** done
- **Priority:** P2
- **Size:** session
- **Depends on:** none
- **Tags:** voting, rules
- **Related:** SET-4
- **Commits:** 656f9f0

Add an option to automatically deal out more cards when there isn't a set.

The server can already tell (`find_set` in `main.py`); it's how the game knows
to end when the deck runs out. This would be a host setting at game creation,
next to the penalty, that deals three more cards whenever the board changes
and has no set, instead of waiting for everyone to press No sets. The deal
should wait until a found set has been shown and replaced, so it doesn't land
in the middle of that.

### Acceptance criteria
- [x] The create page has an option, off by default, to deal more cards
      automatically when there's no set
- [x] With it on, a table with no set gets more cards, a group at a time (two,
      three or four, by deck), until there is a set or the deck runs out
- [x] After a found set, the deal waits until the set has been shown and
      replaced
- [x] With it off, nothing changes
- [x] README and rules page describe the option

### Notes
- 2026-12-22: started. Deals a group per deck rather than always three. The
  No sets button stays, as "Deal more", for when nobody can find the set.

## [SET-6] A simpler 27-card deck with three attributes

- **Status:** done
- **Priority:** unknown
- **Size:** session
- **Depends on:** SET-7
- **Tags:** rules, cards, docs
- **Commits:** 7ded498, 2af62a2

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
that. Counting every group exactly, the chance of no set is 36% for 6 cards,
14% for 7, 2.8% for 8, 0.04% for 9 and 0 for 10. So 9 cards almost never need
the vote, and 8 matches the 2–3% of the other two decks. With the group size
per deck from SET-7, 8 cards in groups of four (laid out like the 243-card
deck) fits; 9 in groups of three is the other choice.

Places that assume 4 or 5 today: `DEFAULT_START_CARDS` and `dims = 5 if dims
== 5 else 4` in `main.py`, the deck radios and the 18/12 default in
`templates/index.html`, the example cards on the rules page, and the README's
description of the decks.

### Acceptance criteria
- [x] The create page offers a 27-card deck with three attributes
- [x] Its cards show number, color and shape, every symbol solid
- [x] It deals 8 cards, in twos (two rows on a computer, two per row on a
      phone), and No sets deals two
- [x] The rules page and README describe the deck

### Notes
- 2026-12-21: started with number, color and shape (all solid), and 8 cards
  dealt in fours.
- 2026-12-21: after the first deploy, changed to twos: two rows on a
  computer, two per row on a phone, and No sets deals two.

## [SET-7] Deal the 243-card deck in fours, starting at 20

- **Status:** done
- **Priority:** unknown
- **Size:** session
- **Depends on:** none
- **Tags:** rules, ui
- **Related:** SET-5
- **Commits:** 7ded498

Drop the assumption that cards come three at a time. The 81-card deck is laid
out in threes and the 243-card deck in fours, on both a computer and a phone.
Raise the 243-card deal from 18 to 20 (18 is a bit low), and take away the
custom "Cards dealt" setting.

Today every deck is in threes: No sets deals three cards (`main.py`, the
`range(min(3, ...))` in the no-sets deal), a wide screen has three rows filled
a column at a time, a phone has rows of four (`templates/game.html`, the board
layout), and the host can type any multiple of 3 as "Cards dealt"
(`templates/index.html`, `start_cards` in `create_game` in `main.py`).

- **81 cards, in threes:** three cards per column on a computer (three rows,
  filled a column at a time, as now) and three cards per row on a phone
  (instead of four). No sets deals three.
- **243 cards, in fours:** four cards per column on a computer (four rows) and
  four cards per row on a phone. No sets deals four. Extra cards make a new
  column on a computer and a new row on a phone, and when the table shrinks
  after a set those are the cards that move into the gaps.
- **Same arrangement on both:** the phone layout is the computer's turned 90°:
  a computer's columns, top to bottom, are a phone's rows, left to right, so
  the first card is top-left on both.
- **Deal for 243:** 20. By simulation the chance of no set is about 8% for 16
  cards, 2.4% for 18, 0.4% for 20 and under 0.01% for 24. More cards also make
  each set harder to find among them, so 20 rather than 24, to keep it from
  getting painful.
- **No custom deal:** remove the "Cards dealt" field and the `start_cards`
  form parameter; each deck has its fixed deal (12 and 20).
- Store the group size with the deck (next to `DEFAULT_START_CARDS`) and send
  it in the state, so the page lays out by it rather than by `dims`. Then a
  new deck (SET-6) picks its own.
- Update the README (the Dealing section, and the 18-card paragraph with its
  odds), the rules page ("so 18 are dealt", "three more cards are dealt"), the
  lobby's "N dealt", and the deal comment in `templates/index.html`.

### Acceptance criteria
- [x] In an 81-card game, No sets deals three, and the table is three cards per
      column on a computer and three per row on a phone
- [x] In a 243-card game, No sets deals four, and the table is four cards per
      column on a computer and four per row on a phone
- [x] A new 243-card game deals 20; an 81-card game deals 12
- [x] The create page has no "Cards dealt" field, and the server ignores one
- [x] README and rules page describe the new deal

### Notes
- 2026-12-21: started. Cards on a computer are also sized to the window's
  height (between 90 and 150px), so four rows fit on a laptop.
