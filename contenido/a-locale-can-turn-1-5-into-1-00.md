---
titulo: A locale can turn 1.5 into 1,00
descripcion: `printf '%.2f' 1.5` prints `1,00` under a comma-decimal locale. The warning goes to stderr, the wrong number goes to stdout, and awk disagrees with printf.
resumen: Not `1,50` — `1,00`. The value is wrong, not merely punctuated differently, and the complaint about it is written to the stream your script discards while the wrong number is written to the stream your script keeps.
fecha: 2026-11-28
slug: a-locale-can-turn-1-5-into-1-00
---

## The symptom

```
$ for L in C C.UTF-8 en_US.utf8 de_DE.utf8 fr_FR.utf8; do \
    printf "LC_ALL=%-12s " "$L"; LC_ALL=$L printf '%.2f\n' 1.5; done
LC_ALL=C            1.50
LC_ALL=C.UTF-8      1.50
LC_ALL=en_US.utf8   1.50
LC_ALL=de_DE.utf8   /usr/bin/bash: line 1: printf: 1.5: invalid number
1,00
LC_ALL=fr_FR.utf8   /usr/bin/bash: line 1: printf: 1.5: invalid number
1,00
```

Look carefully at what came out. Not `1,50`. **`1,00`.**

In a locale whose decimal separator is a comma, the literal `1.5` is not a
valid number. `printf` parses what it can — the `1` — stops at the `.`,
complains, and formats the `1`. The output is not the same value with different
punctuation; it is a different value, 33% smaller, wearing a separator that
will also break whatever parses it next.

## The warning and the wrong answer go to different places

This is the mechanism that makes it survive. The complaint is on stderr. The
wrong number is on stdout. A script captures stdout:

```
$ for L in C de_DE.utf8; do \
    v=$(LC_ALL=$L printf '%.2f' 1.5 2>/dev/null); \
    printf "LC_ALL=%-12s captured=[%s] exit=%s\n" "$L" "$v" "$?"; done
LC_ALL=C            captured=[1.50] exit=0
LC_ALL=de_DE.utf8   captured=[1,00] exit=1
```

`1,00` is now in a variable, and the sentence explaining why is gone.

In fairness to `printf`, and this is worth saying plainly: **the exit status is
1.** This is not a silent failure in the strictest sense, and a script with
`set -e` or an explicit check would catch it. It is silent in the way that
matters in practice — nobody checks `$?` on a `printf`, and the thing that
reaches the next stage is a plausible-looking number.

## `awk` disagrees with `printf` on the same machine

Here is where my expectation was wrong. I assumed any C-library `printf` would
behave the same way, so `awk` would too. **It does not:**

```
$ for L in C de_DE.utf8 fr_FR.utf8; do printf "LC_ALL=%-12s " "$L"; \
    echo "3" | LC_ALL=$L awk '{printf "%.2f\n", $1/2}'; done
LC_ALL=C            1.50
LC_ALL=de_DE.utf8   1.50
LC_ALL=fr_FR.utf8   1.50
```

`awk` gives `1.50` in every locale, including the ones where shell `printf`
gave `1,00`. That is a deliberate choice rather than an accident, and asking
for the other behaviour proves it:

```
$ for L in C de_DE.utf8; do printf "LC_ALL=%-12s " "$L"; \
    echo "3" | LC_ALL=$L awk --use-lc-numeric '{printf "%.2f\n", $1/2}'; done
LC_ALL=C            1.50
LC_ALL=de_DE.utf8   1,50
```

With `--use-lc-numeric` it produces `1,50` — note, `1,50` and not `1,00`,
because here the number came from arithmetic rather than from parsing a string
with a period in it. So `awk` has the capability, keeps it switched off by
default for output, and is right to.

:::
Two tools in the same pipeline, on the same machine, in the same locale,
disagree about what a decimal number looks like. **A pipeline is not in one
locale; it is in as many conventions as it has programs.**
:::

## The control: integers are untouched

If the locale broke everything numeric, the bug would be obvious and would be
found immediately. It does not:

```
$ for L in C de_DE.utf8; do printf "LC_ALL=%-12s " "$L"; \
    LC_ALL=$L printf '%d\n' 1500; done
LC_ALL=C            1500
LC_ALL=de_DE.utf8   1500
```

Identical. So the environment is not generally hostile, the shell is not
broken, and `printf` works — which is exactly why a test suite full of integer
assertions passes while the one price field goes wrong.

## Detect it in ten seconds

```
printf '%.1f\n' 1.5
```

If that prints `1,5` or `1,0`, every decimal number this shell formats is
suspect. And to see which setting is responsible:

```
$ locale
LANG=
LC_CTYPE="C.UTF-8"
LC_NUMERIC="C.UTF-8"
LC_TIME="C.UTF-8"
```

`LC_NUMERIC` is the one that governs the decimal separator. It is worth
checking on any machine that formats numbers for a file rather than for a
person — a CI runner, a container, a cron environment, a colleague's laptop in
another country.

## The fix, and the fix most people reach for instead

### The blunt one: `LC_ALL=C`

It does fix the number:

```
LC_ALL=C   printf -> 1.50
```

And it breaks text handling in the same breath. Using the fixture from
[the note on case-sensitive searches](/a-case-sensitive-zero-is-not-evidence-of-absence.html),
which contains the lowercase accented string `münchen`:

```
LC_ALL=C   grep -ci MÜNCHEN -> 0
```

Zero. In the C locale `grep -i` will not fold `Ü` to `ü`, because a
single-byte locale cannot case-fold a two-byte character. So `LC_ALL=C` trades
a number bug for a search bug, and the search bug is the quieter of the two.

### The targeted one: `LC_NUMERIC=C`

Set only the category that is actually the problem, and leave text handling
alone:

```
LANG=de_DE.utf8 LC_NUMERIC=C  printf -> 1.50
LANG=de_DE.utf8 LC_NUMERIC=C  grep -ci MÜNCHEN -> 1
```

Both correct. The number formats with a period **and** the accented search
still folds. That is the whole difference between the two fixes, measured side
by side:

| setting | `printf '%.2f' 1.5` | `grep -ci MÜNCHEN` |
|---|---|---|
| locale as inherited (`de_DE.utf8`) | **1,00** | 1 |
| `LC_ALL=C` | 1.50 | **0** |
| `LANG=de_DE.utf8 LC_NUMERIC=C` | 1.50 | 1 |

Only the last row is right in both columns.

`LC_ALL` is a sledgehammer by design — it overrides every category at once,
which is useful for getting reproducible output from one command and wrong as a
standing setting. If a script needs machine-readable numbers, it wants
`LC_NUMERIC=C`, not `LC_ALL=C`.

### Better still: do not format numbers by locale at all

If the number is going into a file, a URL, JSON or a database, it is not being
formatted for a reader and should not be subject to a reader's conventions.
Keeping the data in a period-decimal form end to end, and applying locale
formatting only at the point where a human sees it, removes the category of bug
rather than configuring around it.

## Why this one is worth a page

1. **The value changes, not just the punctuation.** `1,50` would be a
   formatting annoyance. `1,00` is wrong data.
2. **The explanation and the result go to different streams.** Scripts keep
   stdout and throw away stderr, and the wrong answer is on stdout.
3. **Integers are fine**, so most of a test suite passes.
4. **Two standard tools disagree**, so a pipeline's behaviour depends on which
   program happens to do the formatting.
5. **The obvious fix makes a different thing worse**, and quietly: `LC_ALL=C`
   is the first thing anyone reaches for and it silently disables non-ASCII
   case folding.

The general form: **the environment is an input.** A program that reads
nothing but its arguments still reads the locale, and the locale is set by
whoever started the process — which, on a build machine, is nobody you can ask.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU bash 5.2.37 (its builtin `printf`),
GNU awk, GNU grep 3.0, all as shipped with Git for Windows, 2026-11-28. The
inherited locale on this machine is `LC_NUMERIC="C.UTF-8"`, so none of this is
the default here — every comma-decimal result above was produced by setting the
locale explicitly on the command, which is what makes it a measurement of the
locale rather than of the machine. The locales `de_DE.utf8`, `fr_FR.utf8` and
`en_US.utf8` were confirmed present in `locale -a`; a machine without them will
not reproduce these rows. The `grep` fixture is the 80-byte file
built for the case-sensitivity note and described there. No claim is made about
other `printf` implementations, other `awk` implementations, or `/usr/bin/printf`
as distinct from the bash builtin — only what is quoted above was run.
