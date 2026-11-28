---
titulo: write() returns 11, the file is 13 bytes
descripcion: Python's default text mode rewrites every newline on Windows. `write()` reports characters, the file has two more bytes, and the round-trip test passes.
resumen: The function tells you it wrote eleven, the filesystem says thirteen, and reading the file back returns exactly the eleven characters you started with — so the program cannot detect its own translation. The checksum is the only thing that notices.
fecha: 2026-11-28
slug: write-returns-11-the-file-is-13-bytes
---

## The symptom

```
$ python -c "..."
write() returned      : 11 (characters, not bytes)
os.path.getsize       : 13 bytes
read back in TEXT mode: 'alpha\nbeta\n' 11 characters
round-trip equal?     : True
read back in BINARY   : b'alpha\r\nbeta\r\n' 13 bytes
```

The string written was `'alpha\nbeta\n'`, eleven characters. `write()` returned
`11`. The file is `13` bytes. Reading it back gives the original eleven
characters and the round-trip comparison is `True`.

Every number the program can see is consistent. The file on disk is not the
file the program thinks it wrote.

## Why the program cannot notice

Python's text mode translates on the way out *and* on the way back in. Writing
`\n` emits the platform line separator — `\r\n` here — and reading translates
`\r\n` back to `\n`. The two translations cancel, so any check written in
Python agrees with itself:

| what you ask | what you get |
|---|---|
| `write('alpha\nbeta\n')` returns | `11` |
| `os.path.getsize` | `13` |
| `open(f).read()` | `'alpha\nbeta\n'` |
| `open(f).read() == original` | `True` |
| `open(f,'rb').read()` | `b'alpha\r\nbeta\r\n'` |

Only the last row tells the truth, and it is the one row nobody writes in a
test.

:::
**The round-trip test is the obvious check and it passes.** Write it, read it,
compare — green. A unit test built that way cannot distinguish a file that is
correct from a file that is two bytes longer on one platform, because the
translation is applied symmetrically.
:::

## What actually notices: the checksum

```
the string in memory: 11 characters
text mode (default)  -> 13 bytes on disk  sha256=98ab4d3aeab1e120
newline=''           -> 11 bytes on disk  sha256=e49c81e2d2f84e25
binary mode          -> 11 bytes on disk  sha256=e49c81e2d2f84e25
```

Same program, same string, three ways of opening the file, two different files.
`newline=''` and binary mode produce byte-identical output; the default does
not.

This is the form the bug usually arrives in: a committed expected-output file,
a golden test, a published hash, an ETag, a signature, a `diff` against a
fixture generated on a different machine. The program is correct, the test
compares bytes, and the test fails on one platform only.

And the shell can see what Python cannot:

```
$ for f in text.txt newline.txt binary.txt; do printf "%-12s %2s bytes  " "$f" "$(wc -c < $f)"; file -b $f; done
text.txt     13 bytes  ASCII text, with CRLF line terminators
newline.txt  11 bytes  ASCII text
binary.txt   11 bytes  ASCII text
```

## The control: it is only the newlines

If text mode mangled the content generally, this would be obvious. It does not
touch anything else:

```
$ python -c "io.open('nonl.txt','w').write('alpha')"
no newline in the string ->  5 bytes for a 5-character string
```

Five characters, five bytes. So the machinery is not adding bytes at random —
it rewrites exactly the newlines, which is why a program whose test data
happens to have no line breaks passes everywhere and the same program with a
multi-line fixture does not.

## Choosing the behaviour, measured

The `newline` argument controls it completely:

```
  newline=None     -> 13 bytes  b'alpha\r\nbeta\r\n'
  newline=''       -> 11 bytes  b'alpha\nbeta\n'
  newline='\n'     -> 11 bytes  b'alpha\nbeta\n'
  newline='\r\n'   -> 13 bytes  b'alpha\r\nbeta\r\n'
```

`None` is the default and the only one of the four whose output depends on
which machine you ran it on. The other three produce the same bytes everywhere.

- `newline='\n'` — say what you mean: always LF. The right default for
  anything a hash, a diff or a Linux consumer will see.
- `newline=''` — no translation in either direction. What the `csv` module
  documents you should use, because the module emits its own line endings.
- `newline='\r\n'` — deliberately CRLF, on every platform, for a format that
  requires it.

## The fix to avoid

The tempting repair, once you discover stray `\r` bytes, is to clean up
afterwards:

```
text = raw.decode().replace('\r\n', '\n')
```

**This is lossy, and it is lossy quietly.** It cannot distinguish a carriage
return that was a line ending from one that was data:

```
  bytes written (exact, newline='') : b'col1,col2\r\nvalue with a bare CR \r here\r\n'
  after blanket .replace(CRLF,LF)   : 'col1,col2\nvalue with a bare CR \r here\n'
  bare CR inside the field survived : True
```

The line terminators were rewritten and the carriage return inside the field
was left alone — which happens to be right here and is right only by accident.
A `\r\n` *inside* a quoted CSV field, which is legal and common in exported
data, would have been silently altered. The replacement has no way to know
which is which, because by the time it runs the distinction is gone.

Set `newline=` at the point of writing, where the information still exists.
Repairing bytes afterwards is guessing.

## Detect it in ten seconds

```
file yourfile.txt
```

`ASCII text, with CRLF line terminators` is the answer. Or compare the two
numbers the program itself can produce:

```python
n = f.write(data)
print(n, os.path.getsize(path))
```

If those differ, text mode is rewriting your newlines, and the difference is
exactly the number of line breaks.

## Why this one is worth a page

1. **The function's return value disagrees with the file it created.** `11`
   against `13`, with no error.
2. **The obvious test passes.** Write, read, compare returns `True`, because
   both directions are translated.
3. **It is platform-dependent, so it is invisible where it is developed.**
   Whoever wrote the code on Linux will never see it; whoever runs it on
   Windows gets different bytes from the same source.
4. **The failure surfaces far away** — in a checksum, a signature or a diff —
   and points at the comparison rather than at the write.
5. **The instinctive fix destroys information**, and the data it corrupts is
   the data that legitimately contained a carriage return.

The general form: **a count is only meaningful with its unit.** `write()`
returns characters, `getsize` returns bytes, and on a platform where those
differ, code that treats them as the same number is wrong without ever being
told.

## Measured on

Windows 11, Python 3.14 run as `python -I` with nothing but the standard
library, Git Bash `MSYSTEM=MINGW64` for `wc` and `file`, 2026-11-28. All files
are small fixtures written by the quoted snippets into a scratch directory for
this page. SHA-256 digests are truncated to their first 16 hex characters for
display; the full digests differ in the same way. The claim that `newline=None`
emits `\r\n` is a measurement **of this platform** — on Linux the same default
emits `\n` and the problem does not arise, which is the entire reason it is
hard to find. The `csv` module recommendation is from Python's documentation,
not something measured here.
