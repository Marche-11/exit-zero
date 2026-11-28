---
titulo: ln -s exits 0 and makes a copy
descripcion: `ln -s` succeeds, `test -L` says the result is not a symlink, and editing the target leaves the copy on the old contents. One setting makes it fail loudly.
resumen: The link is created, the command reports success, and the file it produced is an independent copy. It serves the right contents until the target changes, which is the point at which nobody is looking.
fecha: 2026-11-28
slug: ln-s-exits-0-and-makes-a-copy
---

## The symptom

```
$ echo 'version 1' > target.txt
$ ln -s target.txt link.txt
$ echo $?
0
```

Success. And then:

```
$ ls -l link.txt
link.txt
$ test -L link.txt && echo 'is a symlink' || echo 'NOT a symlink'
NOT a symlink
$ readlink link.txt

$ cat link.txt
version 1
```

No `->` in the listing. `test -L` says it is not a symbolic link. `readlink`
returns nothing. And `cat` returns the right contents, which is what makes this
survive: at the moment you check, the file says what you wanted it to say.

## It diverges the first time the target changes

```
$ echo 'version 2' > target.txt
$ cat target.txt
version 2
$ cat link.txt
version 1
```

The "link" is a copy, taken at creation time. Everything that depends on it is
now reading data that was correct once.

This is the whole failure, and its shape is worth dwelling on: the thing was
verified when it was created, it passed, and it became wrong later without
anybody touching it. A dotfile symlinked into place, a `current` pointer next
to a set of releases, a config file linked from a repository into an application
directory — all of them work on the day they are set up.

:::
**The check and the failure are separated in time.** `cat link.txt` right after
`ln -s` returns the correct contents, so every reasonable verification passes.
The divergence is created by an edit to a different file, later, by someone who
has no reason to think about the link.
:::

## The control: linking works on this filesystem

It would be easy to conclude the filesystem cannot link, and that is not the
case. A hard link, same directory, same moment:

```
$ ln target.txt hard.txt
$ echo $?
0
$ stat -c '%i' target.txt ; stat -c '%i' hard.txt ; stat -c '%h' target.txt
inode target=3096224744551761 hard=3096224744551761 links=2
```

Same inode, link count 2 — a genuine second name for one file. And it tracks:

```
$ echo 'version 3' > target.txt
after edit: target=version 3 hard=version 3
```

So `ln` works, the filesystem supports linking, and `ln -s` specifically is the
operation that quietly degrades. The emulation layer's default for symbolic
links is to copy when it cannot create a native one, and creating a native one
requires a privilege this session does not have.

## The fix: make it fail instead

The behaviour is selected by the `MSYS` environment variable, and one of its
settings turns the silent copy into an error:

```
$ MSYS=winsymlinks:nativestrict ln -s target.txt link2.txt
ln: failed to create symbolic link 'link2.txt': Operation not permitted
$ echo $?
1
```

```
$ test -L link2.txt && echo 'IS a symlink' || echo 'not a symlink'
not a symlink
$ cat link2.txt
cat: link2.txt: No such file or directory
```

Exit 1, a clear message, and **no file created**. That is strictly better than
a copy: a build that needed a symlink now stops, with the reason, instead of
producing something that works today.

`MSYS` was unset for the failing measurements above:

```
MSYS=<unset>
```

so the copying behaviour is the default here, not something previously
configured.

### Why "nativestrict" and not the lenient native mode

There is a non-strict native setting as well, which attempts a real symlink and
falls back. The fallback is the problem — it is the behaviour this page is
about, just reached by a different route. If a symlink matters enough to create,
it matters enough to hear about when it cannot be created. Prefer the setting
that fails.

### What to do when it does fail

The honest answer is that `ln -s` needs a privilege this account does not have,
and the fix is to stop needing the symlink rather than to acquire the
privilege:

- If it is a build artefact, copy it explicitly and make the copy a build step
  that re-runs. A copy you know about and regenerate is fine; a copy you
  believe is a link is not.
- If it is a config file, have the application read the real path, or generate
  the file.
- If it is a `latest` pointer, write the target's name into a small text file
  and resolve it at use time.

**Do not** reach for elevated privileges or developer-mode toggles to make
`ln -s` work, on the strength of a note like this one. That trades a visible
inconvenience for a machine-wide change to how linking is permitted, and the
inconvenience was telling you something true: on this account, symlinks are not
available. Design for that or move the work somewhere they are.

## Detect it in ten seconds

```
ln -s target probe && test -L probe && echo real || echo COPY
```

If it prints `COPY`, every `ln -s` on this machine is producing independent
files. And to audit links that already exist:

```
find . -type l
```

Real symlinks only. Anything you created with `ln -s` that does not appear in
that listing is a copy — which also means `find . -type l` returning nothing in
a tree full of intended links is the finding, not a clean result.

## Why this one is worth a page

1. **Exit 0, and the contents are right.** Nothing is observably wrong until
   the target is edited.
2. **The verification you would write passes.** Reading the link immediately
   after creating it is the natural check and it cannot fail.
3. **The failure arrives later and elsewhere.** Editing `target.txt` breaks
   `link.txt`, and nothing connects the two events.
4. **A near neighbour works perfectly.** `ln` without `-s` produces a real,
   tracking link on the same filesystem in the same directory, which makes it
   reasonable to assume `ln -s` did too.
5. **There is a setting that converts it into a loud failure**, off by default.

The general form: **when an operation cannot be performed, find out whether the
tool refuses or substitutes.** A substitution that satisfies the immediate check
is harder to find than an outright failure, and it is the kind of help that
costs the most.

## Measured on

Windows 11 on NTFS, Git Bash `MSYSTEM=MINGW64` with `MSYS` unset, GNU coreutils
`ln`, `stat` and `readlink`, GNU `find`, 2026-11-28. Fixtures are three small
text files in a scratch directory, created and edited by the commands quoted
above. The account running this had no privilege to create native symbolic
links, which is why `nativestrict` reported `Operation not permitted`; on an
account or session that does have it, `ln -s` would create a real symlink and
none of this would reproduce — that case was **not** measured here, and it is
the reason the detection command above is worth running rather than assuming
either outcome. No claim is made about `git`'s own handling of symlinks in a
checkout, which is a separate setting and was not tested.
