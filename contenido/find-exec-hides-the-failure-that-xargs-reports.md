---
titulo: find -exec hides the failure that xargs reports
descripcion: `find -exec false \;` exits 0. The same work with `-exec false {} +` exits 1 and through `xargs` exits 123. One character of syntax decides.
resumen: Three idiomatic ways to run a command over every file `find` locates. Two of them report that the command failed on every single file; the one almost everyone writes reports success.
fecha: 2026-11-28
slug: find-exec-hides-the-failure-that-xargs-reports
---

## The symptom

Three files, and a command that cannot succeed:

```
$ find . -name '*.txt' -exec false \;
find exit=0
```

`false` ran three times and failed three times. `find` exited 0.

It is not that the status was lost in translation — an explicit code is
discarded just as completely:

```
$ find . -name '*.txt' -exec sh -c 'exit 3' \;
find exit=0
```

## The same work, two other ways

This is the part worth knowing, because the alternatives are not exotic — they
are the two other forms everybody already uses, and both of them tell you:

```
$ find . -name '*.txt' -exec false {} +
find exit=1
```

```
$ find . -name '*.txt' -print0 | xargs -0 -n1 false
xargs pipeline exit=123
```

`-exec ... +` exits 1. `xargs` exits 123, its documented "a command exited
non-zero" status. The `\;` form exits 0.

The difference between the first and second is one character. `\;` runs the
command once per file; `+` batches the arguments. People choose between them on
performance grounds, if they think about it at all, and that choice silently
decides whether failures are reported.

| form | runs command | exit status on total failure |
|---|---|---|
| `-exec cmd \;` | once per file | **0** |
| `-exec cmd {} +` | batched | 1 |
| `\| xargs -n1 cmd` | once per file | 123 |

The first row is the common one. It is the only row that lies.

:::
Two ways of writing the same loop, differing by one character, disagree about
whether a hundred consecutive failures are worth mentioning. Choosing the form
for speed also chose your error handling.
:::

## The controls

A status of 0 means nothing unless this `find` is capable of returning
something else, and unless the comparison tools are capable of returning 0.

`find` does report its own problems:

```
$ find ./nonexistent-dir -name '*.txt'
find: './nonexistent-dir': No such file or directory
find exit=1
```

So the exit status is live — `find` uses it for things `find` considers its
business, which is locating files, not the fate of what it launched.

And the alternatives are not simply always-nonzero:

```
$ find . -name '*.txt' -exec true \;
find exit=0
$ find . -name '*.txt' -print0 | xargs -0 -n1 true
xargs exit=0
```

Both 0 when the command succeeds. So `1` and `123` above are real
discriminations between a working command and a failing one.

One more, worth showing because it is the trap in the `xargs` form:

```
$ find . -name '*.txt' -print0 | xargs -0 -n1 false
PIPESTATUS=0 123
```

`find` contributed `0` and `xargs` contributed `123`. In a pipeline the
shell's `$?` is the last stage's, which here is the one you want — but that is
luck of ordering, not a guarantee. Put anything after `xargs` and the 123
disappears, for
[the reason set out separately](/a-pipelines-exit-status-hides-the-failure.html).

## Detect it in ten seconds

```
find . -name '*.txt' -exec false \; ; echo $?
```

If that prints `0` on your system, your `find` behaves the way described here,
and any `-exec ... \;` in your scripts is running without error reporting.
Swap `false` for the command you actually care about and compare the two forms.

A quick audit of a repository for the risky form:

```
grep -rn -- '-exec' . | grep -v '+\s*$'
```

Not exhaustive — it misses multi-line commands and finds false positives in
prose — but it puts the candidates in front of you in one line.

## The fixes

### Use `+` when you can

```
find . -name '*.txt' -exec cmd {} +
```

Measured above as exiting 1 when the command fails. It is also faster, because
it launches far fewer processes. The constraint is that the command must accept
many arguments at once, which rules it out for anything taking exactly one
file.

### Use `xargs` when you need one invocation per file

```
find . -print0 | xargs -0 -n1 cmd
```

Exits 123 if any invocation failed. Use `-print0` and `-0` together, always:
without them, a filename containing a space becomes two arguments, which is a
much bigger problem than the one this page is about.

### Make the failure explicit inside `-exec`

If you are stuck with `\;`, say what should happen on failure rather than
leaving it to `find`:

```
find . -name '*.txt' -exec sh -c 'cmd "$1" || exit 255' _ {} \;
```

`find` treats exit status 255 from `-exec` as a reason to stop, so this
converts "failed quietly on every file" into "stopped at the first failure".
Choose deliberately between stopping and continuing — but choose.

### The fix to avoid

Do not reach for `set -e` and consider it handled. `set -e` acts on the exit
status of the commands in your script, and the exit status `find` hands it is
`0`. The failing command is not a command in your script; it is a child of
`find`, and `find` already decided not to tell anyone. This is the same shape
as a pipeline swallowing its producer's status: the safety flag is reading a
number that has already been discarded upstream.

Likewise, do not wrap it in `if find ... ; then echo ok; fi`. That tests the
same `0`.

## Why this one is worth a page

1. **The status is 0 after total failure.** Not a partial success, not a
   warning count — every invocation failed and the result was success.
2. **Two near-identical forms disagree**, and the thing that distinguishes them
   is normally chosen for performance.
3. **The safety mechanism does not apply.** `set -e` sees `find`'s status, and
   `find`'s status is fine.
4. **It is defensible behaviour.** `find`'s job is to find; POSIX does not
   require it to adopt its children's statuses. Nothing is broken, which is why
   nothing will be fixed.

The general form: **a tool that launches other tools has to decide whether
their failures are its failures, and that decision is rarely the one you
assumed.** Check it, per tool, with a command that cannot possibly succeed.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU `find` and GNU `xargs` as shipped
with Git for Windows, GNU bash 5.2.37, 2026-11-28. The fixture is three empty
files created with `touch` in a scratch directory. `false` and `true` are used
as the payload precisely because their behaviour is not in question. The `255`
behaviour of `-exec` is documented GNU `find` behaviour and was **not** measured
here; everything in the table and the control blocks was. No claim is made
about BSD or macOS `find`, which were not available.
