---
tags: [api, contenido, videos]
fecha: 2026-12-20
---
# Videos de Zarpi

Un espacio por lugar, que el admin cambia en **Contenido › Videos** (`/admin/contenido/inicio`) sin tocar código.

| Lugar | Dónde se ve |
|---|---|
| `inicio` | Inicio público, «Cómo funciona», con «Cotiza gratis» y «Ver importadoras» |
| `importadoras` | Página pública `/importadoras` |
| `panel_comprador` | Solicitudes del comprador, hasta su primera solicitud, y «Ver cómo ▶» junto a «Nueva solicitud» |
| `dashboard_importadora` | Panel y Expediente, mientras falten documentos |
| `operar_importadora` | Panel de la importadora aprobada y «Ver cómo ▶» en Solicitudes |

## API
- `GET /videos` (pública): solo los lugares encendidos con enlace. Devuelve `embed_url` y portada por encuadre.
- `GET /videos/admin`, `PUT /videos/admin/{lugar}` (admin): guarda quién hizo el último cambio.

## Reglas
- Tabla `videos_zarpi` (migración 0078), una fila por lugar. Los archivos viven en YouTube, Vimeo o Bunny, nunca en el servidor.
- El reproductor se arma en `services/videos_zarpi.py` con el identificador validado; no se incrusta otra página.
- 9:16 en celular y 16:9 en computador (desde 768 px). Si solo hay una versión, sale esa.
- No arranca solo: se ve la portada y el reproductor se pide al tocarla. Sin portada subida se usa la de YouTube.
- Si el video no existe o tarda más de 15 s, sale «No pudimos cargar el video» con el paso a los textos.
- Bunny avisa «ready» cuando el video existe; si no existe carga un «404» sin avisar, y por eso se espera el aviso.
- Con el video del inicio apagado, «Cómo funciona» queda solo en texto, como antes.
- «Ocultar» se recuerda en el navegador.

Frontend: `shared/videos/` (`ReproductorVideo`, `TarjetaVideo`, `VerComo`), `pages/public/{ComoFuncionaVideo,ParaImportadoras}.tsx`, `features/admin/VideosZarpi.tsx`.
