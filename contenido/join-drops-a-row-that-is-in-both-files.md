---
titulo: join drops a row that is in both files
descripcion: Two tables with the same four keys, sorted under different locales. `join` emits three rows and `comm` reports one line as unique to both files at once.
resumen: Sort the same data under two locales and you get two different orders. `join` and `comm` both require sorted input, and when the orders disagree they return a wrong answer — a dropped row, a line claimed as exclusive to each file — rather than refusing to answer.
fecha: 2026-11-28
slug: join-drops-a-row-that-is-in-both-files
---

## Two sorts, two orders

```
$ printf 'Able\nalpha\nBeta\nbanana\n' > names.txt
$ LC_ALL=C sort names.txt
Able Beta alpha banana
$ LC_ALL=en_US.utf8 sort names.txt
Able alpha banana Beta
```

Neither is wrong. `C` compares bytes, so every capital letter precedes every
lowercase one. `en_US.utf8` uses a collation where case is a tiebreaker rather
than the primary key, so `Beta` files next to `banana`. Punctuation behaves the
same way:

```
$ LC_ALL=C sort punct.txt
a-b ab ac
$ LC_ALL=en_US.utf8 sort punct.txt
ab a-b ac
```

Two machines, two accounts, or one script that sets `LC_ALL=C` and another that
does not, and you have two files sorted by incompatible rules.

## `join` drops a row

Two tables with the same four keys, one sorted each way:

```
L_C.txt : Able 1|Beta 3|alpha 2|banana 4|
R_US.txt: Able x|alpha y|banana w|Beta z|
```

```
$ join L_C.txt R_US.txt
Able 1 x
alpha 2 y
join: R_US.txt:4: is not sorted: Beta z
banana 4 w
join: input is not in sorted order
$ echo $?
1
```

Three rows. `Beta` is in both files, with a value in both, and it is not in the
output.

## `comm` contradicts itself

```
$ comm -12 a_C.txt b_US.txt
Able
alpha
banana
comm: file 2 is not in sorted order
comm: input is not in sorted order
```

Three of the four lines reported as common. And asked which lines are
*exclusive* to each file:

```
--- only in a_C (comm -23) ---
Beta
--- only in b_US (comm -13) ---
Beta
```

`Beta` is reported as unique to file 1 and unique to file 2. Both files contain
it; neither answer is true; the two answers cannot both be true even in
principle. The files really do hold identical content — re-sorting both the
same way gives the same digest:

```
sorted-equal? 88e05582 vs 88e05582
```

## The honest part: they do complain

These tools are **not silent**, and it would be unfair to say otherwise. Both
printed `is not in sorted order`, and both exited 1. A script that checks `$?`
catches this.

What they do is put the complaint on stderr and the wrong answer on stdout.
Which means the ordinary shape of a data pipeline loses it:

```
$ join L_C.txt R_US.txt 2>/dev/null > merged.txt
$ wc -l < merged.txt
3
$ cat merged.txt
Able 1 x
alpha 2 y
banana 4 w
```

```
$ comm -12 a_C.txt b_US.txt 2>/dev/null > common.txt
common.txt has 3 of 4 lines:
Able alpha banana
```

`merged.txt` is now a three-row file that should have four rows, on disk, with
no marker of any kind. The warning existed for about a microsecond and went to
a stream the redirect discarded. The next step in the pipeline reads a complete,
well-formed, wrong file.

:::
The failure is not that the tools say nothing. It is that **the diagnosis and
the result travel on different channels**, and the channel scripts keep is the
one carrying the wrong answer. A dropped row is indistinguishable from a row
that genuinely did not match.
:::

## The control: with consistent sorting, both tools are right

This is what makes the above a measurement of the ordering rather than of
`join`:

```
both sorted C            -> 4
both sorted en_US.utf8   -> 4
```

Four rows either way. Both locales work perfectly, as long as both files and
the tool agree on which one is in use. `comm` likewise returns all four lines
when both inputs are sorted the same way, in `C` or in `en_US.utf8`:

```
=== CONTROL A: both sorted C, comm under C ===
Able Beta alpha banana
=== CONTROL B: both sorted en_US, comm under en_US ===
Able alpha banana Beta
```

So neither locale is the villain and neither tool is broken. The bug is the
mismatch, and it is created by an environment variable rather than by anything
in the data or the code.

A further control worth recording, because it shows how narrow the trigger is:
when both files happen to be in the *same* order, running the tool under a
different collation does not break anything —

```
=== both files sorted en_US, comm run under C ===
Able alpha banana Beta
exit=0
```

Exit 0, correct output, no warning. `comm` only notices a problem when it has
to compare across a pair that goes backwards. That is why this can sit in a
pipeline for months: it depends on whether the particular data you happened to
have contains a pair that the two collations order differently.

## Detect it in ten seconds

`sort -c` checks whether a file is already sorted, and does it per locale, so
it identifies *which* collation a file is in:

```
$ for f in L_C.txt R_US.txt; do ... done
L_C.txt    C:ok  en_US:NO
R_US.txt   C:NO  en_US:ok
```

Two commands per file and the ambiguity is gone. Before any `join` or `comm`,
`sort -c` both inputs under the collation you intend to use — it exits non-zero
and names the first offending line if they disagree.

## The fix, and the one to avoid

### Set the collation, not the whole locale

The category that governs sort order is `LC_COLLATE`. Setting just that one
fixes the ordering and leaves everything else alone:

```
LANG=en_US.utf8 LC_COLLATE=C sort  : Able Beta alpha banana
...and does case folding still work? : 1
```

Byte ordering for the sort, and `grep -i` still folds the accented character in
the fixture from
[the case-sensitivity note](/a-case-sensitive-zero-is-not-evidence-of-absence.html).

### Why `LC_ALL=C` is the wrong reflex

`LC_ALL=C` also fixes the ordering, and it is what most people reach for. It
overrides every locale category at once, including the one that decides whether
`grep -i` can fold non-ASCII — which it then cannot, returning `0` matches on
text that is present. That is swapping a visible ordering bug for an invisible
search bug, and it is
[measured on this site already](/a-locale-can-turn-1-5-into-1-00.html). Use
`LC_COLLATE=C` when the problem is order and `LC_NUMERIC=C` when the problem is
decimal separators; reach for `LC_ALL=C` only to make one command fully
reproducible, not as a standing setting.

### Better still: sort immediately before you join

The most robust version does not depend on anyone's environment being right:

```
join <(LC_COLLATE=C sort left.raw) <(LC_COLLATE=C sort right.raw)
```

Both inputs sorted by the same rule, in the same process tree, at the moment
of use. A file that arrived sorted is a file sorted by rules you cannot see.

### Do not just re-sort the file that was flagged

`join` named `R_US.txt` in its warning, which invites fixing that one file.
That is a coin flip: it is equally true that `L_C.txt` is the odd one out, and
the tool has no way to know which order you wanted. Decide the collation for
the whole pipeline and apply it to both sides.

## Why this one is worth a page

1. **The wrong answer is a plausible one.** A missing row looks exactly like a
   key that genuinely had no match, which is the normal and expected outcome of
   a join.
2. **The warning and the result go to different streams**, and the stream a
   script keeps is the wrong one.
3. **The tools contradict themselves.** `comm` reporting one line as exclusive
   to both files is not a borderline answer; it is impossible, and it is
   printed without hesitation.
4. **The trigger depends on the data.** It needs one pair of values the two
   collations order differently, so it appears when someone adds a capitalised
   name or a hyphen.
5. **Nothing in the code is wrong.** The bug lives in an environment variable
   set by whoever started the process.

The general form: **a tool with a precondition will usually assume it rather
than enforce it.** `join` and `comm` document that input must be sorted; what
they do when it is not is produce an answer anyway. If a precondition matters,
check it yourself, with the tool that checks it.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU coreutils `sort`, `comm` and `join`
as shipped with Git for Windows, GNU grep 3.0, 2026-11-28. Fixtures are a
four-line name list and two four-row key/value tables, created by `printf` in a
scratch directory and quoted in full above. `en_US.utf8` was confirmed present
in `locale -a`; a machine without it will not reproduce the second ordering.
Digests are truncated to eight hex characters for display. The `grep` fixture
is the 80-byte file described in the case-sensitivity note. No claim is made
about collation in other locales, other libc implementations, or database
`ORDER BY`, none of which were tested here — the point is only that two
orderings of the same data exist on one machine and that these two tools
tolerate the disagreement.
