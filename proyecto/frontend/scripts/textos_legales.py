"""Pasa los Word de docs/ a los textos legales que muestra Zarpi.

    python proyecto/frontend/scripts/textos_legales.py

Escribe src/shared/legal/textos/*.json. El texto se copia tal cual: aquí solo se
reconoce qué es título, subtítulo, lista o tabla. Los pocos arreglos que se le
hacen al Word están en ARREGLOS, con su motivo; si el Word ya los trae
corregidos, el script falla y hay que quitar ese arreglo.
"""
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
RAIZ = Path(__file__).resolve().parents[3]
DESTINO = RAIZ / "proyecto/frontend/src/shared/legal/textos"

ARREGLOS = {
    "terminos": [
        # El Word trae el espacio por llenar.
        ("[incluir enlace definitivo]", "https://zarpi.co/#contacto"),
        # El Word corta esta frase a la mitad («solicitar inform»).
        ("restringir temporalmente el contenido, solicitar inform", "restringir temporalmente el contenido."),
    ],
}

NOMBRES = {"Zarpi importaciones": "Zarpi Importaciones", "zarpi": "Zarpi", "epayco": "Epayco"}


def texto(p):
    return "".join(
        (t.text or "") if t.tag == W + "t" else (" " if t.tag in (W + "tab", W + "br") else "")
        for t in p.iter()
    ).strip()


def leer(nombre):
    """[(tipo, contenido)] con tipo «p», «li» o «tabla»."""
    raiz = ET.fromstring(zipfile.ZipFile(RAIZ / "docs" / nombre).read("word/document.xml"))
    salida = []
    for e in raiz.find(W + "body"):
        if e.tag == W + "tbl":
            salida.append(("tabla", [[" ".join(texto(p) for p in c.iter(W + "p")) for c in f.iter(W + "tc")]
                                     for f in e.iter(W + "tr")]))
        elif e.tag == W + "p" and texto(e):
            estilo = e.find(f"{W}pPr/{W}pStyle")
            vineta = e.find(f"{W}pPr/{W}numPr") is not None or (
                estilo is not None and (estilo.get(W + "val") or "").lower().startswith("lista"))
            salida.append(("li" if vineta else "p", re.sub(r"\s+", " ", texto(e))))
    return salida


def titulo_limpio(t):
    """Quita el número (la página numera sola) y baja las mayúsculas sostenidas."""
    t = re.sub(r"^\d+\.\s*", "", t).rstrip(".")
    if not t.isupper():
        return t
    return re.sub("|".join(NOMBRES), lambda m: NOMBRES[m[0]], t.capitalize())


def es_subtitulo(t):
    if re.match(r"^\d+\.\d+\.\s", t) or re.match(r"^[a-d]\. Zarpi", t):
        return True
    return len(t) <= 90 and not re.search(r"[.:;]$", t)


def secciones(lineas):
    salida, parte = [], None
    for tipo, t in lineas:
        if tipo != "tabla" and t.startswith("PARTE "):
            parte = re.sub(r"^(PARTE [IVX]+)\. (.*)$", lambda m: f"Parte {m[1][6:]}. {titulo_limpio(m[2])}", t)
            continue
        if tipo != "tabla" and re.match(r"^\d+\.\s", t) and len(t) < 110:
            salida.append({"titulo": titulo_limpio(t), "bloques": []})
            if parte:
                salida[-1]["parte"], parte = parte, None
            continue
        bloques = salida[-1]["bloques"]
        if tipo == "tabla":
            bloques.append({"tabla": t})
        elif tipo == "li":
            if not bloques or not isinstance(bloques[-1], list):
                bloques.append([])
            bloques[-1].append(t)
        elif es_subtitulo(t):
            bloques.append({"subtitulo": t})
        else:
            bloques.append(t)
    return salida


def arreglar(clave, lineas):
    for viejo, nuevo in ARREGLOS.get(clave, []):
        assert sum(viejo in t for tipo, t in lineas if tipo != "tabla") == 1, f"Ya no hace falta: {viejo!r}"
        lineas = [(tipo, t if tipo == "tabla" else t.replace(viejo, nuevo)) for tipo, t in lineas]
    return lineas


def desde(lineas, patron, hasta=None):
    i = next(n for n, (k, t) in enumerate(lineas) if k != "tabla" and re.match(patron, t))
    j = next((n for n, (k, t) in enumerate(lineas) if n > i and k != "tabla" and re.match(hasta, t)),
             len(lineas)) if hasta else len(lineas)
    return lineas[i:j]


def guardar(nombre, datos):
    (DESTINO / f"{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{nombre}: {len(datos)} secciones")


if __name__ == "__main__":
    terminos = arreglar("terminos", leer("Zarpi - Terminos y Condiciones.docx"))
    guardar("terminos", secciones(desde(terminos, r"PARTE I\.")))
    guardar("politica-datos", secciones(desde(leer("Zarpi - Politica de Tratamiento de Datos y Privacidad.docx"), r"1\. ")))
    # Del Manual solo es pública la Política de Cookies (capítulo 15): el resto
    # son reglas internas. Cada numeral 15.x pasa a ser una sección.
    manual = desde(leer("Zarpi - Manual de Tratamiento de Datos.docx"), r"15\. POL", r"16\. DEC")[1:]
    guardar("cookies", secciones([(k, re.sub(r"^15\.(\d+\.)", r"\1", t) if k != "tabla" else t) for k, t in manual]))

    # La versión que se muestra y la que se guarda al aceptar deben ser la misma.
    ts = (RAIZ / "proyecto/frontend/src/shared/legal/empresa.ts").read_text(encoding="utf-8")
    py = (RAIZ / "proyecto/backend/services/documentos_legales.py").read_text(encoding="utf-8")
    web = {k: (v, *map(int, d.split("-"))) for k, v, d in
           re.findall(r'(\w+): \{ version: "([^"]+)", desde: "([^"]+)"', ts)}
    api = {k: (v, int(a), int(m), int(d)) for k, v, a, m, d in
           re.findall(r'"(\w+)": Version\("([^"]+)", date\((\d+), (\d+), (\d+)\)\)', py)}
    assert web and web == api, f"Las versiones no coinciden:\n  web {web}\n  api {api}"
