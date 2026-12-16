
  import { createRoot } from "react-dom/client";
  import { Suspense } from "react";
  import App from "./app/App.tsx";
  import { AppProviders } from "./app/providers/AppProviders.tsx";
  import { Toaster } from "@shared/ui/kit/sonner.tsx";
  import "./styles/index.css";
  import { cargarHojaTipografia } from "./services/tipografia.service";

  // Tipografía elegida por el admin (vacía si se usa la de marca). La sirve el
  // backend, con las fuentes alojadas en el propio servidor.
  cargarHojaTipografia();

  // La rueda del ratón sobre un campo de número enfocado le cambiaba el valor al bajar
  // por la página: se suelta el foco y la página se desplaza como siempre.
  document.addEventListener("wheel", (e) => {
    const campo = document.activeElement;
    if (campo instanceof HTMLInputElement && campo.type === "number" && campo === e.target) campo.blur();
  }, { passive: true });

   createRoot(document.getElementById("root")!).render(
    <AppProviders>
      <Suspense fallback={<div role="status">Cargando...</div>}><App /></Suspense>
      <Toaster />
    </AppProviders>,
   );
  