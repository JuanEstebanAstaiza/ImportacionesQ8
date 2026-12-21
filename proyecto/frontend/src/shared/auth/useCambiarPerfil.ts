import { useState } from "react";
import { toast } from "sonner";

import { useAuth } from "@/hooks/useAuth";
import { entradaService, type Perfil } from "@/services/entrada.service";
import { abrirPerfil } from "./ElegirPerfil";

/** Pasar del perfil comprador al de empresa (o al revés) sin volver a entrar. */
export function useCambiarPerfil() {
  const { iniciarSesionCon } = useAuth();
  const [ocupado, setOcupado] = useState(false);
  async function cambiar(perfil: Perfil) {
    if (ocupado) return;
    setOcupado(true);
    try {
      await abrirPerfil(iniciarSesionCon, await entradaService.elegirPerfil(perfil));
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No pudimos cambiar de perfil.");
      setOcupado(false);
    }
  }
  return { cambiar, ocupado };
}
