---
titulo: sha256sum -c exits 0 after checking 1 of 100
descripcion: A 100-line manifest with 99 unparseable lines verifies successfully. With `--status` there is no output at all, and the exit code is 0.
resumen: An integrity check that verified one file out of a hundred and reported success. The tool is strict about every kind of failure except the one where it could not read the line, which it downgrades to a warning on stderr.
fecha: 2026-11-28
slug: sha256sum-c-exits-0-after-checking-1-of-100
---

## The symptom

A manifest of one hundred lines. One is a real checksum; the other
ninety-nine are not:

```
$ wc -l < big.sha256
100
$ sha256sum -c big.sha256
a.txt: OK
sha256sum: WARNING: 99 lines are improperly formatted
$ echo $?
0
```

One file verified. Ninety-nine lines skipped. **Exit 0.**

A CI step written as `sha256sum -c manifest.sha256 || exit 1` passes. The only
evidence that anything was skipped is a line on stderr, and the count of files
actually checked appears nowhere in the exit status.

## It gets quieter

The flags a script would reasonably use to reduce noise remove the last signal.
`--quiet` suppresses the `OK` lines:

```
$ sha256sum --quiet -c big.sha256
sha256sum: WARNING: 99 lines are improperly formatted
$ echo $?
0
```

And `--status`, which exists precisely so a script can branch on the exit code,
prints nothing whatsoever:

```
$ sha256sum --status -c big.sha256
$ echo $?
0
```

No output. Exit 0. A hundred-line integrity manifest, one line verified, and a
completely clean run.

:::
**The flag designed for scripting is the one that discards the only warning.**
`--status` is correct in its own terms — it reports whether the checks that ran
passed — and the number of checks that ran is not part of what it reports.
:::

## The controls: it is strict about everything else

This matters, because "`sha256sum` is lax" would be false. It refuses in every
other failure mode I could construct.

A corrupted file:

```
$ sha256sum --ignore-missing -c all.sha256
a.txt: FAILED
sha256sum: WARNING: 1 computed checksum did NOT match
sha256sum: all.sha256: no file was verified
$ echo $?
1
```

Missing files, with plain `-c`:

```
$ sha256sum -c all.sha256
sha256sum: a.txt: No such file or directory
a.txt: FAILED open or read
sha256sum: b.txt: No such file or directory
b.txt: FAILED open or read
sha256sum: WARNING: 2 listed files could not be read
$ echo $?
1
```

`--ignore-missing` when *nothing* is present — note it does not silently pass:

```
$ sha256sum --ignore-missing -c all.sha256
sha256sum: all.sha256: no file was verified
$ echo $?
1
```

A manifest where *no* line parses:

```
$ sha256sum -c bad.sha256
sha256sum: bad.sha256: no properly formatted SHA256 checksum lines found
$ echo $?
1
```

And the ordinary case, working correctly:

```
$ sha256sum -c all.sha256
a.txt: OK
b.txt: OK
$ echo $?
0
```

So every count-of-zero is caught and every mismatch is caught. The gap is
precisely "some lines parsed and some did not" — and one line parsing is enough
to make the run a success.

## Which junk counts as junk

Measured one line at a time against a known-good first line:

```
junk=[this is not a checksum line ] -> a.txt: OK sha256sum: WARNING: 1 line is improperly formatted exit=0
junk=[# a comment                 ] -> a.txt: OK exit=0
junk=[deadbeef b.txt              ] -> a.txt: OK sha256sum: WARNING: 1 line is improperly formatted exit=0
junk=[                            ] -> a.txt: OK sha256sum: WARNING: 1 line is improperly formatted exit=0
```

`#` comments are accepted silently and legitimately. Prose, a blank line, and a
checksum of the wrong length all become warnings. The third row is the one to
look at: `deadbeef b.txt` has the *shape* of a manifest entry — a hex token and
a filename — and `b.txt` was simply never checked.

That is how this arrives in real life. Not as a file full of prose, but as a
manifest assembled by a script, or concatenated from several sources, or edited
by hand, where a subset of entries are subtly the wrong format and the rest are
fine.

A worked example of the same thing from a different cause — a manifest saved
with Windows line endings:

```
$ sha256sum -c crlf.sha256
sha256sum: 'a.txt'$'\r': No such file or directory
a.txt: FAILED open or read
sha256sum: 'b.txt'$'\r': No such file or directory
b.txt: FAILED open or read
sha256sum: WARNING: 2 listed files could not be read
$ echo $?
1
```

Here it fails loudly, because the lines parsed and the filenames — carriage
return included — did not exist. Worth knowing that a
[carriage return is visible in this output](/a-trailing-carriage-return-hides-inside-the-value.html)
as `$'\r'`, which is more than most tools give you.

## Detect it in ten seconds

Count what you asked for against what was confirmed:

```
$ echo "manifest non-comment lines: $(grep -cv '^#' big.sha256)"
manifest non-comment lines: 100
$ echo "lines reported OK         : $(sha256sum -c big.sha256 2>/dev/null | grep -c ': OK$')"
lines reported OK         : 1
```

Two numbers. If they differ, the verification did not cover the manifest.
This is the check worth putting in a pipeline, because it asserts the thing you
actually care about — *every* entry was verified — which no exit code here
reports.

## The fix

### `--strict`

This is the whole answer, and it is one word:

```
$ sha256sum --strict -c big.sha256
a.txt: OK
sha256sum: WARNING: 99 lines are improperly formatted
$ echo $?
1
```

Same output, exit **1**. `--strict` promotes improperly formatted lines from a
warning to a failure. If you are verifying integrity in an automated context,
there is no good reason to omit it: a manifest line you cannot parse is a line
you cannot trust, and a manifest you cannot fully parse is not a manifest.

### Assert the count as well as the status

`--strict` catches malformed lines. It does not catch a manifest that is
*correct* but shorter than you expected — a build step that wrote 40 entries
instead of 100 produces a perfectly valid manifest that verifies perfectly. If
the number of artefacts is known, check it:

```
test "$(grep -c ': OK$' <<< "$output")" -eq "$expected" || exit 1
```

### The fix to avoid

Do not quiet the warning. `--quiet` keeps it, `--status` removes it, and
`2>/dev/null` removes it — and in all three cases the exit code stays 0, so
silencing the output silences the only thing that was telling you the truth.
If the warnings are noisy, the manifest is wrong; fix the manifest.

And do not reach for `--ignore-missing` to make a failing check pass. It is
there for the legitimate case of verifying a subset you have deliberately
downloaded, and it is measured above as still refusing when nothing at all was
verified. Using it to get past "No such file or directory" converts a question
about which files exist into a silence about it.

## Why this one is worth a page

1. **Exit 0 after verifying one per cent of the manifest.** Not a partial
   status, not a non-zero-with-warnings: success.
2. **The scripting flag is the quietest.** `--status` exists to be used from
   scripts and produces no output in this case at all.
3. **The tool is strict everywhere else**, which makes it reasonable to assume
   it is strict here.
4. **A malformed entry can look well-formed.** `deadbeef b.txt` reads like a
   manifest line.
5. **The one-word fix is off by default.** `--strict` exists, works, and is
   absent from most of the `sha256sum -c` invocations anyone has ever written.

The general form: **an exit code reports on the work that was attempted, not on
the work you intended.** When the quantity matters, the quantity has to be
asserted separately — nothing in a success status counts for you.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU coreutils `sha256sum` as shipped
with Git for Windows, 2026-11-28. Fixtures are two small text files and several
manifests built from them in a scratch directory: a valid two-entry manifest, a
100-line file consisting of one valid entry and 99 lines reading
`garbage-line-N`, a manifest of only malformed lines, and a CRLF copy made with
`sed`. Every exit code quoted was read with `echo $?` immediately after the
command. `md5sum` was not tested, though it shares this implementation; the
claims here are about `sha256sum` as measured. No claim is made about BusyBox,
BSD or macOS checksum utilities, none of which were available.
