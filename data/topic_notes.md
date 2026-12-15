# Topic notes

How coding-practice topics build on each other, the mistake each one usually brings, and what helps.
These notes are general: they are about the topics, not about any one learner.

## Arrays
Builds on: nothing, this is a starting topic.
Typical mistake: being off by one at the last index.
What helps: saying out loud what the index means before writing the loop.

## Hash maps
Builds on: arrays.
Typical mistake: scanning the whole list again instead of writing down what was already seen.
What helps: asking "what would I want to look up later?" before the loop starts.

## Two pointers
Builds on: arrays.
Typical mistake: moving both pointers when only one of them should move.
What helps: writing one sentence that says why a pointer is allowed to move.

## Sliding window
Builds on: hash maps and two pointers.
Typical mistake: growing the window but forgetting to undo the counts when it shrinks.
What helps: keeping a small table of window start, window end and counts for the first five steps.

## Binary search
Builds on: arrays.
Typical mistake: a loop that never ends because the middle is never excluded.
What helps: testing the code on a list of two items first.

## Recursion
Builds on: arrays.
Typical mistake: leaving out the base case, or not trusting the smaller call to be right.
What helps: drawing the call tree on paper for an input of size three.

## Trees
Builds on: recursion.
Typical mistake: checking only the direct children instead of passing limits down.
What helps: deciding what each call must return before writing any code.

## Backtracking
Builds on: recursion.
Typical mistake: not undoing a choice before trying the next one.
What helps: writing choose, explore, undo as three comments and filling them in.

## Dynamic programming
Builds on: backtracking, which builds on recursion.
Typical mistake: hunting for a table formula before the plain recursive version works.
What helps: solving it with plain recursion first, then marking the calls that repeat, then saving their results.
Note: when someone struggles here, check recursion first. The gap is often one level down.
