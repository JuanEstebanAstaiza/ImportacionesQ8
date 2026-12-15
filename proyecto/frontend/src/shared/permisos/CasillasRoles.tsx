import { ROLES_EQUIPO, type RolEquipo } from "./permisos";

/**
 * «¿Qué puede hacer?»: varios roles suman. El administrador ya lo puede todo, así
 * que al marcarlo los demás quedan incluidos.
 */
export function CasillasRoles({ roles, onCambiar, error }: {
  roles: RolEquipo[];
  onCambiar: (roles: RolEquipo[]) => void;
  error?: string;
}) {
  const esAdmin = roles.includes("administrador");

  function alternar(rol: RolEquipo) {
    if (rol === "administrador") onCambiar(esAdmin ? [] : ["administrador"]);
    else onCambiar(roles.includes(rol) ? roles.filter((r) => r !== rol) : [...roles, rol]);
  }

  return (
    <fieldset aria-describedby={error ? "error-roles" : undefined}>
      <legend className="text-sm font-medium">¿Qué puede hacer?</legend>
      <div className="mt-2 divide-y divide-border rounded-lg border border-border">
        {ROLES_EQUIPO.map(({ clave, nombre, detalle }) => {
          const incluido = esAdmin && clave !== "administrador";
          return (
            <label key={clave} className={`flex items-start gap-3 px-3 py-2.5 ${incluido ? "opacity-60" : "cursor-pointer hover:bg-muted/50"}`}>
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 accent-primary"
                checked={incluido || roles.includes(clave)}
                disabled={incluido}
                onChange={() => alternar(clave)}
              />
              <span>
                <span className="block text-sm font-medium">{nombre}</span>
                <span className="block text-xs text-muted-foreground">{detalle}</span>
              </span>
            </label>
          );
        })}
      </div>
      {error && <p id="error-roles" role="alert" className="mt-1.5 text-xs text-destructive">{error}</p>}
    </fieldset>
  );
}
