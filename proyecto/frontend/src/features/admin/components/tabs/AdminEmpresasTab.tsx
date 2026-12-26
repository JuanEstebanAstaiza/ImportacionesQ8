import type { RefObject } from "react";
import type { BackendImporter } from "@/services/business.service";
import { CeldaPrueba, SelectorPrueba, pasaFiltroPrueba, type FiltroPrueba } from "@/features/admin/CuentaPrueba";

type CompanyUiDetails = { nit: string; telefono: string; direccion: string; email_contacto: string };

function leerPerfilPublico(company: BackendImporter, ...claves: string[]): string {
  const perfil = company.perfil_publico;
  if (!perfil || typeof perfil !== "object") return "";
  for (const clave of claves) {
    const valor = (perfil as Record<string, unknown>)[clave];
    if (typeof valor === "string" && valor.trim()) return valor.trim();
  }
  return "";
}

export interface AdminEmpresasTabProps {
  sectionRef: RefObject<HTMLElement | null>;
  companies: BackendImporter[];
  ownerEmailByCompanyId: Record<string, string>;
  companyUiDetails: Record<string, CompanyUiDetails>;
  isLoading: boolean;
  onToggleCompanyStatus: (company: BackendImporter) => void;
  onOpenVerificationFile: (companyId: string) => void;
  filtroPrueba: FiltroPrueba;
  onFiltroPruebaChange: (filtro: FiltroPrueba) => void;
  onCambiarPrueba: (company: BackendImporter) => void;
}

export function AdminEmpresasTab({ sectionRef, companies, ownerEmailByCompanyId, companyUiDetails, isLoading, onToggleCompanyStatus, onOpenVerificationFile, filtroPrueba, onFiltroPruebaChange, onCambiarPrueba }: AdminEmpresasTabProps) {
  const visibles = companies.filter((c) => pasaFiltroPrueba(filtroPrueba, c.es_prueba));
  return (
    <section ref={sectionRef} className="space-y-4 scroll-mt-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-white p-4 shadow-sm">
        <div>
          <p className="text-base font-semibold">Empresas / Importadores</p>
          <p className="text-sm text-muted-foreground">Crea empresas importadoras y revisa su información administrativa principal.</p>
        </div>
        <SelectorPrueba valor={filtroPrueba} onChange={onFiltroPruebaChange} />
        {/*
        <button
          type="button"
          onClick={() => setShowCompanyModal(true)}
          className="rounded-lg px-3 py-2 text-sm font-medium bg-primary dark:bg-accent !text-white dark:!text-black hover:!bg-primary dark:hover:!bg-accent hover:opacity-80 disabled:opacity-60"
        >
          + Crear Empresa
        </button>
        */}
      </div>

      <div className="overflow-x-auto rounded-xl border border-border bg-white shadow-sm">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-muted/50 text-xs uppercase tracking-wide text-muted-foreground">
            <tr>
              <th className="px-4 py-3">Empresa</th>
              <th className="px-4 py-3">NIT / RUT</th>
              <th className="px-4 py-3">Contacto</th>
              <th className="px-4 py-3">País principal</th>
              <th className="px-4 py-3">Estado</th>
              <th className="px-4 py-3">Verificada</th>
              <th className="px-4 py-3">Prueba</th>
              {/* Fija a la derecha: la tabla ya no corta «Acciones» (revisión 9 dic). */}
              <th className="sticky right-0 bg-muted px-4 py-3 text-right shadow-[-6px_0_6px_-6px_rgba(0,0,0,0.15)] dark:bg-card">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {visibles.map((company) => (
              
            <tr key={company.id} className="border-t border-border hover:!bg-primary/8 dark:hover:!bg-accent/8">
              <td className="px-4 py-3">
                <div className="font-medium text-foreground">
                  {company.nombre_empresa}
                </div>
                <div className="text-xs text-muted-foreground">
                  {company.especialidad_producto.join(", ") || "General"}
                </div>
                <div className="text-xs text-muted-foreground">
                  Cuenta dueña: {ownerEmailByCompanyId[company.id] || "No disponible"}
                </div>
              </td>

              <td className="px-4 py-3 text-muted-foreground">
                {company.nit || leerPerfilPublico(company, "nit") || companyUiDetails[company.id]?.nit || "—"}
              </td>

              <td className="px-4 py-3 text-xs text-muted-foreground">
                <div className="max-w-[220px] truncate">
                  {leerPerfilPublico(company, "email", "email_contacto") ||
                    companyUiDetails[company.id]?.email_contacto ||
                    ownerEmailByCompanyId[company.id] ||
                    "—"}
                </div>
                <div>
                  {leerPerfilPublico(company, "phone", "telefono") ||
                    companyUiDetails[company.id]?.telefono ||
                    "—"}
                </div>
                <div className="max-w-[220px] truncate">
                  {leerPerfilPublico(company, "address", "direccion") ||
                    companyUiDetails[company.id]?.direccion ||
                    ""}
                </div>
              </td>

              <td className="px-4 py-3 text-muted-foreground">
                {company.paises_origen[0] || "N/A"}
              </td>

              <td className="px-4 py-3">
                <span
                  className={`rounded-full px-2 py-1 text-xs font-medium ${
                    company.estado === "activo"
                      ? "bg-emerald-100 text-emerald-700 dark:!bg-accent/20"
                      : "bg-slate-100 text-slate-700 dark:!bg-accent/20"
                  }`}
                >
                  {company.estado || "activo"}
                </span>
              </td>

              <td className="px-4 py-3 text-muted-foreground">
                {company.verificado ? "Sí" : "No"}
              </td>

              <td className="px-4 py-3">
                <CeldaPrueba esPrueba={company.es_prueba} nombre={company.nombre_empresa} onCambiar={() => onCambiarPrueba(company)} />
              </td>

              <td className="sticky right-0 bg-white px-4 py-3 shadow-[-6px_0_6px_-6px_rgba(0,0,0,0.15)] dark:bg-card">
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      onToggleCompanyStatus(company);
                    }}
                    className="rounded-md border border-border px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
                  >
                    {company.estado === "inactivo" ? "Activar" : "Desactivar"}
                  </button>

                  {/* Verificar no es un interruptor: se abre el expediente
                      y se decide con los requisitos delante. */}
                  <button
                    type="button"
                    onClick={() => {
                      onOpenVerificationFile(company.id);
                    }}
                    className={`rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                      company.verificado
                        ? "border-border hover:bg-muted"
                        : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:!bg-accent/20 dark:hover:!bg-accent"
                    }`}
                  >
                    {company.verificado ? "Ver expediente" : "Verificar"}
                  </button>
                </div>
              </td>
            </tr>

            ))}
            {!visibles.length && !isLoading ? (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-sm text-muted-foreground">
                  No hay empresas para mostrar.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </section>
  );
}

