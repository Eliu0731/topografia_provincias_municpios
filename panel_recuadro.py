"""Panel interactivo (ipywidgets) para Colab con dos versiones del mapa de relieve, en 3D o en 2D, al estilo de «3D elevation inset maps»
de Milos Popovic: la provincia con un recuadro pequeño que la ubica en el país, o el municipio elegido con un recuadro de su provincia.

    import panel_recuadro as pr
    pr.mostrar()

No hace falta ninguna cuenta. Relieve: AWS Terrarium (como Milos), Copernicus GLO-30 o GEM-15. Límites de provincias y municipios: IGN.
Blender usa siempre la GPU cuando la sesión la tiene; sin GPU, el 3D se detiene antes de instalar Blender salvo que se marque «Permitir CPU»."""
import os, sys, subprocess, time, traceback
AQUI_ = os.path.dirname(os.path.abspath(__file__))
# Que los demás módulos se lean siempre de esta copia del repositorio y no de una versión vieja que quedó en memoria
# (por ejemplo, de otro repositorio con módulos del mismo nombre clonado antes en la misma sesión de Colab).
if sys.path[:1] != [AQUI_]: sys.path.insert(0, AQUI_)
for _m in ("relieve", "municipios", "mapa_recuadro", "gem15", "capas", "capas_geo", "render_bl"):
    sys.modules.pop(_m, None)

DEMS = {"SRTM / AWS Terrarium (~20 m, como Milos)": "terrarium", "Copernicus GLO-30 (30 m)": "cop30", "GEM-15 de Google (15 m, más detalle)": "gem15"}
# calidad -> (lado de la textura o del mapa en px, ancho del render 3D en px, muestras de Cycles)
CALIDAD_3D = {"borrador (1800 px, 16 muestras)": (4000, 1800, 16), "buena (3000 px, 32 muestras)": (6000, 3000, 32), "alta (3600 px, 40 muestras)": (7200, 3600, 40)}
CALIDAD_2D = {"pantalla (3000 px)": (3000, 0, 0), "buena (4000 px)": (4000, 0, 0), "impresión (6000 px)": (6000, 0, 0)}
FONDOS_PANEL = [("blanco (como Milos)", "blanco"), ("crema", "crema"), ("gris claro", "gris claro"), ("arena", "arena"),
                ("gris oscuro", "gris oscuro"), ("azul noche", "azul noche"), ("negro", "negro"), ("color propio…", "propio")]
TAMANOS = [("pequeño", 0.28), ("mediano (como Milos)", 0.36), ("grande", 0.45)]


def nombre_gpu():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
    except Exception: return None


COMO_PONER_GPU = "Entorno de ejecución → Cambiar tipo de entorno → Acelerador de hardware: GPU T4 → Guardar"
MSG_SIN_GPU = ("Esta sesión de Colab no tiene GPU y el mapa 3D usa Blender, que por CPU tarda muchísimo más. "
               f"Cambia a GPU: {COMO_PONER_GPU}, y vuelve a ejecutar desde la celda 1. "
               "Si de verdad quieres seguir por CPU, marca «Permitir CPU» en el panel y vuelve a generar. El tipo «2D rápido» no necesita GPU.")


def generar_una(provincia, tipo="3d", dem="terrarium", calidad=None, nivel="provincia", municipio=None, esquina="auto", tam_recuadro=0.36,
                etiqueta=True, paleta="zissou", sombreado=0.8, azimut=315, titulo=None, subtitulo=None, autor=None, fondo="blanco",
                leyenda=True, norte=True, factor=1.0, phi=87, luz="hdri", pueblos=0, picos=0, montanas=0, rios=False,
                progreso=None, blender=None, gpu=None, carpeta="salidas_recuadro", trabajo="trabajo_recuadro", carpeta_datos="datos_capas"):
    """Genera UN mapa y devuelve [imagen PNG]. tipo: "3d" (Blender) o "2d" (rápido). gpu=None: Blender usa la GPU si la sesión la tiene."""
    import mapa_recuadro as mr
    if gpu is None: gpu = bool(nombre_gpu())
    lado, ancho, muestras = (CALIDAD_3D.get(calidad, (4000, 1800, 16)) if tipo == "3d" else CALIDAD_2D.get(calidad, (4000, 0, 0)))
    return mr.generar(provincia, tipo, dem, nivel=nivel, municipio=municipio, esquina=esquina, tam_recuadro=tam_recuadro,
                      etiqueta=etiqueta, paleta=paleta, sombreado=sombreado, azimut=azimut, titulo=titulo, subtitulo=subtitulo,
                      autor=autor, fondo=fondo, leyenda=leyenda, norte=norte, lado=lado, ancho=ancho or 1800, muestras=muestras or 16,
                      gpu=gpu, blender=blender, factor=factor, phi=phi, luz=luz, pueblos=pueblos, picos=picos, montanas=montanas, rios=rios,
                      carpeta=carpeta, trabajo=trabajo, carpeta_datos=carpeta_datos, progreso=progreso, mostrar=False)


def mostrar(carpeta="salidas_recuadro"):
    import ipywidgets as W
    from IPython.display import display, Image as IPImage, clear_output
    import relieve as rl, municipios as mu, mapa_recuadro as mr
    estado = dict(blender=None, gpu=nombre_gpu())
    est = {"description_width": "130px"}; ancho = lambda: W.Layout(width="460px")          # un Layout propio por control
    titulo_caja = lambda t: W.HTML(f"<b style='font:13px sans-serif'>{t}</b>")
    gris = lambda t: W.HTML(f"<span style='font:11px sans-serif;color:#777'>{t}</span>")
    tb_ver = W.ToggleButtons(options=[("Provincia", "provincia"), ("Municipio", "municipio")], description="Versión",
                             style={"description_width": "130px", "button_width": "150px"})
    lbl_ver = W.HTML("")
    dd_prov = W.Dropdown(options=rl.provincias(), description="Provincia", layout=ancho(), style=est)
    dd_mun = W.Dropdown(options=[], description="Municipio", layout=ancho(), style=est)
    lbl_mun = gris("La lista va del municipio más grande al más pequeño (área medida sobre el límite del IGN).")
    caja_mun = W.VBox([dd_mun, lbl_mun])

    def llenar_municipios(_=None):
        try:
            muns = mu.lista(dd_prov.value)
            ops = [(f"{n} · {mr._num(k)} km²" + (" (el de mayor área)" if i == 0 else ""), n) for i, (n, k, _g) in enumerate(muns)]
            dd_mun.options = ops; dd_mun.value = ops[0][1] if ops else None
        except Exception as e:
            dd_mun.options = []; print("No se pudieron leer los municipios:", str(e)[:300])
    dd_prov.observe(llenar_municipios, names="value")
    tb_tipo = W.ToggleButtons(options=[("3D (Blender)", "3d"), ("2D rápido", "2d")], description="Tipo",
                              style={"description_width": "130px", "button_width": "150px"})
    dd_dem = W.Dropdown(options=list(DEMS.items()), value="terrarium", description="Relieve (DEM)", layout=ancho(), style=est)
    dd_cal = W.Dropdown(options=list(CALIDAD_3D), description="Calidad", layout=ancho(), style=est)
    # recuadro
    dd_esq = W.Dropdown(options=[(v, k) for k, v in mr.ESQUINAS.items()], value="auto", description="Esquina", layout=ancho(), style=est)
    dd_tam = W.Dropdown(options=TAMANOS, value=0.36, description="Tamaño", layout=ancho(), style=est)
    cb_etq = W.Checkbox(value=True, description="Nombre y área bajo el recuadro", indent=False)
    caja_rec = W.VBox([titulo_caja("Recuadro"), dd_esq, dd_tam, cb_etq,
                       gris("«Automática» busca la esquina donde el recuadro no tapa el mapa; si ninguna está libre, lo pone al lado.")])
    # relieve
    dd_pal = W.Dropdown(options=[(v, k) for k, v in rl.NOMBRES_PALETA.items()], value="zissou", description="Paleta", layout=ancho(), style=est)
    sl_som = W.FloatSlider(value=0.8, min=0.0, max=1.5, step=0.1, description="Sombreado", readout_format=".1f", layout=ancho(), style=est)
    sl_az = W.IntSlider(value=315, min=0, max=355, step=5, description="Luz desde (°)", layout=ancho(), style=est)
    cb_ley = W.Checkbox(value=True, description="Leyenda «Elevación (m)»", indent=False)
    cb_norte = W.Checkbox(value=True, description="Norte y escala", indent=False)
    caja_relieve = W.VBox([titulo_caja("Relieve"), dd_pal, sl_som, sl_az, gris("315 = noroeste (0 norte, 90 este, 180 sur, 270 oeste)"),
                           W.HBox([cb_ley, cb_norte])])
    # solo 3D
    sl_fac = W.FloatSlider(value=1.0, min=0.25, max=3.0, step=0.25, description="Exageración", readout_format=".2f", layout=ancho(), style=est)
    sl_phi = W.IntSlider(value=87, min=30, max=90, step=1, description="Cámara (°)", layout=ancho(), style=est)
    dd_luz = W.Dropdown(options=[("HDRI «Photo Studio Loft Hall» + sol (como Milos)", "hdri"), ("Solo sol, desde el mismo lado que el sombreado", "sol")],
                        value="hdri", description="Luz del 3D", layout=ancho(), style=est)
    caja_3d = W.VBox([titulo_caja("3D"), sl_fac, sl_phi, dd_luz, gris("Cámara 87° = casi cenital, como Milos; bájala (p. ej. 60°) para ver más el relieve de lado.")])
    # textos y fondo
    dd_fondo = W.Dropdown(options=FONDOS_PANEL, value="blanco", description="Fondo", layout=ancho(), style=est)
    cp_fondo = W.ColorPicker(value="#faf9f3", description="Color propio", concise=False, layout=W.Layout(width="300px", display="none"), style=est)
    dd_fondo.observe(lambda _: setattr(cp_fondo.layout, "display", "" if dd_fondo.value == "propio" else "none"), names="value")
    t_tit = W.Text(value="", description="Título", placeholder="vacío = el nombre de la provincia o del municipio", layout=ancho(), style=est)
    t_sub = W.Text(value="", description="Subtítulo", placeholder="vacío = ninguno (en el municipio, «Provincia de …»)", layout=ancho(), style=est)
    t_aut = W.Text(value="", description="Elaboración", placeholder=f"vacío = {rl.AUTOR}", layout=ancho(), style=est)
    # capas
    cb_pueblos = W.Checkbox(value=False, description="Pueblos", indent=False); cb_picos = W.Checkbox(value=False, description="Picos", indent=False)
    cb_mont = W.Checkbox(value=False, description="Montañas", indent=False); cb_rios = W.Checkbox(value=False, description="Ríos", indent=False)
    n_pue = W.BoundedIntText(value=6, min=1, max=20, description="cuántos", layout=W.Layout(width="150px"), style={"description_width": "60px"})
    n_pic = W.BoundedIntText(value=4, min=1, max=15, description="cuántos", layout=W.Layout(width="150px"), style={"description_width": "60px"})
    capas_caja = W.VBox([titulo_caja("Capas"), gris("Sobre el mapa, en 2D y en 3D. Pueblos, picos (con su altura tomada del relieve) y montañas de "
                                                    "GeoNames; ríos de OpenStreetMap. Se descargan una vez por provincia y se añaden a los créditos."),
                         W.HBox([cb_pueblos, n_pue, cb_picos, n_pic]), W.HBox([cb_mont, cb_rios])])
    cb_cpu = W.Checkbox(value=False, description="Permitir CPU (mucho más lento)", indent=False)
    cb_desc = W.Checkbox(value=True, description="Descargar al terminar", indent=False)
    html_gpu = W.HTML(f"<span style='font:12px sans-serif;color:#2a7'><b>GPU detectada: {estado['gpu']}</b>. Blender la usará.</span>" if estado["gpu"] else
                      "<span style='font:12px sans-serif;color:#b00'><b>Sin GPU en esta sesión.</b> El 3D se detendrá antes de empezar. "
                      f"Para usar la GPU: {COMO_PONER_GPU}, y vuelve a ejecutar desde la celda 1. Para seguir por CPU a propósito, marca «Permitir CPU».</span>")
    b_gen = W.Button(description="Generar mapa", button_style="primary", icon="map", layout=W.Layout(width="200px"))
    barra = W.FloatProgress(value=0, min=0, max=1, description="Progreso", bar_style="info", layout=W.Layout(width="540px"), style=est)
    etq = W.HTML("<span style='font:12px sans-serif;color:#555'>En espera</span>")
    out = W.Output()
    hist = W.Dropdown(options=[], description="Ya generados", layout=W.Layout(width="540px"), style=est)
    b_redesc = W.Button(description="Descargar", icon="download", layout=W.Layout(width="130px"))

    def prog(f, t=""):
        barra.value = max(0.0, min(1.0, f)); etq.value = f"<span style='font:12px sans-serif;color:#333'><b>{int(barra.value * 100)} %</b> · {t}</span>"

    def cambia_version(_=None):
        es_mun = tb_ver.value == "municipio"
        caja_mun.layout.display = "" if es_mun else "none"
        lbl_ver.value = ("<span style='font:12px sans-serif;color:#555'>" + ("El relieve del <b>municipio</b> que elijas; en el recuadro pequeño, "
                         "su provincia con el municipio marcado." if es_mun else "El relieve de la <b>provincia</b>; en el recuadro pequeño, "
                         "el país completo con la provincia marcada.") + "</span>")
    tb_ver.observe(cambia_version, names="value"); cambia_version()

    def cambia_tipo(_):
        es3d = tb_tipo.value == "3d"
        dd_cal.options = list(CALIDAD_3D if es3d else CALIDAD_2D)
        dd_cal.value = "borrador (1800 px, 16 muestras)" if es3d else "buena (4000 px)"
        html_gpu.layout.display = "" if es3d else "none"
        caja_3d.layout.display = "" if es3d else "none"
        cb_cpu.layout.display = "" if es3d and not estado["gpu"] else "none"
    tb_tipo.observe(cambia_tipo, names="value"); cambia_tipo(None)

    def descargar(arch):
        try:
            from google.colab import files
            for a in arch:
                if os.path.exists(a): files.download(a)
        except ImportError: print("(fuera de Colab: los archivos quedan en", os.path.abspath(carpeta), ")")

    def refrescar_hist():
        hist.options = sorted(f for f in os.listdir(carpeta) if f.endswith(".png") and not f.startswith("_")) if os.path.isdir(carpeta) else []

    def generar(_):
        b_gen.disabled = True; barra.bar_style = "info"; prog(0.0, "Iniciando…")
        with out:
            clear_output(); prov, tipo, t0 = dd_prov.value, tb_tipo.value, time.time()
            if tipo == "3d" and not estado["gpu"] and not cb_cpu.value:          # se detiene antes de instalar Blender
                barra.bar_style = "warning"; barra.value = 0
                etq.value = "<span style='font:12px sans-serif;color:#b00'><b>Detenido: no hay GPU.</b> Cambia a GPU T4, marca «Permitir CPU» o usa «2D rápido».</span>"
                print(MSG_SIN_GPU); b_gen.disabled = False; return
            try:
                if tipo == "3d" and estado.get("blender") is None:
                    prog(0.01, "Instalando Blender (una sola vez por sesión, ≈1 min)…")
                    print("Instalando Blender (una sola vez por sesión, ≈1 min)…"); estado["blender"] = mr.instalar_blender()
                es_mun = tb_ver.value == "municipio"
                print(f"Generando el mapa {'3D' if tipo == '3d' else '2D'} de " + (f"{dd_mun.value} (provincia {dd_prov.label})…" if es_mun else f"la provincia {dd_prov.label}…"))
                fondo = cp_fondo.value if dd_fondo.value == "propio" else dd_fondo.value
                arch = generar_una(prov, tipo, dd_dem.value, dd_cal.value, nivel=tb_ver.value, municipio=(dd_mun.value if es_mun else None),
                                   esquina=dd_esq.value, tam_recuadro=dd_tam.value, etiqueta=cb_etq.value, paleta=dd_pal.value,
                                   sombreado=sl_som.value, azimut=sl_az.value, titulo=t_tit.value.strip() or None, subtitulo=t_sub.value.strip() or None,
                                   autor=t_aut.value.strip() or None, fondo=fondo, leyenda=cb_ley.value, norte=cb_norte.value,
                                   factor=sl_fac.value, phi=sl_phi.value, luz=dd_luz.value,
                                   pueblos=(n_pue.value if cb_pueblos.value else 0), picos=(n_pic.value if cb_picos.value else 0),
                                   montanas=(3 if cb_mont.value else 0), rios=cb_rios.value,
                                   progreso=prog, blender=estado["blender"], gpu=bool(estado["gpu"]), carpeta=carpeta)
                from PIL import Image
                Image.MAX_IMAGE_PIXELS = None
                im = Image.open(arch[0]); im.thumbnail((1300, 1300)); vp = os.path.join(carpeta, "_vista.jpg"); im.convert("RGB").save(vp, quality=90); display(IPImage(vp))
                print(f"Listo en {(time.time() - t0) / 60:.1f} min: {', '.join(os.path.basename(a) for a in arch)}")
                refrescar_hist(); barra.bar_style = "success"; prog(1.0, f"Listo en {(time.time() - t0) / 60:.1f} min")
                if cb_desc.value: descargar(arch[:1])                                  # solo la imagen PNG
            except BaseException as e:
                if isinstance(e, KeyboardInterrupt): raise
                barra.bar_style = "danger"; etq.value = "<span style='font:12px sans-serif;color:#b00'>Falló (ver detalle abajo)</span>"
                print("Falló:", str(e)[:600] if isinstance(e, SystemExit) else repr(e)[:400])
                if not isinstance(e, SystemExit): traceback.print_exc()
        b_gen.disabled = False
    b_gen.on_click(generar)

    def redescargar(_):
        with out:
            if hist.value: descargar([os.path.join(carpeta, hist.value)])
    b_redesc.on_click(redescargar); refrescar_hist(); llenar_municipios()
    panel = W.VBox([W.HTML("<h3>Relieve 3D de provincias y municipios con recuadro</h3><div style='font:12px sans-serif;color:#555'>Elige la versión, "
                           "la provincia (y el municipio, en la versión municipio), el tipo de mapa y las capas que quieras, y pulsa "
                           "<b>Generar mapa</b>. Puedes repetir las veces que quieras.</div>"),
                    tb_ver, lbl_ver, dd_prov, caja_mun, tb_tipo, dd_dem, dd_cal, caja_rec, caja_relieve, caja_3d, dd_fondo, cp_fondo, t_tit, t_sub, t_aut,
                    capas_caja, html_gpu, W.HBox([cb_cpu, cb_desc]), b_gen, barra, etq, out, W.HBox([hist, b_redesc])])
    display(panel)
    return dict(version=tb_ver, provincia=dd_prov, municipio=dd_mun, tipo=tb_tipo, dem=dd_dem, calidad=dd_cal, generar=generar, panel=panel,
                recuadro=dict(esquina=dd_esq, tamano=dd_tam, etiqueta=cb_etq),
                relieve=dict(paleta=dd_pal, sombreado=sl_som, azimut=sl_az, leyenda=cb_ley, norte=cb_norte),
                estilo=dict(exageracion=sl_fac, camara=sl_phi, luz=dd_luz, fondo=dd_fondo, color_propio=cp_fondo),
                textos=dict(titulo=t_tit, subtitulo=t_sub, autor=t_aut),
                capas=dict(pueblos=cb_pueblos, n_pueblos=n_pue, picos=cb_picos, n_picos=n_pic, montanas=cb_mont, rios=cb_rios))
