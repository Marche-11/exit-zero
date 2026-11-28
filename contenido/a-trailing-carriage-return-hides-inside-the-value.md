---
titulo: A trailing carriage return hides inside the value
descripcion: A CRLF data file makes `[ "$line" = "alpha" ]` fail while `echo "[$line]"` prints `[alpha]`. The debug line you add renders as if nothing is wrong.
resumen: The comparison fails, and the diagnostic you print to find out why comes back looking correct. A carriage return is invisible in every view that would show it to you, and it moves the cursor in a way that actively conceals itself.
fecha: 2026-11-28
slug: a-trailing-carriage-return-hides-inside-the-value
---

## The symptom

Two data files with the same three visible characters per line, one written with
Unix endings and one with Windows endings, read by the same loop:

```
$ printf 'alpha\nbeta\n'     > unix.txt
$ printf 'alpha\r\nbeta\r\n' > dos.txt
```

```
--- unix.txt ---
  MATCH on [alpha]
  no match, value was [beta]
--- dos.txt ---
  no match, value was [alpha]
  no match, value was [beta]
```

The loop is `while read -r l; do if [ "$l" = "alpha" ]; then ...`. On
`unix.txt` the first record matches. On `dos.txt` it does not — and look at
what the failure branch prints: **`value was [alpha]`**. The variable appears to
contain exactly the string it is being compared against, and the comparison
says it does not.

`beta` not matching is the built-in control: it is genuinely not `alpha`, in
both files. So the loop works. The only difference is one invisible byte.

## The diagnostic conceals itself

This is the part that makes it expensive. `echo "[$l]"` is the right instinct —
wrap the value in delimiters so you can see leading or trailing whitespace. It
does not work here, because the character you are hunting is a *carriage
return*, whose job is to move the cursor back to the start of the line. The
closing `]` is printed on top of the beginning of your own debug message.

The bytes, which cannot lie:

```
$ (while read -r l; do echo "value was [$l]"; break; done < dos.txt) | xxd
00000000: 7661 6c75 6520 7761 7320 5b61 6c70 6861  value was [alpha
00000010: 0d5d 0a                                  .].
```

`0d` is the carriage return, sitting between `alpha` and the `]`. The same line
from the Unix file:

```
$ (while read -r l; do echo "value was [$l]"; break; done < unix.txt) | xxd
00000000: 7661 6c75 6520 7761 7320 5b61 6c70 6861  value was [alpha
00000010: 5d0a                                     ].
```

Sixteen bytes identical, then `0d 5d 0a` against `5d 0a`. One extra byte, and
it is a byte that rewrites the display of the evidence you gathered about it.

:::
**The delimiter trick fails on the one character it most needs to catch.**
`[$var]` reveals spaces and tabs and reveals nothing about a carriage return,
because the carriage return moves the delimiter on top of your own output. The
terminal is not showing you the string; it is showing you the result of
printing the string.
:::

## What I expected to find, and did not

I went looking for the classic version of this: a shell script saved with CRLF
endings failing with `$'\r': command not found`. **On this machine it does not
happen.** The same script, both ways:

```
$ printf '#!/bin/bash\necho hello\nexit 0\n'       > unix.sh
$ printf '#!/bin/bash\r\necho hello\r\nexit 0\r\n' > dos.sh
$ chmod +x unix.sh dos.sh
$ bash unix.sh; echo "exit=$?"
hello
exit=0
$ bash dos.sh; echo "exit=$?"
hello
exit=0
$ ./dos.sh; echo "exit=$?"
hello
exit=0
```

Byte counts confirm the files really do differ — 30 bytes against 33 — and the
CRLF one runs clean, directly and via `bash`, with the shebang carrying a `\r`.
The bash shipped with Git for Windows tolerates carriage returns in scripts.

So the article is about the case that *does* break, which is the more dangerous
one anyway: CRLF in **data**, not in code. A script that fails to start gets
fixed in a minute. A script that runs perfectly and silently matches nothing
can run for months.

## Detect it in ten seconds

`file` names the problem outright:

```
$ file unix.txt dos.txt
unix.txt: ASCII text
dos.txt:  ASCII text, with CRLF line terminators
```

And `cat -A` shows every line ending, with `^M` for the carriage return and `$`
for the newline:

```
$ cat -A unix.txt
alpha$
beta$
$ cat -A dos.txt
alpha^M$
beta^M$
```

Either one is a ten-second answer. Reach for these before reaching for the
delimiter trick, which cannot see this.

## Three fixes, each checked against both files

A fix that only works on the broken file is not a fix — it has to leave the
already-correct file alone. All three were run against `unix.txt` and
`dos.txt`, printing `MATCH` when the record equals `alpha`:

### Strip a trailing CR in the shell

```
$ while read -r l; do l=${l%$'\r'}; ...
unix.txt   MATCH nomatch(beta)
dos.txt    MATCH nomatch(beta)
```

`${l%$'\r'}` removes one trailing carriage return if present and does nothing
if not. Cheapest when you already have the loop.

### Normalise the stream

```
$ tr -d '\r' < "$f" | while read -r l; do ...
unix.txt   MATCH nomatch
dos.txt    MATCH nomatch
```

Fixes the whole stream at once rather than each variable. Note it deletes
*every* carriage return, not only trailing ones, so do not use it on data where
a `\r` could be meaningful content.

### Let `read` treat CR as a separator

```
$ while IFS=$'\r' read -r l _; do ...
unix.txt   MATCH nomatch
dos.txt    MATCH nomatch
```

No subprocess and no string surgery. The `_` catches whatever follows the
carriage return so it is discarded rather than lost silently.

All three give `MATCH` for `alpha` and no match for `beta`, in both files.
That is the control: they add the missing match without inventing one.

## The fix to think twice about

The obvious root-cause fix is to stop the carriage returns arriving in the
first place, by setting git's line-ending conversion globally:

```
git config --global core.autocrlf true
```

**This is usually the wrong knob.** It is a per-machine setting that rewrites
line endings on checkout for every repository you touch, which means the
correct behaviour of your checkouts depends on a local configuration that
nobody else has and that no clone carries with it. A colleague, a CI runner or
a fresh laptop gets different bytes from the same commit, and files that must
keep their endings — fixtures, golden files, anything with a checksum committed
next to it, shell scripts destined for a Linux container — get converted too.

The setting that travels with the repository is `.gitattributes`, which states
per path what the endings should be, is committed, and therefore applies to
everyone who clones. If you want one rule: put the policy in the repository,
not in your own global config.

And either way, a program that consumes data files should not assume it knows
where they came from. The three fixes above cost one line each and make the
question moot.

## Why this one is worth a page

1. **The value compares unequal while printing equal.** There is no value
   inspection that reveals it, because the inspection is rendered by the same
   terminal the byte is manipulating.
2. **The standard trick for exactly this class of bug fails here.**
   `echo "[$x]"` is what you do to find trailing whitespace, and it is blind to
   this one character.
3. **The famous version of the bug is the harmless one.** Everyone has heard of
   CRLF breaking scripts; here that case passed cleanly, and the quiet
   data case is what actually bites.
4. **Nothing reports an error.** Exit 0, no warning, a loop that ran over every
   record and matched none of them.

The general form: **when a comparison disagrees with your eyes, compare bytes.**
Any rendering of a string is a transformation of it, and the characters most
likely to break a comparison are exactly the ones chosen to be invisible.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU bash 5.2.37, GNU coreutils `tr` and
`cat`, `file` and `xxd` as shipped with Git for Windows, 2026-11-28. All four
fixture files are three-line or two-line files created by `printf` for this page
and are named in the text. The claim that `bash` tolerates CRLF **applies to
this bash on this platform only** — it is a Git for Windows behaviour, and a
CRLF script is reported elsewhere to fail on other systems, which was not
tested here because no other system was used. The `core.autocrlf` advice is
reasoning about a documented setting, not a measurement; the three shell fixes
and the detection commands are measured, in both directions, above.
