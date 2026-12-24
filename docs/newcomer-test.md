# Newcomer test

`tests/test_acceptance.py` checks that the first screen can be made with the plain parts of the window. It can not tell
whether a person finds them, so try this with somebody before a release. It takes 10 minutes.

**Who:** somebody who has never used GTK or Aakaar. Three people find most problems.

**Before:** start Aakaar with the start page open. Do not show or explain anything.

Say this, and start a clock:

> Make a small window for an app of your own. It has a text and a button. Change what they say, make the button stand
> out, try how it looks, and save it.

While they work, ask them to think aloud and do not help. If they are stuck for a minute, note where and help them on.

| Write down | Goal |
|---|---|
| Time until it is saved | Under 2 minutes |
| Times you had to help | None |
| Words they asked about or read twice | None |
| What they clicked first when looking for something | |

Then ask, with the window still open:

1. What do Elements, Layers, Actions and Code mean here?
2. What was the hardest part?
3. How would you use this screen in an application? "New to GTK?" in the main menu should help them.

Open a "Hard to use" issue for each problem which two people had, and for each one which stopped somebody. Leave out
their name and anything else about them.
