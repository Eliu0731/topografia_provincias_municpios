"""Relieve 3D de una provincia o de un municipio de RD con un recuadro pequeño que lo ubica, en 3D con Blender o en 2D rápido.

    import mapa_recuadro as mr
    mr.generar("Azua", tipo="2d")                                                     # la provincia, con el país en el recuadro
    mr.generar("Azua", tipo="2d", nivel="municipio", municipio="Padre Las Casas")     # el municipio, con su provincia en el recuadro
    mr.generar("Azua", tipo="3d", blender=mr.instalar_blender(), gpu=True)            # Blender/Cycles en la GPU

Dos versiones:
- «provincia»: el relieve de la provincia; en el recuadro, el país entero en gris con los límites provinciales, la provincia en rojo suave
  y su marco rojo.
- «municipio»: el relieve del municipio elegido; en el recuadro, su provincia en gris con los límites municipales, el municipio en rojo suave
  y su marco rojo.

Réplica en Python de 3d-elevation-inset-maps de Milos Popovic (R: ggplot2 + rayshader::plot_gg + render_highquality + magick):
- el relieve de la región en la paleta «Zissou 1» (hcl.colors), de la altura mínima a la máxima, con la leyenda «Elevación (m)» arriba a la izquierda;
- render con la luz de entorno del HDRI «Photo Studio Loft Hall» de Poly Haven más un sol del noroeste (light = TRUE), cámara casi cenital (phi = 87);
- el recuadro abajo a la derecha, como su mapa de Italia con Sicilia (el país en gris y el marco rojo de la región).
Si la esquina del recuadro tapa el mapa, se busca otra esquina libre o se pone al lado. Encima se pueden poner pueblos, picos, montañas y ríos
(capas.py, capas_geo.py). Se guarda solo la imagen PNG.
"""
import json, math, os, shutil, subprocess, sys, tarfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
Image.MAX_IMAGE_PIXELS = None
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import relieve as rl
import capas as cc
import municipios as mu

BLENDER_URL = "https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz"
FUENTES = {"Regular": "FiraSans-Regular.ttf", "Medium": "FiraSans-Medium.ttf", "Light": "FiraSans-Light.ttf"}
# HDRI del código de Milos para este mapa: «Photo Studio Loft Hall» de Poly Haven (CC0)
HDRI_URL = "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/photo_studio_loft_hall_2k.hdr"
MAX_VERTICES = 3.5e6
FONDOS = {"blanco": (255, 255, 255), "crema": (245, 240, 228), "gris claro": (231, 231, 228), "arena": (236, 226, 205),
          "gris oscuro": (44, 46, 50), "azul noche": (20, 29, 44), "negro": (12, 12, 14)}
ROJO = (226, 34, 34)
NIVELES = {"provincia": "Provincia (recuadro: el país)", "municipio": "Municipio (recuadro: su provincia)"}
ESQUINAS = {"auto": "automática (la más libre)", "ab_der": "abajo a la derecha (como Milos)", "ab_izq": "abajo a la izquierda",
            "ar_der": "arriba a la derecha", "ar_izq": "arriba a la izquierda"}


def fuente(peso, px):
    try: return ImageFont.truetype(os.path.join(AQUI, "fuentes", FUENTES.get(peso, FUENTES["Regular"])), max(8, int(px)))
    except Exception:
        try: return ImageFont.truetype("DejaVuSans.ttf", max(8, int(px)))
        except Exception: return ImageFont.load_default()


def tema(fondo=None, defecto="blanco"):
    """Colores del lienzo según el fondo: fondo, tinta (texto principal), suave (texto secundario) y gris del recuadro."""
    f = fondo if fondo not in (None, "", "auto") else defecto
    if isinstance(f, str):
        s = f.strip().lower()
        if s in FONDOS: rgb = FONDOS[s]
        elif s.startswith("#") and len(s) == 7: rgb = tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
        else:
            try:
                from matplotlib.colors import to_rgb
                rgb = tuple(int(round(255 * v)) for v in to_rgb(s))
            except Exception: raise ValueError(f"Fondo «{f}» no reconocido. Usa uno de {list(FONDOS)}, '#rrggbb' o (r, g, b).")
    else: rgb = tuple(int(v) for v in f)[:3]
    if 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] < 128:
        return dict(fondo=rgb, oscuro=True, tinta=(240, 238, 232), suave=(176, 172, 164), gris=(112, 112, 112), linea=rgb)
    return dict(fondo=rgb, oscuro=False, tinta=(20, 20, 20), suave=(90, 90, 90), gris=(204, 204, 204), linea=(255, 255, 255))


# ---------------------------------------------------------------- Blender
def instalar_blender(destino="blender_portable"):
    """Descarga Blender 4.2 LTS portable (Linux) y devuelve la ruta al ejecutable. Útil en Google Colab."""
    exe = os.path.join(destino, "blender-4.2.3-linux-x64", "blender")
    if os.path.exists(exe): return exe
    os.makedirs(destino, exist_ok=True); tar = os.path.join(destino, "b.tar.xz")
    subprocess.run(["curl", "-sL", "-o", tar, BLENDER_URL], check=True)
    with tarfile.open(tar) as t: t.extractall(destino)
    os.remove(tar); return exe


def _comando_blender(params, blender):
    script = os.path.join(AQUI, "render_bl.py")
    blender = blender or os.environ.get("BLENDER") or shutil.which("blender")
    if blender: return [blender, "-b", "--python", script, "--", params]
    try:
        import bpy  # noqa: F401
        return [sys.executable, script, params]
    except ImportError:
        raise SystemExit("No encuentro Blender. En Colab:  blender = instalar_blender()  y  generar(..., blender=blender).\n"
                         "En tu PC:  pip install bpy  o instala Blender y pasa blender=r'C:\\...\\blender.exe'.")


def bajar_hdri(carpeta="trabajo_recuadro", url=HDRI_URL):
    """Descarga el HDRI de iluminación (una vez; queda en caché). Devuelve la ruta, o None si no se pudo bajar."""
    destino = os.path.join(carpeta, "hdri", os.path.basename(url))
    if os.path.exists(destino) and os.path.getsize(destino) > 10000: return os.path.abspath(destino)
    try:
        import httpx
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        r = httpx.get(url, timeout=300, follow_redirects=True, headers=rl.UA); r.raise_for_status()
        open(destino, "wb").write(r.content); return os.path.abspath(destino)
    except Exception as e:
        print("  (no se pudo bajar el HDRI de Poly Haven:", repr(e)[:120], "; se usa solo la luz de sol)"); return None


def informar_dispositivo(salida_blender, pedida_gpu=False):
    lin = next((l for l in (salida_blender or "").splitlines() if l.startswith("DISPOSITIVO:")), None)
    disp = lin.split(":", 1)[1].strip() if lin else "desconocido (Blender no lo informó)"
    print(f"Render de Blender con: {disp}")
    if pedida_gpu and not disp.startswith("GPU"):
        print("AVISO: se pidió GPU pero Blender renderizó por CPU. Revisa que la sesión de Colab tenga GPU T4 y vuelve a ejecutar desde la celda 1.")
    return disp


# ---------------------------------------------------------------- datos
def preparar(provincia, dem="terrarium", res=None, trabajo="trabajo_recuadro", progreso=None, municipio=None, nivel="provincia"):
    """Zona del mapa grande (la provincia, o un municipio de ella con nivel="municipio"; sin nombre, el de mayor área), su rejilla y su DEM,
    y lo que lleva el recuadro: el país o la provincia, con sus límites internos."""
    P = progreso or (lambda f, t="": None)
    P(0.03, "Leyendo los límites de la provincia y sus municipios (IGN)…")
    res = int(res or rl.RES_DEM.get(str(dem), 30)); provincia = rl.nombre_oficial(provincia)
    gprov = rl.limite(provincia); prov = rl.bonito(provincia)
    if nivel == "municipio":
        muns = mu.lista(provincia)
        nm, km2, geom = mu.buscar(provincia, municipio)
        nombre = f"{rl.slug(provincia)}_{rl.slug(nm)}"
        texto = dict(titulo=nm, subtitulo=f"Provincia de {prov}" if rl._norm(nm) != rl._norm(prov) else "",
                     rot1=f"Provincia de {prov}", rot2=f"{nm} · {_num(km2)} km²")
        ctx, partes = gprov, [g for _, _, g in muns]
        desc = f"municipio {nm} ({_num(km2)} km²{', el de mayor área' if nm == muns[0][0] else ''}); recuadro: la provincia"
    else:
        from shapely.ops import unary_union
        provs = mu.provincias_geoms(); geom = gprov; km2 = gprov.area / 1e6; nombre = rl.slug(provincia)
        texto = dict(titulo=prov, subtitulo="", rot1="República Dominicana", rot2=f"{prov} · {_num(km2)} km²")
        ctx, partes = unary_union([g for _, g in provs]), [g for _, g in provs]
        desc = f"provincia ({_num(km2)} km²); recuadro: el país"
    R = rl.rejilla(geom, res)
    print(f"{texto['titulo']}: {R['W'] * R['RES'] / 1000:.0f}×{R['H'] * R['RES'] / 1000:.0f} km, rejilla {R['W']}×{R['H']} a {R['RES']:.0f} m; {desc}")
    frac = rl.mascara(geom, R); dentro = frac > 0.5
    P(0.08, f"Descargando el relieve ({rl.nombre_dem(dem)}; la primera vez tarda, luego queda en caché)…")
    z = rl.dem(R, dem, trabajo, nombre, progreso=P)
    z = limpiar_dem(z)
    v = z[dentro] if dentro.any() else z.ravel()
    # el remuestreo arrastra restos de esas celdas a sus vecinas: se recorta al 0,01 % más bajo
    lo, hi = float(np.percentile(v, 0.01)), float(np.nanmax(v))
    z = np.maximum(z, lo)
    print(f"alturas de {lo:.0f} a {hi:.0f} m")
    return dict(provincia=provincia, nivel=nivel, nombre=nombre, geom=geom, R=R, frac=frac, dentro=dentro, z=z, dem=dem, limites=(lo, hi),
                ctx=ctx, partes=partes, km2=km2, **texto)


def limpiar_dem(z, minimo=-60.0):
    """Quita huecos y valores imposibles del DEM (en las teselas Terrarium aparecen celdas de -10 000 m o más
    en la costa). En RD lo más bajo es el lago Enriquillo (unos -45 m), así que todo lo que esté por debajo de
    `minimo` o sea NaN se rellena con el valor válido más cercano."""
    from scipy import ndimage
    z = np.asarray(z, dtype="float32").copy()
    malo = ~np.isfinite(z) | (z < minimo)
    if malo.any() and (~malo).any():
        _, (iy, ix) = ndimage.distance_transform_edt(malo, return_indices=True)
        z[malo] = z[iy[malo], ix[malo]]
        print(f"DEM: {int(malo.sum())} celdas sin dato o imposibles rellenadas con el vecino válido")
    return z


def pretty(lo, hi, n=7):
    """Cortes «bonitos» como classInt::classIntervals(style = "pretty") / pretty() de R: pasos de 1, 2 o 5 × 10^k."""
    d = max(1e-9, (hi - lo) / n); p = 10 ** math.floor(math.log10(d))
    paso = next(m * p for m in (1, 2, 5, 10) if m * p >= d * 0.999)
    return np.arange(math.floor(lo / paso) * paso, math.ceil(hi / paso) * paso + paso / 2, paso)


def _redimensionar(a, w, h, metodo):
    return np.asarray(Image.fromarray(np.ascontiguousarray(a, dtype=np.float32), "F").resize((w, h), metodo), np.float32)


def _a_tamano(D, lado):
    """(z, frac, m/px) remuestreados para que el lado largo del mapa mida `lado` px."""
    R = D["R"]; f = lado / max(R["W"], R["H"]); w, h = max(2, round(R["W"] * f)), max(2, round(R["H"] * f))
    m = Image.BOX if f < 1 else Image.BICUBIC
    return _redimensionar(D["z"], w, h, m), np.clip(_redimensionar(D["frac"], w, h, Image.BOX if f < 1 else Image.BILINEAR), 0, 1), R["RES"] / f


def sombra(z, cs, azimut=315, altura=45, exag=2.0):
    """Sombreado (0..1) de la luz desde `azimut` (0 = norte, 315 = noroeste) a `altura` grados; el terreno llano vale sin(altura)."""
    gy, gx = np.gradient(z.astype(np.float32) * exag, cs)
    dx, dy = gx, -gy                                                        # filas hacia el sur: la pendiente hacia el norte es -gy
    a, e = math.radians(azimut), math.radians(altura)
    lx, ly, lz = math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)
    return np.clip((-dx * lx - dy * ly + lz) / np.sqrt(dx * dx + dy * dy + 1), 0, 1)


def colorear(z, cs, limites, paleta="zissou", sombreado=0.0, azimut=315):
    """Colores (float 0..255) de las alturas con la paleta, de la mínima a la máxima de la provincia; sombreado > 0 oscurece las laderas
    en sombra y aclara las que miran a la luz (para el 2D; en el 3D lo hace Blender)."""
    lo, hi = limites; L = rl.lut(paleta)
    t = np.clip((z - lo) / max(1e-6, hi - lo), 0, 1)
    rgb = L[np.round(t * (len(L) - 1)).astype(int)]
    if sombreado > 0:
        hs = sombra(ndi.gaussian_filter(z, 0.7), cs, azimut, 45, exag=2.0)
        f = np.clip(1 + sombreado * 1.25 * (hs - math.sin(math.radians(45))), 0.30, 1.22)
        rgb = np.clip(rgb * f[..., None], 0, 255)
    return rgb


def textura(D, lado, paleta="zissou", sombreado=0.0, azimut=315, extender=0):
    """Mapa del relieve (RGBA) de la provincia a `lado` px y sus m/px. extender > 0: los colores siguen hasta `extender` px fuera del
    límite (para las paredes del 3D) y la transparencia empieza allí."""
    z, frac, cs = _a_tamano(D, lado)
    if extender:
        fuera = frac < 0.5
        if fuera.any() and not fuera.all():
            z = z[tuple(ndi.distance_transform_edt(fuera, return_distances=False, return_indices=True))]
        alfa = np.clip(ndi.maximum_filter(frac, size=2 * int(extender) + 1), 0, 1)
    else: alfa = frac
    rgb = colorear(z, cs, D["limites"], paleta, sombreado, azimut)
    rgba = np.dstack([rgb.astype(np.uint8), (alfa * 255).astype(np.uint8)])
    return Image.fromarray(rgba, "RGBA"), cs


def _partes(g):
    return [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]


def contorno(img, geom, X0, Y1, m_px, color=ROJO, ancho=6, proyectar=None):
    """Dibuja el borde de `geom` (UTM) sobre la imagen RGBA, con X0, Y1 = esquina superior izquierda y m_px = metros por píxel."""
    P = proyectar or (lambda x, y: ((x - X0) / m_px, (Y1 - y) / m_px))
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(capa)
    for p in _partes(geom):
        for anillo in [p.exterior] + list(p.interiors):
            pts = [P(x, y) for x, y in np.asarray(anillo.coords)[:, :2]]
            if len(pts) > 1: dr.line(pts, fill=(255, 255, 255, 200), width=int(ancho * 2.2), joint="curve"); dr.line(pts, fill=color + (255,), width=int(ancho), joint="curve")
    return Image.alpha_composite(img.convert("RGBA"), capa)


# ---------------------------------------------------------------- recuadro (inset)
def _rasterizar(geoms, x0, y1, paso, w, h):
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    return rasterize([(g, 1) for g in geoms], out_shape=(h, w), transform=from_origin(x0, y1, paso, paso), fill=0, dtype="uint8").astype(bool)


def _rotulo_recuadro(D, ancho, S, T, etiqueta=True):
    """Texto bajo el recuadro: dónde está (el país o la provincia) y el nombre con su área."""
    if not etiqueta: return None
    l1, l2 = D["rot1"], D["rot2"]
    f1, f2 = fuente("Light", 46 * S), fuente("Medium", 58 * S)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    w = int(max(tmp.textlength(l1, font=f1), tmp.textlength(l2, font=f2)) + 10)
    h = int(150 * S)
    im = Image.new("RGBA", (max(ancho, w), h), (0, 0, 0, 0)); dr = ImageDraw.Draw(im)
    dr.text((im.width - 4, int(20 * S)), l1, font=f1, fill=T["suave"] + (255,), anchor="ra")
    dr.text((im.width - 4, int(78 * S)), l2, font=f2, fill=T["tinta"] + (255,), anchor="ra")
    return im


def recuadro_ubicacion(D, alto, S, T, etiqueta=True, ss=2):
    """Como el recuadro de Italia en el mapa de Milos: el país (o la provincia) en gris, con sus límites internos en blanco y su marco gris;
    la zona del mapa grande rellena de rojo suave y con su marco rojo. Devuelve una imagen RGBA."""
    g, gm = D["ctx"], D["geom"]
    x0, y0, x1, y1 = g.bounds; pad = 0.015 * max(x1 - x0, y1 - y0)
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    paso = (y1 - y0) / (alto * ss); w, h = max(2, int(round((x1 - x0) / paso))), int(alto * ss)
    fondo_ = _rasterizar([g], x0, y1, paso, w, h); sel = _rasterizar([gm], x0, y1, paso, w, h)
    a = np.zeros((h, w, 4), np.uint8)
    a[fondo_] = T["gris"] + (255,)
    tinte = np.array(ROJO, np.float32) * 0.35 + np.array(T["gris"], np.float32) * 0.65
    a[sel & fondo_] = tuple(int(v) for v in tinte) + (255,)
    im = Image.fromarray(a, "RGBA"); dr = ImageDraw.Draw(im)
    P = lambda x, y: ((x - x0) / paso, (y1 - y) / paso)
    lw = max(1, int(round((1.6 if D["nivel"] == "provincia" else 2.2) * S * ss)))
    for gg in D["partes"]:                                                       # límites internos finos en blanco
        for p in _partes(gg):
            dr.line([P(x, y) for x, y in np.asarray(p.exterior.coords)[:, :2]], fill=T["linea"] + (255,), width=lw)
    for p in _partes(g):
        dr.line([P(x, y) for x, y in np.asarray(p.exterior.coords)[:, :2]], fill=T["linea"] + (255,), width=2 * lw)
    m = max(1, int(round(5 * S * ss)))                                           # marco gris (linewidth = 1)
    dr.rectangle([m // 2, m // 2, w - 1 - m // 2, h - 1 - m // 2], outline=T["gris"] + (255,), width=m)
    bx0, by0, bx1, by1 = gm.bounds; q = m * 1.5                                    # marco rojo de la zona (linewidth = 1.5)
    (px0, py1), (px1, py0) = P(bx0, by0), P(bx1, by1)
    dr.rectangle([max(q / 2, px0 - q), max(q / 2, py0 - q), min(w - 1 - q / 2, px1 + q), min(h - 1 - q / 2, py1 + q)], outline=ROJO + (255,), width=int(q))
    im = im.resize((max(2, w // ss), alto), Image.LANCZOS)
    return _con_rotulo(im, _rotulo_recuadro(D, im.width, S, T, etiqueta))


def _con_rotulo(im, rot):
    if rot is None: return im
    W = max(im.width, rot.width); out = Image.new("RGBA", (W, im.height + rot.height), (0, 0, 0, 0))
    out.alpha_composite(im, (W - im.width, 0)); out.alpha_composite(rot, (W - rot.width, im.height)); return out


# ---------------------------------------------------------------- disposición y composición
def _metros_bonitos(objetivo):
    tramos = [50, 100, 250, 500, 1000, 1250, 2500, 5000, 10000, 12500, 25000]
    t = max([x for x in tramos if 4 * x <= objetivo] or [tramos[0]])
    return 4 * t, t


def _flecha_norte(dr, cx, y, r, S, tinta, fondo):
    g = max(2, int(3 * S)); cy = y + r
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=tinta, width=g)
    ap, ab = (cx, cy - 1.35 * r), (cx, cy + 0.85 * r); iz, de = (cx - 0.42 * r, cy + 0.85 * r), (cx + 0.42 * r, cy + 0.85 * r)
    dr.polygon([ap, iz, ab], fill=fondo, outline=tinta, width=g)
    dr.polygon([ap, ab, de], fill=tinta, outline=tinta, width=g)
    dr.text((cx, cy - 1.45 * r), "N", font=fuente("Regular", 62 * S), fill=tinta, anchor="ms")


def _leyenda_medidas(D, mh, S):
    lo, hi = D["limites"]; br = [b for b in pretty(lo, hi, 7) if lo - 1e-6 <= b <= hi + 1e-6]
    ft, fl = fuente("Regular", 64 * S), fuente("Regular", 54 * S)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    bw, bh = int(70 * S), int(min(max(0.24 * mh, 650 * S), 1200 * S))
    lw = int(max(tmp.textlength("Elevación (m)", font=ft), bw + 28 * S + max([tmp.textlength(_num(b), font=fl) for b in br] or [0])))
    return dict(br=br, ft=ft, fl=fl, bw=bw, bh=bh, w=lw + int(10 * S), h=bh + int(120 * S))


def _num(v): return f"{v:,.0f}".replace(",", " ")


def disposicion(mapa, m_px, D, recuadro, leyenda=True, norte=True, esquina="auto", S=None):
    """Dónde va cada pieza respecto al mapa (píxeles del mapa; negativas o más allá del borde = fuera del mapa, en una columna aparte).
    Ninguna pieza toca el relieve ni su sombra: se prueba primero cada esquina, luego posiciones a lo largo de los bordes, y si
    no hay hueco libre la pieza va fuera del relieve (el lienzo se amplía)."""
    mw, mh = mapa.size; S = S or max(mw, mh) / 4000.0
    mg = int(30 * S)
    # máscara del relieve y de su sombra visible, ampliada con un margen, y su imagen integral para medir cajas al instante
    al = np.asarray(mapa)[..., 3] > 25
    holgura = max(int(1.5 * mg), int(0.035 * max(mw, mh)))                     # aire mínimo entre una pieza y el relieve
    al = ndi.binary_dilation(al, iterations=holgura) if al.any() else al
    ii = np.zeros((mh + 1, mw + 1), np.int64); ii[1:, 1:] = al.astype(np.int64).cumsum(0).cumsum(1)

    def ocupa(b):
        x0, y0, x1, y1 = [int(round(v)) for v in b]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(mw, x1), min(mh, y1)
        if x1 <= x0 or y1 <= y0: return 0
        return int(ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0])

    def pisa(a, b): return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])

    def candidatos(w, h, esquinas):
        """Cajas de w×h pegadas al borde: primero las esquinas pedidas y luego, desde cada una, deslizándose por sus dos bordes."""
        paso = max(4, int(min(w, h) * 0.08)); vistos = set()
        for e in esquinas:
            x = 0 if e.endswith("izq") else mw - w; y = 0 if e.startswith("ar") else mh - h
            yield e, (x, y)
        for e in esquinas:
            x = 0 if e.endswith("izq") else mw - w; y = 0 if e.startswith("ar") else mh - h
            dx = paso if e.endswith("izq") else -paso; dy = paso if e.startswith("ar") else -paso
            for k in range(1, 1 + max(mw, mh) // paso):
                for c in ((x + k * dx, y), (x, y + k * dy)):
                    if 0 <= c[0] <= mw - w and 0 <= c[1] <= mh - h and c not in vistos:
                        vistos.add(c); yield e, c

    def buscar(w, h, esquinas, dentro):
        for e, (x, y) in candidatos(w, h, esquinas):
            b = (x, y, x + w, y + h)
            if ocupa(b) == 0 and not any(pisa(b, d) for d in dentro): return e, b
        return None

    out = dict(S=S, dentro=[])
    iw, ih = recuadro.size
    auto = esquina in (None, "", "auto")
    orden = ["ab_der", "ab_izq", "ar_der", "ar_izq"] if auto else [esquina]
    hallado = buscar(iw, ih, orden, [])
    if hallado:
        e, b = hallado; out["recuadro"] = (e, (b[0], b[1])); out["dentro"].append(b)
    else:                                                                       # no hay hueco libre: fuera del relieve, al lado del mapa
        lado = "izq" if (not auto and esquina.endswith("izq")) else "der"
        abajo = auto or not esquina.startswith("ar")
        y = mh - ih if abajo else 0
        out["recuadro"] = (f"fuera_{lado}", (mw + int(80 * S) if lado == "der" else -iw - int(80 * S), max(0, y)))
        out["recuadro_fuera"] = True
    if leyenda:
        L = _leyenda_medidas(D, mh, S); out["L"] = L
        h_l = buscar(L["w"] + mg, L["h"] + mg, ["ar_izq", "ar_der", "ab_izq", "ab_der"], out["dentro"])
        if h_l:
            e, b = h_l; out["dentro"].append(b)
            out["leyenda"] = (e, (b[0] + (mg if e.endswith("izq") else 0), b[1] + (mg if e.startswith("ar") else 0)))
        else: out["leyenda"] = ("fuera_izq", (-L["w"] - int(90 * S), int(40 * S)))
    if norte:
        nr = int(70 * S); total, tramo = _metros_bonitos(0.22 * mw * m_px); lp = tramo / m_px
        bw_, bh_ = int(4 * lp + 240 * S), int(2.6 * nr + 210 * S)
        out["N"] = dict(nr=nr, total=total, lp=lp, w=bw_, h=bh_)
        h_n = buscar(bw_ + mg, bh_ + mg, ["ab_izq", "ab_der", "ar_der", "ar_izq"], out["dentro"])
        if h_n:
            e, b = h_n; out["dentro"].append(b)
            out["norte"] = (e, (b[0] + (mg if e.endswith("izq") else 0), b[1]))
        else: out["norte"] = ("fuera_abajo", (0, mh + int(60 * S)))
    return out


def dibujar_leyenda(dr, img, x, y, D, L, paleta, T):
    lo, hi = D["limites"]; S = L["bh"] / max(1, L["bh"])
    dr.text((x, y), "Elevación (m)", font=L["ft"], fill=T["tinta"], anchor="la")
    by = y + int(L["ft"].size * 1.45); bw, bh = L["bw"], L["bh"]
    lut = rl.lut(paleta); t = np.linspace(1, 0, bh)
    grad = lut[np.round(t * (len(lut) - 1)).astype(int)][:, None, :].repeat(bw, 1)
    img.paste(Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8)), (int(x), int(by)))
    dr = ImageDraw.Draw(img)
    for b in L["br"]:
        yy = by + (1 - (b - lo) / max(1e-6, hi - lo)) * (bh - 1)
        dr.line([(x, yy), (x + bw * 0.22, yy)], fill=(255, 255, 255), width=max(1, bw // 18))       # marcas blancas como guide_colorbar
        dr.line([(x + bw * 0.78, yy), (x + bw, yy)], fill=(255, 255, 255), width=max(1, bw // 18))
        dr.text((x + bw + L["fl"].size * 0.5, yy), _num(b), font=L["fl"], fill=T["tinta"], anchor="lm")
    return dr


def componer(mapa, m_px, D, disp, recuadro, titulo, subtitulo, pie, paleta, fondo=None, encima=None):
    """Lienzo final: el mapa con la leyenda, el recuadro, norte y escala donde diga `disp`, el título arriba y los créditos abajo."""
    T = tema(fondo); S = disp["S"]; mw, mh = mapa.size
    pad = int(150 * S)
    piezas = [(0, 0, mw, mh)]
    rx, ry = disp["recuadro"][1]; piezas.append((rx, ry, rx + recuadro.width, ry + recuadro.height))
    if "leyenda" in disp:
        lx, ly = disp["leyenda"][1]; piezas.append((lx, ly, lx + disp["L"]["w"], ly + disp["L"]["h"]))
    if "norte" in disp:
        nx, ny = disp["norte"][1]; piezas.append((nx, ny, nx + disp["N"]["w"], ny + disp["N"]["h"]))
    X0 = min(p[0] for p in piezas); Y0 = min(p[1] for p in piezas); X1 = max(p[2] for p in piezas); Y1 = max(p[3] for p in piezas)
    top = int((260 + (100 if subtitulo else 0)) * S) if titulo else int(120 * S)
    izq = pad - X0; arr = top - Y0
    CW = int(X1 - X0 + 2 * pad); CH = int(Y1 - Y0 + top + int(170 * S))
    img = Image.new("RGBA", (CW, CH), T["fondo"] + (255,))
    img.alpha_composite(mapa, (int(izq), int(arr)))
    if encima is not None: img.alpha_composite(encima, (int(izq), int(arr)))
    img.alpha_composite(recuadro, (int(izq + rx), int(arr + ry)))
    img = img.convert("RGB"); dr = ImageDraw.Draw(img)
    if titulo:
        cxm = izq + mw / 2
        dr.text((cxm, 90 * S), titulo, font=fuente("Regular", 120 * S), fill=T["tinta"], anchor="mt")
        if subtitulo: dr.text((cxm, 90 * S + 160 * S), subtitulo, font=fuente("Light", 58 * S), fill=T["suave"], anchor="mt")
    if "leyenda" in disp:
        dr = dibujar_leyenda(dr, img, izq + lx, arr + ly, D, disp["L"], paleta, T)
    if "norte" in disp:
        N = disp["N"]; bx, by = izq + nx, arr + ny
        _flecha_norte(dr, bx + N["nr"] + 10 * S, by + 0.6 * N["nr"] + 50 * S, N["nr"], S, T["tinta"], T["fondo"])
        sy, sh = by + N["h"] - 110 * S, 32 * S
        for k in range(4):
            dr.rectangle([bx + k * N["lp"], sy, bx + (k + 1) * N["lp"], sy + sh], fill=T["tinta"] if k % 2 == 0 else T["fondo"], outline=T["tinta"], width=max(2, int(3 * S)))
        et = f"{N['total'] / 1000:g} km" if N["total"] >= 1000 else f"{N['total']} m"
        dr.text((bx + 4 * N["lp"] + 22 * S, sy + sh / 2), et, font=fuente("Regular", 52 * S), fill=T["tinta"], anchor="lm")
    tam = 44
    while tam > 22 and dr.textlength(pie, font=fuente("Light", tam * S)) > CW - 2 * pad: tam -= 1
    dr.text((CW - pad, CH - 60 * S), pie, font=fuente("Light", tam * S), fill=T["suave"], anchor="rs")
    return img


def _textos(D, titulo, subtitulo, autor, extras=()):
    titulo = D["titulo"] if titulo is None else titulo
    subtitulo = D["subtitulo"] if subtitulo is None else subtitulo
    pie = (f"Fuente: {rl.nombre_dem(D['dem'])}" + "".join(f"; {e}" for e in extras) + f" | Límites: {rl.FUENTE_LIMITE}"
           + (f" | {autor}" if autor else "") + f" | {rl.INSPIRACION}")
    return titulo, subtitulo, pie


# ---------------------------------------------------------------- 3D
def _malla(D, max_vertices=None):
    max_vertices = max_vertices or MAX_VERTICES; R = D["R"]; f = math.sqrt(max_vertices / (R["W"] * R["H"]))
    wm = max(2, int(round((R["W"] - 1) * min(f, 3.0))) + 1)
    hm = max(2, int(round((R["H"] - 1) * (wm - 1) / (R["W"] - 1))) + 1)
    rr, cc_ = np.meshgrid(np.linspace(0, R["H"] - 1, hm), np.linspace(0, R["W"] - 1, wm), indexing="ij")
    csx = (R["W"] - 1) * R["RES"] / (wm - 1); csy = (R["H"] - 1) * R["RES"] / (hm - 1)
    zs = ndi.gaussian_filter(D["z"], 0.8)
    z = ndi.map_coordinates(zs, [rr, cc_], order=1, mode="nearest").astype(np.float32)
    fr = ndi.map_coordinates(D["frac"], [rr, cc_], order=1, mode="nearest").astype(np.float32)
    return z, fr, csx, csy


def mapa_3d(D, trabajo, paleta="zissou", azimut=315, sombreado=0.0, lado_textura=4000, ancho=2400, muestras=32, gpu=False, blender=None,
            factor=1.0, phi=87, luz="hdri", hdri=None, render_existente=None, sobre_textura=None):
    """Render de Blender (Cycles) del relieve continuo de la provincia, como plot_gg + render_highquality en el código de Milos.
    sobre_textura(img, X0, Y1, m_px) dibuja ríos o el borde del municipio sobre la textura. Devuelve (RGBA recortado, m/px, proyectar)."""
    carp = os.path.abspath(os.path.join(trabajo, D["nombre"] + "_bl")); os.makedirs(carp, exist_ok=True)
    R = D["R"]; lo, hi = D["limites"]
    z, fr, csx, csy = _malla(D)
    dentro = fr > 0.5
    base = lo - 0.04 * max(100.0, hi - lo)
    Lm = max(R["W"], R["H"]) * R["RES"]
    ex = float(np.clip(0.10 * Lm / max(100.0, hi - lo), 1.0, 30.0)) * factor
    hz = np.where(dentro, z, base); hz = ((hz - base) * ex).astype(np.float32)
    np.save(f"{carp}/height.npy", hz)
    ext = max(2, int(round(2.5 * max(csx, csy) / (Lm / lado_textura))))
    tex, cs_t = textura(D, lado_textura, paleta, sombreado, azimut, extender=ext)
    if sobre_textura: tex = sobre_textura(tex, R["X0"], R["Y1"], cs_t)
    tex.save(f"{carp}/color.png")
    hm, wm = hz.shape; sp, cp = math.sin(math.radians(phi)), math.cos(math.radians(phi))
    zona = ndi.binary_dilation(dentro, iterations=2)
    yy = (hm - 1 - np.arange(hm))[:, None] * csy; xx = np.arange(wm)[None, :] * csx
    sy = yy * sp + hz * cp
    xs_z = np.broadcast_to(xx, hz.shape)[zona]; sy_z = sy[zona]
    sx0, sx1 = float(xs_z.min()), float(xs_z.max()); sy0, sy1 = float(sy_z.min()), float(sy_z.max())
    sy0 -= 0.02 * (sy1 - sy0)
    mrg = 0.04 * max(sx1 - sx0, sy1 - sy0)
    FW, FH = (sx1 - sx0) + 2 * mrg, (sy1 - sy0) + 2 * mrg
    rx = int(ancho) if FW >= FH else int(round(ancho * FW / FH)); ry = int(round(rx * FH / FW))
    cxs, cys = (sx0 + sx1) / 2, (sy0 + sy1) / 2
    m_px = FW / rx
    if luz == "hdri" and not hdri: hdri = bajar_hdri(trabajo)
    print(f"3D: exageración ×{ex:.1f}, cámara a {phi:g}°; luz: {'HDRI ' + os.path.basename(hdri) + ' + sol' if hdri else f'sol desde {azimut:g}°'}; "
          f"malla {wm}×{hm}; render {rx}×{ry} px, {muestras} muestras")
    out_png = f"{carp}/render.png"
    par = dict(carpeta=carp, salida=out_png, csx=csx, csy=csy, muestras=muestras, gpu=gpu, suave=True, suelo_z=-0.002 * Lm,
               azimut=azimut, elevacion_sol=45, sol=3.0, ambiente=0.6, rugosidad=0.95, especular=0.02,
               camara=dict(phi=phi, ortho=max(FW, FH), cx=cxs, cy=cys, distancia=4 * Lm + 10 * float(hz.max()), rx=rx, ry=ry))
    if hdri: par.update(hdri=hdri, hdri_fuerza=0.9, hdri_giro=0, con_sol=True, sol=2.4)
    json.dump(par, open(f"{carp}/params.json", "w"))
    if render_existente: out_png = render_existente
    else:
        r = subprocess.run(_comando_blender(f"{carp}/params.json", blender), capture_output=True, text=True)
        if r.returncode or not os.path.exists(out_png):
            print(r.stdout[-1500:], r.stderr[-2500:]); raise SystemExit("falló el render de Blender")
        informar_dispositivo(r.stdout, gpu)
    rimg = Image.open(out_png).convert("RGBA")
    a = np.asarray(rimg).copy(); al = a[..., 3].astype(np.float32) / 255; hh, ww = al.shape; m = int(0.04 * max(hh, ww))
    ramp = lambda n: np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / max(1, m), 0, 1) ** 2
    al = np.where(al > 0.95, al, np.clip((al - 0.012) / 0.988, 0, 1) * ramp(hh)[:, None] * ramp(ww)[None, :])
    a[..., 3] = (al * 255).astype(np.uint8)
    ys_, xs_ = np.nonzero(al > 0.03); mg = int(0.01 * max(hh, ww)); oy = ox = 0
    if len(xs_):
        oy, ox = max(0, ys_.min() - mg), max(0, xs_.min() - mg)
        a = a[oy:ys_.max() + mg + 1, ox:xs_.max() + mg + 1]
    Xc0 = R["X0"] + R["RES"] / 2; Yc_top = R["Y1"] - R["RES"] / 2; Yc_bot = Yc_top - (hm - 1) * csy
    zfun = lambda X, Y: float(ndi.map_coordinates(hz, [[(Yc_top - Y) / csy], [(X - Xc0) / csx]], order=1, mode="nearest")[0])

    def proyectar(X, Y):
        x, y = X - Xc0, Y - Yc_bot; s_y = y * sp + zfun(X, Y) * cp
        return (x - (cxs - FW / 2)) / m_px - ox, ((cys + FH / 2) - s_y) / m_px - oy
    return Image.fromarray(a, "RGBA"), m_px, proyectar


# ---------------------------------------------------------------- alturas de los picos
PICOS_DEM = "terrarium"


def altura_dem(D, trabajo="trabajo_recuadro", radio=1000.0, fuente_dem=PICOS_DEM):
    """altura(x, y) -> metros: lo más alto de AWS Terrarium a menos de `radio` m del punto (la cumbre junto al pico de GeoNames);
    altura.cumbre(x, y) -> (metros, x, y) dice además dónde está, para poner ahí el triángulo (igual que en hidrologia_3D)."""
    R = D["R"]; c = {}
    r = max(1, int(round(radio / R["RES"])))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]; disco = (xx * xx + yy * yy) <= r * r

    def rejilla_z():
        if "z" not in c:
            if D.get("dem") == fuente_dem: c["z"] = D["z"]
            else:
                try: c["z"] = np.asarray(rl.dem(R, fuente_dem, trabajo, D["nombre"]), np.float32)
                except Exception as e:
                    print(f"  (alturas de picos: no se pudo leer {rl.nombre_dem(fuente_dem)}: {repr(e)[:80]}; se usa el DEM del relieve)"); c["z"] = D["z"]
        return c["z"]

    def cumbre(x, y):
        z = rejilla_z()
        cx = int((x - R["X0"]) / R["RES"]); cy = int((R["Y1"] - y) / R["RES"])
        if not (0 <= cx < z.shape[1] and 0 <= cy < z.shape[0]): return None
        ya, xa = max(0, cy - r), max(0, cx - r)
        v = z[ya:cy + r + 1, xa:cx + r + 1]
        m = disco[ya - (cy - r):ya - (cy - r) + v.shape[0], xa - (cx - r):xa - (cx - r) + v.shape[1]] & np.isfinite(v)
        if not m.any(): return None
        i, j = np.unravel_index(np.argmax(np.where(m, v, -np.inf)), v.shape)
        return float(v[i, j]), R["X0"] + (xa + j + 0.5) * R["RES"], R["Y1"] - (ya + i + 0.5) * R["RES"]

    def altura(x, y):
        c_ = cumbre(x, y); return c_[0] if c_ else None
    altura.cumbre = cumbre
    return altura


# ---------------------------------------------------------------- todo junto
def generar(provincia, tipo="3d", dem="terrarium", res=None, nivel="provincia", municipio=None, esquina="auto", tam_recuadro=0.36,
            etiqueta=True, paleta="zissou", sombreado=0.8, azimut=315, titulo=None, subtitulo=None, autor=None, fondo="blanco",
            leyenda=True, norte=True, lado=4000, ancho=2400, muestras=32, gpu=False, blender=None, factor=1.0, phi=87, luz="hdri",
            pueblos=0, picos=0, montanas=0, rios=False, carpeta="salidas_recuadro", trabajo="trabajo_recuadro", carpeta_datos="datos_capas",
            progreso=None, mostrar=True, render_existente=None):
    """Genera el mapa y devuelve [imagen PNG].
    tipo: "3d" (Blender/Cycles) o "2d" (rápido). dem: "terrarium" (AWS, como elevatr de Milos), "cop30" o "gem15".
    nivel: "provincia" (el relieve de la provincia; en el recuadro, el país) o "municipio" (el relieve de `municipio`, o del de mayor área
    si no se da; en el recuadro, su provincia). esquina: "auto", "ab_der", "ab_izq", "ar_der" o "ar_izq". tam_recuadro: alto del recuadro
    respecto al mapa. etiqueta: texto bajo el recuadro. titulo / subtitulo: None = automáticos; "" = sin ellos.
    paleta: ver relieve.PALETAS ("zissou" = Milos). sombreado: luces y sombras del 2D (0 = colores planos). Solo 3D: factor de exageración,
    phi (inclinación de la cámara; 87 como Milos), luz ("hdri" = HDRI + sol como Milos, o "sol").
    Capas: pueblos (cuántos), picos (cuántos, con su altura), montanas (cuántas sierras), rios (sí/no)."""
    P = progreso or (lambda f, t="": None)
    autor = autor or rl.AUTOR
    os.makedirs(carpeta, exist_ok=True)
    D = preparar(provincia, dem, res, trabajo, P, municipio, nivel)
    fnt = lambda negrita, px: fuente("Medium" if negrita else "Regular", px)
    hay = cc.hay_capas(pueblos, picos, montanas, rios, False)
    extras = cc.fuentes_capas(pueblos, picos, montanas, rios, False) if hay else []
    T = tema(fondo)
    if tipo == "2d":
        P(0.45, "Coloreando el relieve…")
        mapa, m_px = textura(D, lado, paleta, sombreado, azimut)
        X0, Y1 = D["R"]["X0"], D["R"]["Y1"]; proyectar = None
        # recorte al contenido, con un margen
        a = np.asarray(mapa)[..., 3]; ys_, xs_ = np.nonzero(a > 10); mg = int(0.02 * max(mapa.size))
        if len(xs_):
            c0, r0 = max(0, xs_.min() - mg), max(0, ys_.min() - mg)
            mapa = mapa.crop((c0, r0, min(mapa.width, xs_.max() + mg + 1), min(mapa.height, ys_.max() + mg + 1)))
            X0, Y1 = X0 + c0 * m_px, Y1 - r0 * m_px
        sal = os.path.join(carpeta, f"{nivel}_{D['nombre']}_2d.png")
    else:
        def sobre_textura(tex, X0_, Y1_, m_tex):
            u = max(tex.size) / 4000.0
            if rios: tex = cc.dibujar(tex, D["geom"], X0_, Y1_, m_tex, u, fnt, carpeta_datos, D["nombre"], 0, 0, 0, True, False, que="fondo")
            return tex
        P(0.40, "Preparando la textura y renderizando con Blender (GPU)…" if gpu else "Preparando la textura y renderizando con Blender…")
        mapa, m_px, proyectar = mapa_3d(D, trabajo, paleta, azimut, sombreado * 0.3, lado_textura=max(lado, 2 * ancho), ancho=ancho,
                                        muestras=muestras, gpu=gpu, blender=blender, factor=factor, phi=phi, luz=luz,
                                        render_existente=render_existente, sobre_textura=(sobre_textura if rios else None))
        X0 = Y1 = 0
        sal = os.path.join(carpeta, f"{nivel}_{D['nombre']}_3d.png")
    S = max(mapa.size) / 4000.0
    P(0.80, "Armando el recuadro del país…" if nivel == "provincia" else "Armando el recuadro de la provincia…")
    alto0 = int(max(300 * S, tam_recuadro * mapa.height))
    for escala in (1.0, 0.85, 0.72):                                             # si no cabe sin tocar el relieve, se prueba un poco más chico
        alto = int(alto0 * escala)
        ins = recuadro_ubicacion(D, alto, S, T, etiqueta)
        if ins.width > 0.55 * mapa.width:                                        # recuadros muy anchos (el país): que no pase de medio mapa
            ins = recuadro_ubicacion(D, int(alto * 0.55 * mapa.width / ins.width), S, T, etiqueta)
        disp = disposicion(mapa, m_px, D, ins, leyenda, norte, esquina, S)
        if not disp.get("recuadro_fuera"): break
    if disp.get("recuadro_fuera"):                                               # va fuera del relieve: a su tamaño normal
        ins = recuadro_ubicacion(D, alto0, S, T, etiqueta)
        if ins.width > 0.55 * mapa.width: ins = recuadro_ubicacion(D, int(alto0 * 0.55 * mapa.width / ins.width), S, T, etiqueta)
        disp = disposicion(mapa, m_px, D, ins, leyenda, norte, esquina, S)
    encima = None
    if pueblos or picos or montanas or (rios and tipo == "2d"):
        P(0.85, "Dibujando pueblos, picos, montañas y ríos…")
        ocupado = [tuple(b) for b in disp["dentro"]]
        if tipo == "2d":
            encima = cc.dibujar(Image.new("RGBA", mapa.size, (0, 0, 0, 0)), D["geom"], X0, Y1, m_px, S, fnt, carpeta_datos, D["nombre"],
                                pueblos, picos, montanas, rios, False, altura=altura_dem(D, trabajo), ocupado=ocupado)
        else:
            encima = cc.dibujar(Image.new("RGBA", mapa.size, (0, 0, 0, 0)), D["geom"], 0, 0, m_px, S, fnt, carpeta_datos, D["nombre"],
                                pueblos, picos, montanas, False, False, que="rotulos", proyectar=proyectar, altura=altura_dem(D, trabajo),
                                ocupado=ocupado)
    P(0.92, "Componiendo leyenda, recuadro, norte, escala y créditos…")
    t, st, pie = _textos(D, titulo, subtitulo, autor, extras)
    img = componer(mapa, m_px, D, disp, ins, t, st, pie, paleta, fondo, encima)
    img.save(sal, optimize=False); print("listo:", sal, img.size)
    if mostrar:
        try:
            from IPython.display import display; display(img.resize((img.width // 4, img.height // 4), Image.LANCZOS))
        except Exception: pass
    P(1.0, "Listo"); return [sal]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("provincia"); ap.add_argument("--tipo", default="2d", choices=["2d", "3d"])
    ap.add_argument("--nivel", default="provincia", choices=list(NIVELES)); ap.add_argument("--municipio")
    ap.add_argument("--dem", default="terrarium"); ap.add_argument("--esquina", default="auto", choices=list(ESQUINAS)); ap.add_argument("--tam", type=float, default=0.36)
    ap.add_argument("--paleta", default="zissou", choices=list(rl.PALETAS))
    ap.add_argument("--sombreado", type=float, default=0.8); ap.add_argument("--fondo", default="blanco"); ap.add_argument("--lado", type=int, default=4000)
    ap.add_argument("--gpu", action="store_true"); ap.add_argument("--blender"); ap.add_argument("--ancho", type=int, default=2400)
    ap.add_argument("--muestras", type=int, default=32); ap.add_argument("--factor", type=float, default=1.0); ap.add_argument("--phi", type=float, default=87)
    ap.add_argument("--luz", default="hdri", choices=["hdri", "sol"]); ap.add_argument("--titulo")
    ap.add_argument("--pueblos", type=int, default=0); ap.add_argument("--picos", type=int, default=0); ap.add_argument("--montanas", type=int, default=0)
    ap.add_argument("--rios", action="store_true")
    a = ap.parse_args()
    generar(a.provincia, a.tipo, a.dem, nivel=a.nivel, municipio=a.municipio, esquina=a.esquina, tam_recuadro=a.tam,
            paleta=a.paleta, sombreado=a.sombreado, fondo=a.fondo, lado=a.lado, ancho=a.ancho, muestras=a.muestras, gpu=a.gpu, blender=a.blender,
            factor=a.factor, phi=a.phi, luz=a.luz, titulo=a.titulo, mostrar=False, pueblos=a.pueblos, picos=a.picos, montanas=a.montanas, rios=a.rios)
