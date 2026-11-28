---
titulo: chmod exits 0 and sets a mode you did not ask for
descripcion: Eleven different modes requested, every one exit 0, two modes actually produced. `chmod 600` lands on 644, and `stat` confirms the mode chmod chose.
resumen: Every request succeeds and almost none of them is honoured. On this filesystem eleven distinct modes collapse into two, so a script that sets a mode and then verifies it with `stat` is checking that chmod agrees with itself.
fecha: 2026-11-28
slug: chmod-exits-0-and-sets-another-mode
---

## The symptom

Eleven `chmod` calls on one ordinary file, each followed by reading the mode
back:

```
requested  exit  resulting-mode  stat-octal
000        0     -r--r--r--      444
400        0     -r--r--r--      444
444        0     -r--r--r--      444
600        0     -rw-r--r--      644
640        0     -rw-r--r--      644
644        0     -rw-r--r--      644
660        0     -rw-r--r--      644
666        0     -rw-r--r--      644
700        0     -rw-r--r--      644
755        0     -rw-r--r--      644
777        0     -rw-r--r--      644
```

Every call exits 0. Eleven requests produce **two** outcomes. The only bit that
survives the trip is the owner's write bit: ask for anything with it and you
get `644`, ask for anything without it and you get `444`.

`chmod 600` — the canonical "only I can read this" incantation — results in
`644`. `chmod 000` results in `444`. `chmod 700` loses the execute bit as well.
None of them reports a problem.

## It is worse on anything executable

The same sweep against a file that begins with `#!`:

```
chmod 644  -> 755  test -x:yes
chmod 755  -> 755  test -x:yes
chmod 700  -> 755  test -x:yes
chmod 600  -> 755  test -x:yes
```

Four requests, one outcome, and the outcome is `755` every time. Asking for
`644` *added* an execute bit that was not requested. Asking for `600` added
both the execute bit and group and other read. The emulation layer infers
executability from the shebang, and `chmod` cannot argue with it.

## Why verifying it does not help

This is the part that matters, and it is a measurement about the *check*, not
about the file. The natural way to confirm a `chmod` worked is to read the mode
back:

```
chmod 600 key.pem
stat -c '%a' key.pem      # prints 644
```

That is not a verification. `stat` and `ls -l` both report the mode this
filesystem synthesised from one underlying attribute — so they tell you, very
reliably, what `chmod` decided to say. Asking the same layer that ignored your
request whether your request was honoured will always produce a coherent
answer, and a coherent answer is not a correct one.

:::
**A script that runs `chmod 600 f && stat -c '%a' f` is checking that chmod
agrees with chmod.** The mode is not the access control on this filesystem; it
is a rendering of one bit. Neither the exit status nor the mode you read back
is evidence about who can open the file.
:::

What governs access here is the NTFS access control list, which POSIX modes do
not and cannot express — a mode has three principals and nine bits, an ACL has
an arbitrary number of entries with inheritance. There is no lossless mapping,
so the emulation picks the one bit it can represent and discards the rest. That
is a reasonable design decision, quietly made, with `exit 0`.

## The control: `chmod` is not broken, and neither is `stat`

Two things establish that this is a real collapse rather than a dead command.

First, the one bit that *is* representable changes reliably and in both
directions. Across the eleven rows, every requested mode containing owner-write
produced `644` and every mode without it produced `444` — a clean partition, not
a constant. `chmod` is doing something, consistently, and it is the right
something for the bit it can carry.

Second, the behaviour is observable through its effects, not only through
`stat`. With the mode showing `-r--r--r--`:

```
test -r    : readable
test -w    : not writable
cat        : contents
append     : /usr/bin/bash: line 1: f.txt: Permission denied
```

The write bit is enforced — appending really is refused. So the layer is not
merely cosmetic; it faithfully implements the single distinction it kept. The
missing information is the other eight bits, which were accepted and dropped.

## Detect it in ten seconds

```
chmod 600 probe && stat -c '%a' probe
```

If that prints anything other than `600`, modes on this filesystem are
advisory and nothing in your script should be relying on them. Two numbers,
one command, and it answers the question for the filesystem you are actually
standing on rather than the one the documentation assumes.

For what the access control genuinely is:

```
icacls yourfile
```

That reports the real ACL — one entry per principal, with inheritance markers
and permission flags. On this machine it listed several inherited entries
granting broad rights, which is the ordinary state of a file in a user profile
and is exactly the information `ls -l` cannot show. I am not reproducing the
output: it contains account identifiers, and this console is localised. Run it
on your own file; the point is that it answers a different question from
`stat`, and it is the question that decides whether a file can be opened.

## The fix, and the one to avoid

### Do not use POSIX modes as a security control on this filesystem

Not because they are weak, but because **they are not the mechanism**. A
`chmod` here is a request to a translation layer that will accept it, discard
most of it, and report success. If something must be restricted, restrict it
where the enforcement lives, with the platform's own ACL tooling, and verify it
with the tool that reads ACLs.

### Do not "fix" it by looping until `stat` agrees

The tempting repair is to retry, or to `chmod` twice, or to assert the mode and
fail the build when it mismatches. All three are chasing the rendering. The
mode will never read back as `600`, no retry changes that, and an assertion
that demands it will simply fail forever on this platform while telling you
nothing about access.

### Keep private material off this kind of filesystem, or encrypt it

The robust answer does not depend on the filesystem's permission model at all.
A credential that is encrypted at rest, or held by the platform's own secret
store, or simply never written to a shared volume, does not need a mode to be
honoured. That is also the only version of this advice that survives being
copied to a different operating system.

### If a tool refuses to run because of permissions

Some programs check their key files' modes and refuse to proceed. The answer is
not to find a way to make the check pass — the check is reporting, correctly,
that this filesystem cannot give the guarantee the program wants. Move the file
to somewhere that can, rather than silencing the only component that noticed.

## Why this one is worth a page

1. **Eleven distinct requests, two outcomes, eleven successes.** No error, no
   warning, no partial-success status.
2. **The verification is circular.** `stat` reports what `chmod` decided, so
   the check can never catch the discrepancy.
3. **The failure is in the direction nobody tests.** Scripts check that a mode
   is *not too open* and here the mode read back is simply a different number;
   the interesting part is that the number was never the enforcement.
4. **One case adds bits.** `chmod 644` on a script produced `755`. Permission
   calls that grant more than requested are the kind you want to hear about.

The general form: **when a layer translates between two models, find out what
it does with what it cannot represent.** Here it accepts it, drops it, and
returns zero — and then answers your verification query from the same reduced
model it stored.

## Measured on

Windows 11 Home 10.0.26200 on NTFS, Git Bash `MSYSTEM=MINGW64`, GNU coreutils
`chmod` and `stat` as shipped with Git for Windows, 2026-11-28. Two throwaway
files in a scratch directory: an ordinary text file and a two-line shell script
beginning with `#!`. All measurements are on files owned by the account running
the test, read and written by that same account — nothing here involves a second
user, and no claim is made about what any other principal can do. `icacls`
output is described rather than quoted, for the reasons given above. The
mapping between the mode and the underlying read-only attribute is the
documented behaviour of this emulation layer; what is measured here is the
observed collapse of eleven requests into two results, and the enforcement of
the write bit.
