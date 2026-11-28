---
titulo: du says 1.0K, tar says 300 MB
descripcion: A sparse file reads as 100 MiB and occupies no blocks. `du -sh` reports the directory as 1.0K; piping it through `tar` produces 314,583,040 bytes.
resumen: Both numbers are correct answers to different questions. `du` reports what the filesystem allocated; anything that reads the bytes gets the apparent size, and for a sparse file those differ by five orders of magnitude.
fecha: 2026-11-28
slug: du-says-1k-tar-says-300mb
---

## The symptom

```
$ du -sh .
1.0K
$ tar cf - . | wc -c
314583040
```

One kilobyte, according to the tool everybody uses to ask how big something is.
Three hundred megabytes, according to the tool that actually reads it.

## The file in the middle

```
$ truncate -s 100M s100.bin
$ stat -c '%s' s100.bin
104857600
$ stat -c '%b blocks of %B' s100.bin
0 blocks of 1024
```

A hundred megabytes long, occupying zero blocks. The file is *sparse*: the
filesystem recorded its length without allocating storage for the contents,
because nothing has been written into them. Reads inside the hole return zeros,
generated on demand.

So there are two true sizes, and the standard tools split on which one they
report:

| question | command | answer |
|---|---|---|
| how long is the file | `stat -c '%s'` | `104857600` |
| how long is the file | `ls -l` | `104857600` |
| how much disk does it use | `du -h` | `0` |
| how much disk would it use if dense | `du -h --apparent-size` | `100M` |
| how many bytes does reading it yield | `cat … \| wc -c` | `104857600` |

`du` is not wrong. `du` is documented to estimate file space usage, and the
space usage is zero. The problem is that "how big is this" is answered by
`du` in almost every script ever written, and almost none of them means
allocation.

:::
**The tool you reach for to size something up answers the one question your
next step is not asking.** A backup, an upload, a checksum and a hash all read
bytes. `du` reports blocks. On ordinary files those agree, which is exactly why
nobody notices the distinction until the file is sparse.
:::

## The control: on a real file they agree

This is what makes the above a measurement of sparseness rather than of `du`
being unreliable. A ten-megabyte file with actual random content in it:

```
real.bin   stat %s=10485760  blocks=10240
du         : 10M
du --app   : 10M
tar of it  : 10496000 bytes
```

Every number agrees to within `tar`'s header padding. Side by side with the
sparse file:

```
file         stat %s      du           du --apparent
real.bin     10485760     10M          10M
s100.bin     104857600    0            100M
```

`du` tracks the apparent size faithfully for the dense file and reports `0` for
the sparse one. Both are correct; they are answers to a question that only
diverges in one case.

## What I expected to find, and did not

My hypothesis was that the damage would show up in `cp`: that copying a sparse
file would materialise it, so a transfer sized at `0` would land as 100 MiB.
**It does not happen here.** `cp` detected the holes and preserved them:

```
s100.bin   ls=104857600 bytes   du=0
copy.bin   ls=104857600 bytes   du=0
copy2.bin  ls=104857600 bytes   du=0
```

`copy.bin` is a plain `cp`; `copy2.bin` is `cp --sparse=always`. Both stayed at
zero blocks. GNU `cp` looks for runs of zeros by default and does the right
thing, so the obvious damage case is already handled.

The damage is therefore not in copying but in **streaming** — in any consumer
that must produce the bytes rather than reproduce the file:

```
$ cat s100.bin | wc -c
104857600
```

A hundred megabytes through the pipe, from a file `du` sizes at nothing. `tar`,
`gzip`, `scp`, an HTTP upload, a hash, a `diff`: all of them read, so all of
them see the apparent size. A `cp` to a filesystem that does not support holes
would too, though that was not tested here.

## Detect it in ten seconds

Ask `du` both ways and compare:

```
du -sh . ; du -sh --apparent-size .
```

```
du -sh        : 1.0K
du -sh --app  : 301M
```

If those two disagree, something underneath is sparse, and you now know which
number your next step is going to care about. For a single file, `stat` says it
in one line:

```
stat -c '%n: %s bytes, %b blocks' yourfile
```

Zero blocks and a non-zero size is the signature.

## The fix

### Decide which question you are asking, per use

There is no setting to change here, because nothing is misconfigured. The fix
is to match the tool to the purpose:

- **Will this fit on the destination?** `du` — allocation is what fills a disk,
  and a sparse file copied by a sparse-aware tool really does cost almost
  nothing.
- **How long will the transfer take, how big is the archive, what will the
  upload cost?** `du --apparent-size`, or better, the size reported by the tool
  that will do the reading.
- **Is this file what I think it is?** `stat -c '%s %b'`, both numbers.

### The fix to avoid

Do not standardise on `--apparent-size` everywhere to make the numbers
"consistent". It is the right answer for transfer sizing and the wrong answer
for capacity planning: it over-reports, and it over-reports most for exactly the
files that cost nothing to store. A monitoring check switched to
`--apparent-size` will page you about a disk that is nearly empty, and a
capacity forecast built on it will buy storage you do not need.

Equally, do not "fix" the file by filling in its holes to make the tools agree.
That converts a free file into a real one in order to simplify a measurement.

### If a size check must be authoritative, measure with the consumer

```
tar cf - . | wc -c
```

No estimate, no model of the filesystem, and it costs one read. When the number
matters — a quota, a billed transfer, an archive that must fit — ask the thing
that is going to do the work.

## Why this one is worth a page

1. **Both tools are right and they differ by 300,000×.** There is no bug to
   report and no behaviour that will change.
2. **They agree on every ordinary file**, so the distinction is invisible until
   the one file that matters is sparse.
3. **The obvious damage case is already handled**, which makes the real one
   harder to find: `cp` is careful, so people conclude sparseness is handled
   generally, and then `tar` or an upload is not.
4. **The honest check is two commands**, and almost nobody runs the second.

The general form: **"how big is it" is not one question.** Length, allocation
and bytes-on-read are three different numbers, and a tool that reports one of
them is not failing to report the others.

## Measured on

Windows 11 on NTFS, Git Bash `MSYSTEM=MINGW64`, GNU coreutils `du`, `stat`,
`truncate`, `cp` and `wc`, GNU `tar`, all as shipped with Git for Windows,
2026-11-28. Fixtures: a 100 MiB sparse file from `truncate -s 100M`, a 10 MiB
dense file from `head -c 10485760 /dev/urandom`, and a one-byte file; all
created in a scratch directory and deleted afterwards, with free space confirmed
unchanged at 21G before and after. The `301M` apparent total is the directory
containing the sparse file and its two copies. `tar`'s byte counts include its
own block padding, which is why `10496000` exceeds `10485760`. Not measured:
copying to a filesystem without sparse-file support, other `tar`
implementations, and whether `du` on other platforms rounds differently — the
one-byte file reported `1.0K` here against a 1024-byte block size, so small-file
rounding is a separate effect from the sparse one and is not part of the claim.
