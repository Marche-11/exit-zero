---
titulo: tar extracts nothing and exits 0
descripcion: `tar xf --strip-components=5` on a three-file archive extracts zero files and reports success. Every member was discarded for being too shallow.
resumen: Members whose paths are shorter than the strip count are dropped, not extracted at a shorter name and not reported. The count of files that came out is the only thing that notices, and nothing prints it.
fecha: 2026-11-28
slug: tar-extracts-nothing-and-exits-0
---

## The archive

Three files at three different depths, in an archive built here:

```
$ tar tf bundle.tar
src/
src/deep/
src/deep/deeper/
src/deep/deeper/low.txt
src/deep/mid.txt
src/top.txt
```

## The symptom

```
$ tar xf bundle.tar -C out --strip-components=2
$ echo $?
0
$ find out -type f | sort
out/deeper/low.txt
out/mid.txt
files extracted: 2 of 3
```

Exit 0, no output, no warning, and `src/top.txt` is gone. It had two path
components; stripping two left nothing to extract it as, so it was discarded.

Push the number up and the archive empties out, monotonically, in silence:

```
strip=0   exit=0  files extracted=3 of 3
strip=1   exit=0  files extracted=3 of 3
strip=2   exit=0  files extracted=2 of 3
strip=3   exit=0  files extracted=1 of 3
strip=5   exit=0  files extracted=0 of 3
strip=99  exit=0  files extracted=0 of 3
```

`--strip-components=99` extracts nothing at all and reports success.

:::
**There is no number too large to be accepted, and no result too empty to be a
success.** A deployment step that unpacks an archive and finds the directory
empty gets the same exit status as one that unpacked everything.
:::

## The controls: `tar` is not generally quiet

It would be wrong to conclude `tar` does not report problems. Asked for a
member that is not there:

```
$ tar xf bundle.tar -C out nosuchmember.txt
tar: nosuchmember.txt: Not found in archive
tar: Exiting with failure status due to previous errors
$ echo $?
2
```

Given a truncated archive:

```
$ tar tf trunc.tar
tar: This does not look like a tar archive
tar: Exiting with failure status due to previous errors
$ echo $?
2
```

Both exit 2, both say why. And at `strip=0` and `strip=1` all three files
arrive, so extraction itself works fine. The silence is specific to members
discarded by `--strip-components`.

## Why this happens to be defensible

`--strip-components` exists because archives are usually published with a
single top-level directory — `project-1.4.2/` — and you want the contents, not
the wrapper. Stripping one component is the idiomatic way to unpack such a
tarball into a target directory you have already chosen.

Dropping a too-shallow member is arguably the only sensible behaviour: there is
no name left to give it. The alternative would be to invent one or to refuse the
whole operation, and `tar` does neither. What it also does not do is mention it.

That is the shape worth remembering: the behaviour is reasonable, the silence is
the problem, and nothing about this will ever be fixed because nothing is
broken.

## How it actually bites

The number is usually chosen by looking at a path. Someone runs `tar tf`, sees
`project-1.4.2/src/main.c`, and counts. If the archive is uniform that works.
Archives are not always uniform — a top-level `README`, `LICENSE` or
`checksums.txt` sitting beside the wrapper directory is extremely common, and
those are exactly the members at depth 1 that a `--strip-components=1` drops
while everything else arrives correctly.

The result is a successful unpack that is missing precisely the files whose
absence is least likely to break the build immediately and most likely to
matter later: the licence, the manifest, the notice file.

## Detect it in ten seconds

Count the files in the archive and the files on disk:

```
tar tf bundle.tar | grep -vc '/$'
find out -type f | wc -l
```

The first counts members that are not directories; the second counts what
arrived. If they disagree, `--strip-components` ate the difference. Running
this as a build step is two lines and turns a silent discard into a failure of
your own making.

## The fix

### Look at the archive before choosing the number

```
$ tar tf bundle.tar | grep -vc '/$'
3
$ tar tf bundle.tar | awk -F/ '{print NF-1}' | sort -u
1 2 3
```

The first line counts the members that are files. The second reports the
distinct numbers of path separators present — here `1 2 3`, meaning members
live at three different depths. A member with *n* separators has *n+1*
components, so `--strip-components=2` is already enough to discard everything
in the `1` group. If that list has more than one entry, no single strip value
is right for all of them, and you know it before extracting rather than after.

### Prefer `-C` for choosing where things land

If the goal is "put the contents in this directory", that is what `-C` is for,
and it does not discard anything:

```
tar xf bundle.tar -C out
```

Measured above as `strip=0`: three of three files. You get the wrapper
directory as well, which is usually a cosmetic complaint rather than a reason
to risk dropping members.

### The fix to avoid

Do not tune `--strip-components` upward until the paths look right. That is the
natural debugging loop — extract, look at the paths, increase the number,
extract again — and each increment silently deletes another layer of the
archive from the result. The paths looking right is not evidence that the
contents are complete; the two measurements above are.

Equally, do not wrap it in `|| echo failed` and consider it covered. The exit
status is 0 in every row of that table, including the one where nothing was
extracted.

### If the archive is genuinely non-uniform

Extract it whole and move what you want, or extract twice with different
strip values and different `-C` targets. Two commands that each do something
verifiable beat one command that silently does less than you asked.

## Why this one is worth a page

1. **Zero files extracted, exit 0.** There is no row of the sweep where the
   status reflects the loss.
2. **It degrades gradually.** At `strip=2` you lose one file out of three,
   which is far more dangerous than losing all of them, because the result
   looks like it worked.
3. **The number is chosen by eye**, from a path, and the files it drops are the
   ones not in that path.
4. **`tar` reports other problems clearly**, exiting 2 with a message, which
   makes the silence here easy to mistake for an absence of problems.
5. **The files most likely to be dropped are top-level metadata** — licences,
   manifests, checksums — whose absence breaks nothing until it matters.

The general form: **an option that filters is an option that can filter
everything.** When a flag's job is to discard, the useful question is not
whether it worked but how much it discarded, and that number is rarely in the
output.

## Measured on

Windows 11, Git Bash `MSYSTEM=MINGW64`, GNU `tar` as shipped with Git for
Windows, GNU `find`, 2026-11-28. The archive is built in a scratch directory by
the commands shown: three text files at depths 2, 3 and 4 under `src/`, packed
with `tar cf`. Every extraction is into a freshly created empty directory, and
the file counts come from `find -type f`. The truncated archive for the control
is the first 200 bytes of the valid one. Everything here concerns archives
created locally and the question of which members **fail to appear**; no claim
is made, and no measurement was taken, about where an archive can cause files
to be written — that is a different subject and not one for this site. Not
tested: BSD or macOS `tar`, `bsdtar`, or any archive not produced here.
