---
titulo: A file Windows lists but cannot open
descripcion: Git Bash writes a 15-byte file named `nul`. Windows lists its real size, then resolves the name to a device. `copy` reports success and copies 0 bytes.
resumen: A file that every directory listing shows, with the right size, and that no Windows tool can open — because the name is a device. The copy succeeds, reports one file copied, and lands empty.
fecha: 2026-11-28
slug: a-file-windows-lists-but-cannot-open
---

## The symptom

From Git Bash, in an empty directory:

```
$ echo 'important data' > nul
$ echo $?
0
$ cat nul
important data
$ wc -c < nul
15
```

A real file. Fifteen bytes, readable, exit 0. `nul` is a reserved device name
on Windows, but the POSIX emulation layer Git Bash runs on does not treat it as
one, so it created an ordinary file with that name.

Now the same directory from PowerShell:

```
--- Get-ChildItem (enumeration) ---
nul          15 bytes
ok.txt       15 bytes

--- open by name ---
Get-Item nul      -> ItemNotFoundException
Get-Item ok.txt   -> 15 bytes
```

Enumeration finds it and reports the correct size. Opening it by name reports
that it does not exist. `ok.txt`, created in the same directory by the same
shell with the same 15 bytes of content, works both ways — that is the control,
and it rules out a permissions problem, a path problem or a broken console.

## The silent part: `copy` succeeds and copies nothing

```
$ cmd /c "copy nul copied.txt & echo exit=%errorlevel%"
        1 <file(s) copied>
exit=0
```

```
--- resulting sizes ---
copied.txt   0 bytes
nul          15 bytes
```

`copy` reported one file copied and exited 0, and left a zero-byte result next
to a fifteen-byte source. (The success message itself is in angle brackets
because the console on this machine is localised; the byte counts are the part
that does not depend on language, and they are verbatim.)
`copy` opened the name, got the null device — which is empty by definition —
and faithfully copied all zero bytes of it. Nothing in that transaction is an
error from `copy`'s point of view.

`type` does the same:

```
typed_nul.txt  0 bytes
typed_ok.txt   15 bytes
```

Those are `cmd /c "type nul > typed_nul.txt"` and the same for `ok.txt`. The
control file produced 15 bytes; the device produced none.

:::
A backup, a sync or a build step that walks the directory will **see** this
file, with its true size, and then copy zero bytes of it, reporting success.
The data is not corrupted and not deleted — it is simply unreachable by its own
name, and every tool that asks by name is told something else.
:::

## It is not just `nul`, and the extension does not save you

Five more names created from Git Bash, then checked from Windows:

```
aux        created from bash, 9 bytes
con        created from bash, 9 bytes
com1       created from bash, 10 bytes
nul.txt    created from bash, 13 bytes
prn        created from bash, 9 bytes
```

```
name       enumerated   open-by-name
aux        9 bytes      ItemNotFoundException
con        9 bytes      ItemNotFoundException
com1       10 bytes     ItemNotFoundException
nul        15 bytes     ItemNotFoundException
nul.txt    13 bytes     ItemNotFoundException
prn        9 bytes      ItemNotFoundException
ok.txt     15 bytes     15 bytes
```

Note `nul.txt`. Adding an extension does **not** make the name ordinary — the
device name is matched on the stem, so `nul.txt`, `nul.log` and `nul.json` are
all the device. That is the row most likely to catch a real project, because
`nul.log` is a plausible thing for a program to be told to write to.

`ok.txt` is the control in that table too, present in every row set and working
in both columns.

## Even one tool disagrees with itself

This one I did not expect, and I re-measured it before believing it. Two ways
of listing the same file with the same cmdlet:

```
--- unfiltered enumeration ---
nul      15 bytes
ok.txt   15 bytes
--- same two via -Filter (one call each) ---
-Filter nul      -> 0 bytes
-Filter ok.txt   -> 15 bytes
```

`Get-ChildItem` without `-Filter` reports 15 bytes. `Get-ChildItem -Filter nul`
reports **0**. Same cmdlet, same directory, same file, two sizes — and
`ok.txt` returns 15 both ways, so `-Filter` is not simply broken.

The first time I saw the `0` I had `-Filter` in the command and nearly wrote
down that the file had been truncated. It had not. The lesson is the one this
site keeps arriving at: when a surprising number appears, suspect the
instrument before the subject.

## Detect it in ten seconds

Any file in a tree whose stem is a reserved device name:

```
$ ls -1 | grep -iE '^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$'
aux
com1
con
nul
nul.txt
prn
```

Case-insensitive because the match is case-insensitive, and the `(\..*)?$`
tail is what catches `nul.txt`. For a whole repository, swap `ls -1` for
`git ls-files`, which reads the index and so answers for every path that will
land on someone else's machine:

```
git ls-files | grep -iE '(^|/)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$'
```

That one command is worth running once against any repository that gets cloned
on Windows.

## The fix

### Rename the file

There is no flag, no setting and no configuration that makes `nul` an ordinary
name to Windows tools. The only real fix is a different name. From Git Bash,
which can address the file:

```
mv nul data.txt
```

Do this from the POSIX side, because that is the side that can open it. From
Windows, the file you are trying to rename cannot be opened by name.

### What not to reach for

The `\\?\` prefix is the documented way to bypass Win32 path parsing, and it is
widely suggested for exactly this. **It did not work here.** Asking PowerShell
for the file through that prefix failed the same way the plain name did, so it
is not the escape hatch it is reputed to be in this situation — at least not
through `Get-Content`. I am not going to recommend a workaround I watched fail.

More importantly, even a prefix that *did* work would be the wrong answer. It
would let your one tool reach the file while leaving every other tool on the
machine — the backup agent, the installer, the archive step, the colleague's
file manager — still unable to. A path that only works when quoted a special
way is not a fixed file. Rename it.

### Stop producing them

The names come from somewhere: a script deriving a filename from a hostname,
a device, a log category, or a user-supplied string. If a program builds
filenames from data, the reserved set belongs in whatever sanitises that
data, next to the slash and the colon.

## Why this one is worth a page

1. **The size is right, so the file looks fine.** This is not a missing file
   or a zero-byte file. Enumeration reports 15 bytes, which is the correct
   answer, from the one layer that is not lying.
2. **Reading it reports success.** `copy` says "1 file(s) copied" and exits 0.
   `type` writes an empty file and exits 0.
3. **Two shells on one machine disagree about whether the file exists.** Git
   Bash reads it fine; every Windows tool resolves the name elsewhere.
4. **One cmdlet disagrees with itself depending on an unrelated-looking
   flag.**
5. **The extension form is the trap.** `nul.log` reads as an ordinary
   filename to anyone reviewing the code.

The general form: **a name is resolved by whoever is doing the opening, not by
whoever did the writing.** Two layers on this machine resolve the same string
differently, and the directory listing is produced by the layer that agrees
with you.

## Measured on

Windows 11 Home 10.0.26200 (NTFS), Git Bash `MSYSTEM=MINGW64` for the POSIX
side, Windows PowerShell 5.1 and `cmd.exe` for the Windows side, 2026-11-28.
Every file involved was created by `printf` or `echo` in one throwaway scratch
directory for this page and is named in the text; `ok.txt` is present as a
control in each measurement. This installation's consoles are localised, so
PowerShell errors are reported by exception type and `cmd`'s success message is
described rather than quoted — the byte counts, exit codes and exception types
are language-independent and are verbatim. The `\\?\` result is a single negative observation
through `Get-Content` on this machine and is **not** a general claim about that
prefix — other APIs may well behave differently, and none were tested. No claim
is made about other Windows versions or filesystems; only this one was used.
