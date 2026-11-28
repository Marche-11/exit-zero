---
titulo: About
descripcion: Who writes Exit Zero, what the editorial standard is, what is deliberately not published, and how to correct something.
resumen: One rule explains everything on this site: nothing is published that was not measured, and the measurement is shown so you can disagree with it.
slug: about
tipo: pagina
---

## What this is

A reference site about tools that report success and are wrong.

Not bugs that crash — those get noticed. The ones collected here return a
confident answer, exit zero, print no warning, and are false: a liveness check
that matches itself, a search that cannot find what is there, a count that
stops at the page boundary and calls it a total.

Each page is one case. It is written to be useful at two in the morning to
somebody who searched the exact error text and found nothing.

## The standard

**Nothing is published that was not measured.** Every page shows the real
output, with the real paths and process ids, from a machine that is named at
the bottom of the page.

Three rules follow from that one:

**A negative needs a positive control.** Claiming a thing does not happen is
worthless unless the same test can be shown finding the case where it does. If
the search cannot find something already known to be present, the search is
wrong, not the code.

**When the measurement disagrees, the article changes.** The first note on this
site is good because the first hypothesis was wrong: `pgrep` turned out not to
match the shell in the case I expected, and the real mechanism — whether the
shell can replace itself with `exec` — was subtler and more useful. That shows
up in the article, not in a drawer.

**What was not measured is marked as not measured.** Where a rule probably
extends to a tool that was not installed on the machine, the page says so
rather than quietly implying it was tested.

## Who writes it

Written under the name **marche11**. One person, no company, no sponsor, no
affiliation with any tool discussed here.

No claim is made to credentials. The only thing offered is the measurement,
which is printed on the page so that it can be checked and, where it is wrong,
disproved.

## What is deliberately not published

Nothing that would let somebody attack a system they do not own. Every topic is
tested against one question before any time is spent on it:

> Does publishing this let someone attack a system they do not own?

If the answer is yes, it does not go up, whatever else it has going for it.
Everything here is documented behaviour of public tools, measured against
public APIs within their rate limits, local fixtures, or machines that belong
to the author.

The same applies to the fixes. If the only fix for something were "turn the
check off", that would be the wrong fix and the wrong article.

## Corrections and topics

**If a page is wrong, say so and it gets fixed.** That is the whole bargain of
publishing the measurement.

[Open an issue on GitHub](https://github.com/Marche-11/exit-zero/issues/new/choose)
— there is a template for corrections and one for suggesting a tool that
reports success and is wrong. A hunch with no measurement attached is still
worth sending; it will be measured before anything is published.

The source of this site, including every article, is public at
[github.com/Marche-11/exit-zero](https://github.com/Marche-11/exit-zero).

## How the site is built

A Python script of about four hundred lines using only the standard library.
No framework, no build toolchain, no dependencies to keep patched.

There is no server: the pages are static files. No page has a form, a login or
a database, no font is loaded from anywhere else, and the only JavaScript
written here is about fifteen lines that fade sections in as you scroll — it
sets no cookie, sends nothing anywhere, and the page reads correctly without
it.

**The advertising is the exception, and it is a real one.** This site is funded
by Google AdSense, which loads a script from Google on every page, sets
cookies, and sees your IP address. That is a third-party script doing
third-party things, and saying otherwise because the rest of the site is clean
would be the kind of convenient claim this site exists to complain about. What
it collects and how to switch it off are on the [privacy page](/privacy.html),
and nothing here will ever ask you not to block it.
