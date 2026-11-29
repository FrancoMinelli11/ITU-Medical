const ZONA_HORARIA = "America/Argentina/Buenos_Aires";

export function formatFechaHora(value: string | Date): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat("es-AR", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: ZONA_HORARIA,
  }).format(date);
}

export function formatHora(value: string | Date): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat("es-AR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: ZONA_HORARIA,
  }).format(date);
}

export function formatFecha(value: string | Date): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat("es-AR", {
    dateStyle: "medium",
    timeZone: ZONA_HORARIA,
  }).format(date);
}

/** Fecha calendario (`YYYY-MM-DD`) en Buenos Aires para un instante dado. */
function fechaLocal(date: Date): string {
  return new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: ZONA_HORARIA,
  }).format(date);
}

/** Fecha de hoy en Buenos Aires, en formato `YYYY-MM-DD` (el que espera la API). */
export function fechaHoyBuenosAires(ahora: Date = new Date()): string {
  return fechaLocal(ahora);
}

/** Fecha de hoy más `dias` días en Buenos Aires, en formato `YYYY-MM-DD`. */
export function fechaBuenosAiresDesdeHoy(dias: number, ahora: Date = new Date()): string {
  return fechaLocal(new Date(ahora.getTime() + dias * 86_400_000));
}

export function formatPartesFecha(value: string | Date): {
  diaNumero: string;
  mesAbrev: string;
  diaSemana: string;
  diaMesTexto: string;
  horaTexto: string;
} {
  const date = typeof value === "string" ? new Date(value) : value;
  const diaNumero = new Intl.DateTimeFormat("es-AR", { day: "2-digit", timeZone: ZONA_HORARIA }).format(date);
  const mesAbrev = new Intl.DateTimeFormat("es-AR", { month: "short", timeZone: ZONA_HORARIA })
    .format(date)
    .replace(".", "")
    .toUpperCase();
  const diaSemana = new Intl.DateTimeFormat("es-AR", { weekday: "long", timeZone: ZONA_HORARIA }).format(date);
  const diaMesTexto = new Intl.DateTimeFormat("es-AR", { day: "numeric", month: "long", timeZone: ZONA_HORARIA }).format(date);
  const horaTexto = new Intl.DateTimeFormat("es-AR", { hour: "2-digit", minute: "2-digit", timeZone: ZONA_HORARIA }).format(date);

  return {
    diaNumero,
    mesAbrev,
    diaSemana: diaSemana.charAt(0).toUpperCase() + diaSemana.slice(1),
    diaMesTexto,
    horaTexto,
  };
}
