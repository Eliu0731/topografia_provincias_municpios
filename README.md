# Relieve 3D de provincias y municipios con recuadro – República Dominicana

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Eliu0731/topografia_provincias_municpios/blob/main/topografia_provincias_municpios_colab.ipynb)

Mapa del **relieve** de la República Dominicana con un **recuadro pequeño** que dice dónde está, en **dos versiones**:

1. **Provincia**: el relieve de la provincia y, en el recuadro, el **país completo** con la provincia marcada en rojo.
2. **Municipio**: el relieve del **municipio que elijas** y, en el recuadro, **su provincia** con el municipio marcado en rojo.

Los límites son los oficiales del IGN. Sigue el mismo diseño de trabajo que [hidrologia_3D](https://github.com/Eliu0731/hidrologia_3D) y [masterrelieve3d](https://github.com/Eliu0731/masterrelieve3d): un cuaderno de Colab con un solo panel (con barra de progreso), Blender en GPU T4, capas a elegir y créditos con el autor.

Es una réplica en Python de «3D elevation inset maps» de Milos Popovic ([3d-elevation-inset-maps](https://github.com/milos-agathon/3d-elevation-inset-maps)), escrito en R con `geodata`, `elevatr`, `ggplot2`, `rayshader` y `magick`.

Lo que se copia de Milos:
- **Relieve** de AWS Terrarium (el mismo origen que `elevatr`), con la paleta **Zissou 1** (`hcl.colors`), cortes «bonitos» y la leyenda **«Elevación (m)»** arriba a la izquierda.
- **3D**: la textura se pone sobre la malla del relieve y se renderiza con Cycles, con la cámara **casi cenital (87°)**, sombra proyectada sobre el fondo y la luz del **HDRI «Photo Studio Loft Hall»** de Poly Haven (CC0) más un sol suave.
- **Recuadro**: la región de contexto en gris con sus límites internos en blanco, la selección en rojo y un **marco rojo** alrededor, en una esquina del mapa.

Lo que se añade:
- Bajo el recuadro, el **nombre y el área** de lo que se muestra (medida en metros, EPSG:32619, sobre el límite del IGN).
- En la versión municipio, la lista trae los municipios de la provincia ordenados por área (el primero es el de mayor área) y el subtítulo dice la provincia.
- La **esquina** se elige sola para no tapar el relieve; si ninguna está libre, el recuadro va al lado del mapa.
- **Norte y escala**, título, subtítulo y fondo a elegir.
- **Capas** sobre el mapa: pueblos, picos (con su altura tomada del relieve, sin rótulos encimados), montañas y ríos.
- Créditos: «@elisaurysuárez | Inspirado en Milos Popovic» y las fuentes de datos.

Hay dos tipos de mapa:
- **3D con Blender** (`mapa_recuadro.generar(..., tipo="3d")`): usa la GPU de la sesión.
- **2D rápido** (`mapa_recuadro.generar(..., tipo="2d")`): en segundos y sin GPU.

## Uso

En Colab: abre el cuaderno con el botón de arriba, ejecuta las celdas 1 y 2, y genera desde el panel de la celda 3. Arriba del panel eliges la **Versión** (Provincia o Municipio). Al terminar se descarga solo la imagen PNG.

Desde la línea de comandos:

```bash
python mapa_recuadro.py "Azua" --nivel provincia --tipo 2d
python mapa_recuadro.py "La Vega" --nivel municipio --municipio "Jarabacoa" --tipo 3d --gpu
```

Sin `--municipio`, la versión municipio usa el de mayor área de la provincia.

## Municipio de mayor área de cada provincia

Es el que sale primero en la lista de la versión municipio.

| Provincia | Municipio | km² |
|---|---|---|
| Azua | Padre Las Casas | 570 |
| Baoruco | Tamayo | 440 |
| Barahona | Enriquillo | 359 |
| Dajabón | Restauración | 279 |
| Distrito Nacional | Distrito Nacional | 91 |
| Duarte | San Francisco de Macorís | 760 |
| El Seibo | El Seibo | 1 344 |
| Elías Piña | Pedro Santana | 546 |
| Espaillat | Gaspar Hernández | 369 |
| Hato Mayor | Hato Mayor | 646 |
| Hermanas Mirabal | Salcedo | 177 |
| Independencia | Jimaní | 540 |
| La Altagracia | Higüey | 2 016 |
| La Romana | La Romana | 271 |
| La Vega | Constanza | 850 |
| María Trinidad Sánchez | Nagua | 543 |
| Monseñor Nouel | Bonao | 688 |
| Monte Cristi | Guayubín | 831 |
| Monte Plata | Bayaguana | 869 |
| Pedernales | Pedernales | 1 058 |
| Peravia | Baní | 620 |
| Puerto Plata | Puerto Plata | 503 |
| Samaná | Samaná | 409 |
| San Cristóbal | Villa Altagracia | 428 |
| San José de Ocoa | San José de Ocoa | 486 |
| San Juan | San Juan | 1 723 |
| San Pedro de Macorís | Los Llanos | 441 |
| Sánchez Ramírez | Cotuí | 653 |
| Santiago | San José de Las Matas | 1 515 |
| Santiago Rodríguez | San Ignacio de Sabaneta | 803 |
| Santo Domingo | Santo Domingo Norte | 387 |
| Valverde | Mao | 414 |

El Distrito Nacional tiene un solo municipio.

## Datos

- Límites de provincias y municipios: IGN (`provincias.gpkg`, `municipios.gpkg`).
- Relieve: AWS Terrarium (SRTM y otros), Copernicus GLO-30 o GEM-15 de Google. Las celdas sin dato de la costa se rellenan con el valor válido más cercano.
- Pueblos, picos y montañas: GeoNames. Ríos: OpenStreetMap.
- HDRI: «Photo Studio Loft Hall», Poly Haven (CC0).
- Fuentes tipográficas: Fira Sans (OFL) en `fuentes/`.

## Archivos

- `topografia_provincias_municpios_colab.ipynb`: el cuaderno con el panel.
- `panel_recuadro.py`: el panel (ipywidgets).
- `mapa_recuadro.py`: el mapa, el recuadro, la leyenda y el 3D.
- `municipios.py`: los municipios de cada provincia y su área.
- `relieve.py`, `gem15.py`: límites y relieve (compartidos con los otros repositorios).
- `capas.py`, `capas_geo.py`: pueblos, picos, montañas y ríos.
- `render_bl.py`: la escena de Blender.
