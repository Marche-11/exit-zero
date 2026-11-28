#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generador del sitio. Solo biblioteca estandar: no instala nada.

  python build.py           genera ./publico
  python build.py --servir  genera y sirve en http://localhost:8000
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))
CONTENIDO = os.path.join(AQUI, "contenido")
PLANTILLA = os.path.join(AQUI, "plantilla")
SALIDA = os.path.join(AQUI, "docs")   # GitHub Pages sirve desde /docs
CONFIG = os.path.join(AQUI, "config.json")

CERCA = chr(96)          # backtick, sin escribirlo literal en el fuente
VALLA = CERCA * 3


def en_linea(t: str) -> str:
    """Formato dentro de una linea. Escapa primero, nunca confia en la entrada."""
    t = html.escape(t, quote=False)
    t = re.sub(CERCA + r"([^" + CERCA + r"]+)" + CERCA, r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
               r'<a href="\2" rel="noopener">\1</a>', t)
    return t


def a_html(md: str) -> str:
    fuera: list[str] = []
    lineas = md.split("\n")
    i = 0
    while i < len(lineas):
        ln = lineas[i]

        # bloque de codigo
        if ln.startswith(VALLA):
            i += 1
            buf = []
            while i < len(lineas) and not lineas[i].startswith(VALLA):
                buf.append(lineas[i])
                i += 1
            i += 1
            fuera.append("<pre><code>%s</code></pre>"
                         % html.escape("\n".join(buf), quote=False))
            continue

        # caja destacada
        if ln.startswith(":::"):
            i += 1
            buf = []
            while i < len(lineas) and not lineas[i].startswith(":::"):
                buf.append(lineas[i])
                i += 1
            i += 1
            fuera.append('<div class="caja">%s</div>' % a_html("\n".join(buf)))
            continue

        # tabla
        if ln.startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].startswith("|"):
                # parte solo en | que no esten escapados como \|
                bruto = re.split(r"(?<!\\)\|", lineas[i].strip())
                if bruto and bruto[0] == "":
                    bruto = bruto[1:]
                if bruto and bruto[-1] == "":
                    bruto = bruto[:-1]
                filas.append([c.strip().replace("\\|", "|") for c in bruto])
                i += 1
            if len(filas) >= 2 and set("-: ") >= set("".join(filas[1])):
                enc, cuerpo = filas[0], filas[2:]
            else:
                enc, cuerpo = filas[0], filas[1:]
            t = ["<table><thead><tr>"]
            t += ["<th>%s</th>" % en_linea(c) for c in enc]
            t.append("</tr></thead><tbody>")
            for f in cuerpo:
                t.append("<tr>" + "".join("<td>%s</td>" % en_linea(c)
                                          for c in f) + "</tr>")
            t.append("</tbody></table>")
            fuera.append("".join(t))
            continue

        # cita
        if ln.startswith("> "):
            buf = []
            while i < len(lineas) and lineas[i].startswith("> "):
                buf.append(lineas[i][2:])
                i += 1
            fuera.append("<blockquote><p>%s</p></blockquote>"
                         % en_linea(" ".join(buf)))
            continue

        # lista
        if re.match(r"^[-*] ", ln) or re.match(r"^\d+\. ", ln):
            ordenada = bool(re.match(r"^\d+\. ", ln))
            etiqueta = "ol" if ordenada else "ul"
            patron = r"^\d+\. " if ordenada else r"^[-*] "
            buf = []
            while i < len(lineas) and re.match(patron, lineas[i]):
                buf.append(re.sub(patron, "", lineas[i]))
                i += 1
            fuera.append("<%s>%s</%s>" % (
                etiqueta,
                "".join("<li>%s</li>" % en_linea(x) for x in buf),
                etiqueta))
            continue

        # titulos
        m = re.match(r"^(#{2,4}) (.+)$", ln)
        if m:
            n = len(m.group(1))
            fuera.append("<h%d>%s</h%d>" % (n, en_linea(m.group(2)), n))
            i += 1
            continue

        # parrafo
        if ln.strip():
            buf = []
            corte = r"^(#{2,4} |" + VALLA + r"|\||> |[-*] |\d+\. |:::)"
            while (i < len(lineas) and lineas[i].strip()
                   and not re.match(corte, lineas[i])):
                buf.append(lineas[i].strip())
                i += 1
            fuera.append("<p>%s</p>" % en_linea(" ".join(buf)))
            continue

        i += 1
    return "\n".join(fuera)


def _id(texto: str) -> str:
    s = re.sub(r"<[^>]+>", "", texto).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60] or "s"


def con_indice(cuerpo: str) -> "tuple[str, str]":
    """Pone un id en cada <h2> y devuelve el cuerpo mas el indice lateral."""
    enc = []
    vistos: dict = {}

    def marca(m):
        txt = m.group(1)
        base = _id(txt)
        vistos[base] = vistos.get(base, 0) + 1
        ident = base if vistos[base] == 1 else "%s-%d" % (base, vistos[base])
        enc.append((ident, txt))
        return '<h2 id="%s">%s</h2>' % (ident, txt)

    cuerpo = re.sub(r"<h2>(.*?)</h2>", marca, cuerpo, flags=re.S)
    if len(enc) < 3:
        return cuerpo, ""
    filas = "".join('<li><a href="#%s">%s</a></li>' % (i, t) for i, t in enc)
    return cuerpo, ('<aside class="lateral"><nav aria-label="On this page">'
                    '<p class="lateral-t">On this page</p>'
                    '<ul>%s</ul></nav></aside>' % filas)


def leer(ruta: str) -> "tuple[dict, str]":
    """Separa la cabecera 'clave: valor' del cuerpo."""
    txt = io.open(ruta, encoding="utf-8").read()
    meta: dict = {}
    if txt.startswith("---"):
        _, cab, cuerpo = txt.split("---", 2)
        for ln in cab.strip().split("\n"):
            if ":" in ln:
                k, v = ln.split(":", 1)
                meta[k.strip()] = v.strip()
        return meta, cuerpo.strip()
    return meta, txt.strip()


def pagina(cfg: dict, *, titulo: str, descripcion: str, ruta: str,
           cuerpo: str, fecha: str = "", actualizado: str = "",
           es_articulo: bool = True, resumen: str = "",
           lateral: str = "") -> str:
    """`descripcion` va en la meta y debe medir <=160; `resumen` es el parrafo
    de entrada en pantalla y puede ser mas largo. Si falta, se usa la meta."""
    base = cfg["url"].rstrip("/")
    canonica = base + "/" if ruta == "index.html" else base + "/" + ruta

    anuncios = ""
    if cfg.get("adsense_cliente"):
        anuncios = (
            '<script async src="https://pagead2.googlesyndication.com/pagead/js/'
            'adsbygoogle.js?client=%s" crossorigin="anonymous"></script>'
            % html.escape(cfg["adsense_cliente"], quote=True))

    def ld(obj):
        return ('<script type="application/ld+json">%s</script>'
                % json.dumps(obj, ensure_ascii=False))

    if es_articulo:
        datos = ld({
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "headline": titulo,
            "description": descripcion,
            "datePublished": fecha,
            "dateModified": actualizado or fecha,
            "inLanguage": "en",
            "isAccessibleForFree": True,
            "author": {"@type": "Person", "name": cfg["autor"],
                       "url": base + "/"},
            "publisher": {"@type": "Organization", "name": cfg["nombre"],
                          "url": base + "/"},
            "mainEntityOfPage": {"@type": "WebPage", "@id": canonica},
        }) + ld({
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": cfg["nombre"],
                 "item": base + "/"},
                {"@type": "ListItem", "position": 2, "name": titulo},
            ],
        })
    elif ruta == "index.html":
        datos = ld({
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": cfg["nombre"],
            "alternateName": cfg["lema"],
            "url": base + "/",
            "description": descripcion,
            "inLanguage": "en",
            "author": {"@type": "Person", "name": cfg["autor"]},
        })
    else:
        datos = ""

    meta_fecha = ""
    if fecha:
        palabras = len(re.sub(r"<[^>]+>", " ", cuerpo).split())
        minutos = max(1, round(palabras / 220))
        meta_fecha = ('<p class="meta">Measured <time datetime="%s">%s</time>'
                      % (html.escape(fecha, quote=True), html.escape(fecha)))
        if actualizado and actualizado != fecha:
            meta_fecha += (' &middot; updated <time datetime="%s">%s</time>'
                           % (html.escape(actualizado, quote=True),
                              html.escape(actualizado)))
        meta_fecha += (" &middot; by %s &middot; %d min read</p>"
                       % (html.escape(cfg["autor"]), minutos))

    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(titulo)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(canonica)s">
<meta name="author" content="%(autor)s">
%(verif)s
<meta property="og:type" content="%(og_tipo)s">
<meta property="og:site_name" content="%(nombre)s">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="%(titulo)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(canonica)s">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="%(titulo)s">
<meta name="twitter:description" content="%(desc)s">
<meta name="theme-color" content="#0f8a4a" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0c0e12" media="(prefers-color-scheme: dark)">
<link rel="stylesheet" href="/estilo.css?v=%(huella)s">
<link rel="alternate" type="application/rss+xml" title="%(nombre)s" href="/feed.xml">
<link rel="icon" href="data:image/svg+xml,%%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%%3E%%3Crect width='32' height='32' rx='7' fill='%%230f8a4a'/%%3E%%3Ctext x='16' y='23' font-family='ui-monospace,monospace' font-size='20' font-weight='700' fill='%%23fff' text-anchor='middle'%%3E0%%3C/text%%3E%%3C/svg%%3E">
%(datos)s
%(anuncios)s
</head>
<body%(clase)s>
<header><div class="envoltura">
<a class="marca" href="/">%(nombre)s</a><span>%(lema)s</span>
</div></header>
<main class="envoltura%(ancho)s">
%(lateral)s
<div class="columna">
%(abre_art)s
<h1>%(h1)s</h1>
<p class="resumen">%(resumen)s</p>
%(meta_fecha)s
%(cuerpo)s
%(cierra_art)s
%(volver)s
</div>
</main>
<footer><div class="envoltura">
<p>%(nombre)s &mdash; every page states how the claim was measured and links the
source. Nothing is published that could let anyone attack a system they do not
own.</p>
<p><a href="/">Index</a> &middot; <a href="/about.html">About</a> &middot; <a href="/privacy.html">Privacy</a> &middot; <a href="https://github.com/Marche-11/exit-zero/issues/new/choose" rel="noopener">Corrections</a></p>
</div></footer>
<script>
/* Aparicion al hacer scroll. Sin librerias, sin peticiones externas.
   El contenido ya es visible en el HTML: la clase que lo oculta se
   agrega desde aqui, asi que si este script no corre no se pierde nada. */
(function () {
  var reduce = window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || !('IntersectionObserver' in window)) return;

  var raiz = document.querySelector('main > article') || document.querySelector('main');
  if (!raiz) return;
  var nodos = raiz.querySelectorAll(
    ':scope > h2, :scope > h3, :scope > p, :scope > pre, :scope > ul,' +
    ':scope > ol, :scope > table, :scope > blockquote, :scope > .caja,' +
    ':scope > ul.indice > li');
  nodos = Array.prototype.slice.call(nodos)
    .concat(Array.prototype.slice.call(document.querySelectorAll('main > .volver')));
  var obs = new IntersectionObserver(function (entradas) {
    entradas.forEach(function (e) {
      if (e.isIntersecting) { e.target.classList.add('visible'); obs.unobserve(e.target); }
    });
  }, { rootMargin: '0px 0px -8%% 0px', threshold: 0.04 });

  Array.prototype.forEach.call(nodos, function (n, i) {
    if (n.getBoundingClientRect().top < window.innerHeight * 0.92) return;
    n.classList.add('revelar');
    n.style.transitionDelay = (Math.min(i %% 4, 3) * 45) + 'ms';
    obs.observe(n);
  });
})();

/* Resalta en el indice lateral la seccion que se esta leyendo. */
(function () {
  var enlaces = document.querySelectorAll('.lateral a');
  if (!enlaces.length || !('IntersectionObserver' in window)) return;

  var porId = {};
  Array.prototype.forEach.call(enlaces, function (a) {
    porId[a.getAttribute('href').slice(1)] = a;
  });
  var titulos = document.querySelectorAll('article h2[id]');
  var activo = null;

  function marcar(a) {
    if (activo === a) return;
    if (activo) activo.classList.remove('activo');
    if (a) a.classList.add('activo');
    activo = a;
  }

  var obs2 = new IntersectionObserver(function (entradas) {
    entradas.forEach(function (e) {
      if (e.isIntersecting) marcar(porId[e.target.id]);
    });
  }, { rootMargin: '-15%% 0px -72%% 0px', threshold: 0 });
  Array.prototype.forEach.call(titulos, function (h) { obs2.observe(h); });
})();
</script>
</body>
</html>
""" % {
        "titulo": html.escape(
            titulo if titulo == cfg["nombre"]
            else titulo + " · " + cfg["nombre"], quote=True),
        "h1": en_linea(titulo),
        "desc": html.escape(descripcion, quote=True),
        "resumen": en_linea(resumen or descripcion),
        "canonica": html.escape(canonica, quote=True),
        "nombre": html.escape(cfg["nombre"]),
        "lema": html.escape(cfg["lema"]),
        "datos": datos,
        "anuncios": anuncios,
        "meta_fecha": meta_fecha,
        "cuerpo": cuerpo,
        "autor": html.escape(cfg["autor"], quote=True),
        "verif": ('<meta name="google-site-verification" content="%s">'
                  % html.escape(cfg["verificacion_google"], quote=True)
                  if cfg.get("verificacion_google") else ""),
        "og_tipo": "article" if es_articulo else "website",
        "huella": cfg.get("_huella", "1"),
        "lateral": lateral,
        "ancho": " con-lateral" if lateral else "",
        "abre_art": '<article>' if es_articulo else "",
        "cierra_art": "</article>" if es_articulo else "",
        "clase": "" if es_articulo or ruta != "index.html" else ' class="portada"',
        "volver": ('<a class="volver" href="/">&larr; all notes</a>'
                   if ruta != "index.html" else ""),
    }


def main() -> None:
    cfg = json.load(io.open(CONFIG, encoding="utf-8"))
    if os.path.isdir(SALIDA):
        shutil.rmtree(SALIDA)
    os.makedirs(SALIDA)
    shutil.copy(os.path.join(PLANTILLA, "estilo.css"), SALIDA)
    # Huella del contenido del CSS. Si cambia una sola regla cambia la URL,
    # asi que un navegador no puede servir HTML nuevo con CSS viejo.
    cfg["_huella"] = hashlib.sha1(
        io.open(os.path.join(PLANTILLA, "estilo.css"), "rb").read()
    ).hexdigest()[:10]

    arts = []
    pags = []
    for f in sorted(os.listdir(CONTENIDO)):
        if not f.endswith(".md") or f.startswith("_"):
            continue
        meta, cuerpo = leer(os.path.join(CONTENIDO, f))
        ruta = meta.get("slug", f[:-3]) + ".html"
        es_art = meta.get("tipo", "articulo") == "articulo"
        cuerpo_html, lateral = con_indice(a_html(cuerpo))
        io.open(os.path.join(SALIDA, ruta), "w", encoding="utf-8").write(
            pagina(cfg, titulo=meta["titulo"], descripcion=meta["descripcion"],
                   ruta=ruta, cuerpo=cuerpo_html, fecha=meta.get("fecha", ""),
                   actualizado=meta.get("actualizado", ""), es_articulo=es_art,
                   resumen=meta.get("resumen", ""), lateral=lateral))
        if es_art:
            arts.append((meta.get("fecha", ""), ruta,
                         meta["titulo"], meta["descripcion"]))
        else:
            pags.append(ruta)
        n = len(meta["descripcion"])
        aviso = "" if n <= 160 else "  <-- meta de %d, se corta en Google" % n
        print("  %-36s %s%s" % (ruta, meta["titulo"][:44], aviso))

    arts.sort(reverse=True)
    lista = []
    if cfg.get("lede"):
        lista.append('<p class="lede">%s</p>' % en_linea(cfg["lede"]))
    lista.append('<ul class="indice">')
    for _, ruta, tit, desc in arts:
        lista.append('<li><a href="/%s"><span class="t">%s</span>'
                     '<span class="d">%s</span></a></li>'
                     % (ruta, en_linea(tit), en_linea(desc)))
    lista.append("</ul>")
    io.open(os.path.join(SALIDA, "index.html"), "w", encoding="utf-8").write(
        pagina(cfg, titulo=cfg["nombre"], descripcion=cfg["descripcion"],
               ruta="index.html", cuerpo="".join(lista), es_articulo=False,
               resumen=cfg.get("resumen_portada", "")))

    base = cfg["url"].rstrip("/")
    hoy = date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
          "<url><loc>%s/</loc><lastmod>%s</lastmod></url>" % (base, hoy)]
    for f, ruta, _, _ in arts:
        sm.append("<url><loc>%s/%s</loc><lastmod>%s</lastmod></url>"
                  % (base, ruta, f or hoy))
    for ruta in sorted(pags):
        sm.append("<url><loc>%s/%s</loc><lastmod>%s</lastmod><priority>0.3</priority></url>"
                  % (base, ruta, hoy))
    sm.append("</urlset>")
    io.open(os.path.join(SALIDA, "sitemap.xml"), "w",
            encoding="utf-8").write("\n".join(sm))

    # RSS: ayuda a que agregadores y rastreadores descubran paginas nuevas
    feed = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
            "<title>%s</title>" % html.escape(cfg["nombre"]),
            "<link>%s/</link>" % base,
            "<description>%s</description>" % html.escape(cfg["descripcion"]),
            "<language>en</language>",
            '<atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>'
            % base]
    for f, ruta, tit, desc in arts:
        feed += ["<item>",
                 "<title>%s</title>" % html.escape(tit),
                 "<link>%s/%s</link>" % (base, ruta),
                 "<guid isPermaLink=\"true\">%s/%s</guid>" % (base, ruta),
                 "<description>%s</description>" % html.escape(desc),
                 "</item>"]
    feed.append("</channel></rss>")
    io.open(os.path.join(SALIDA, "feed.xml"), "w",
            encoding="utf-8").write("\n".join(feed))

    # 404 propio, servido por GitHub Pages
    io.open(os.path.join(SALIDA, "404.html"), "w", encoding="utf-8").write(
        pagina(cfg, titulo="Not found",
               descripcion="That page does not exist. Everything published is "
                           "listed on the index.",
               ruta="404.html",
               cuerpo='<p>Nothing lives at that address. '
                      '<a href="/">The index</a> lists every note on the site.</p>',
               es_articulo=False))

    # Politica mixta: entran los rastreadores que responden CITANDO con un
    # enlace visible (traen lectores de vuelta); quedan fuera los que solo
    # absorben el texto para entrenar. robots.txt es voluntario: lo respetan
    # los que se portan bien, y no es una medida de seguridad.
    citan = ["Googlebot", "Bingbot", "DuckDuckBot", "Applebot",
             "OAI-SearchBot", "ChatGPT-User",
             "ClaudeBot", "Claude-SearchBot", "Claude-User",
             "PerplexityBot", "Perplexity-User"]
    solo_entrenan = ["GPTBot", "Google-Extended", "Applebot-Extended",
                     "anthropic-ai", "CCBot", "Bytespider", "Amazonbot",
                     "meta-externalagent", "FacebookBot", "Diffbot",
                     "Omgilibot", "omgili", "ImagesiftBot", "Timpibot",
                     "PanguBot", "Webzio-Extended", "cohere-ai", "AI2Bot"]
    r = ["# Quien cita con un enlace visible puede entrar."]
    for b in citan:
        r += ["User-agent: " + b, "Allow: /", ""]
    r += ["# Quien solo recoge texto para entrenar, no.",
          "# Es una peticion, no un candado: solo la respeta quien quiere."]
    for b in solo_entrenan:
        r += ["User-agent: " + b, "Disallow: /", ""]
    r += ["# Cualquier otro.", "User-agent: *", "Allow: /", "",
          "Sitemap: %s/sitemap.xml" % base]
    io.open(os.path.join(SALIDA, "robots.txt"), "w",
            encoding="utf-8").write(chr(10).join(r) + chr(10))
    if cfg.get("adsense_pub"):
        io.open(os.path.join(SALIDA, "ads.txt"), "w", encoding="utf-8").write(
            "google.com, %s, DIRECT, f08c47fec0942fa0\n" % cfg["adsense_pub"])
    if cfg.get("dominio"):
        io.open(os.path.join(SALIDA, "CNAME"), "w", encoding="utf-8").write(
            cfg["dominio"] + "\n")
    io.open(os.path.join(SALIDA, ".nojekyll"), "w", encoding="utf-8").write("")

    print("\n  %d articulos + index, sitemap, robots -> %s" % (len(arts), SALIDA))

    if "--servir" in sys.argv:
        import http.server
        import socketserver
        os.chdir(SALIDA)
        print("  http://localhost:8000   (ctrl+c para parar)")
        socketserver.TCPServer(
            ("", 8000), http.server.SimpleHTTPRequestHandler).serve_forever()


if __name__ == "__main__":
    main()
