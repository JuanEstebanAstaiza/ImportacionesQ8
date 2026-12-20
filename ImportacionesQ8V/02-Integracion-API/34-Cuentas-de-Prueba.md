---
tags: [api, admin, pruebas]
actualizado: 2026-12-20
---

# Cuentas de prueba

La marca va solo en la **persona** (`usuarios.es_prueba`) o en la **empresa** (`importadores.es_prueba`, que cubre a todo
su equipo). Lo que crearon es de prueba *por relación*: no hay columna en solicitudes, órdenes ni lotes, así que marcar o
quitar la marca también afecta lo que ya existía. Nada se borra y la cuenta sigue activa.

| Ruta | Qué hace |
|---|---|
| `GET /admin/usuarios?prueba=true\|false` | Lista solo las de prueba o solo las reales |
| `GET /admin/usuarios/{id}/prueba`, `GET /admin/importadores/{id}/prueba` | Cuánto deja de contar: `{solicitudes, propuestas, operaciones, lotes}` |
| `PUT` en las mismas rutas, `{"es_prueba": true}` | Marca o quita. Solo `admin`. Una cuenta del equipo de Zarpi responde 400 |

- Todo pasa por `services/cuentas_prueba.py`. El equipo de Zarpi ve todo, con la etiqueta «Prueba».
- Una cuenta de prueba **solo ve y cotiza** con otras de prueba, y al revés: directorio, dirigidas (404), abiertas y
  asignación manual (409), catálogos, Tendencias, Demanda, Liquidaciones, Maquilas y reseñas.
- Métricas, comisiones y correos masivos cuentan solo lo real.
- La franja fija sale de `cuenta_prueba` en `/usuarios/me` (`AppHeader.tsx`).
- La migración `20261220_0075` marca de entrada IMPORTADORA PRUEBA y el comprador PRUEBA. Las demás se marcan en
  Admin › Usuarios y Admin › Empresas.

Pruebas: `tests/test_cuentas_prueba.py`.
