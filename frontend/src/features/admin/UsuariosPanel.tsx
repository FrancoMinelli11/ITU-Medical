import { useEffect, useState } from "react";

import { Alerta } from "@/components/ui/Alerta";
import { Boton } from "@/components/ui/Boton";
import { Icon } from "@/components/ui/Icon";
import { ModalConfirmacion } from "@/components/ui/ModalConfirmacion";
import { Skeleton } from "@/components/ui/Skeleton";
import { Status } from "@/components/ui/Status";
import { useAuth } from "@/features/auth/useAuth";
import { mensajeDeError } from "@/lib/problem";
import { useDebounce } from "@/lib/useDebounce";

import { type RolUsuario, usuarioAdminApi, type UsuarioAdminOut } from "./api";

const NOMBRE_ROL: Record<RolUsuario, string> = {
  PACIENTE: "Paciente",
  RECEPCIONISTA: "Recepción",
  MEDICO: "Médico/a",
  ADMINISTRADOR: "Administrador/a",
};

type FiltroEstado = "" | "true" | "false";

const FILTROS_ROL: { valor: "" | RolUsuario; etiqueta: string }[] = [
  { valor: "", etiqueta: "Todos los roles" },
  { valor: "PACIENTE", etiqueta: "Pacientes" },
  { valor: "RECEPCIONISTA", etiqueta: "Recepción" },
  { valor: "MEDICO", etiqueta: "Médicos" },
  { valor: "ADMINISTRADOR", etiqueta: "Administración" },
];

const FILTROS_ESTADO: { valor: FiltroEstado; etiqueta: string }[] = [
  { valor: "", etiqueta: "Todas las cuentas" },
  { valor: "true", etiqueta: "Habilitadas" },
  { valor: "false", etiqueta: "Deshabilitadas" },
];

function iniciales(nombre: string, apellido: string): string {
  return `${nombre.charAt(0)}${apellido.charAt(0)}`.toUpperCase();
}

export function UsuariosPanel() {
  const { usuario: actual } = useAuth();
  const [usuarios, setUsuarios] = useState<UsuarioAdminOut[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [rol, setRol] = useState<"" | RolUsuario>("");
  const [estado, setEstado] = useState<FiltroEstado>("");
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exito, setExito] = useState<string | null>(null);
  const [pendiente, setPendiente] = useState<UsuarioAdminOut | null>(null);
  const [guardando, setGuardando] = useState(false);

  const qDebounced = useDebounce(q, 300);

  useEffect(() => {
    let cancelado = false;

    async function cargar() {
      setCargando(true);
      setError(null);
      try {
        const res = await usuarioAdminApi.listar({
          q: qDebounced,
          rol,
          habilitado: estado === "" ? undefined : estado === "true",
        });
        if (cancelado) return;
        setUsuarios(res.items);
        setTotal(res.total);
      } catch (err) {
        if (!cancelado) setError(mensajeDeError(err));
      } finally {
        if (!cancelado) setCargando(false);
      }
    }

    void cargar();
    return () => {
      cancelado = true;
    };
  }, [qDebounced, rol, estado]);

  const recargar = async () => {
    setCargando(true);
    setError(null);
    try {
      const res = await usuarioAdminApi.listar({
        q: qDebounced,
        rol,
        habilitado: estado === "" ? undefined : estado === "true",
      });
      setUsuarios(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(mensajeDeError(err));
    } finally {
      setCargando(false);
    }
  };

  const confirmarCambio = async () => {
    if (!pendiente) return;
    const habilitar = !pendiente.habilitado;
    setGuardando(true);
    setError(null);
    setExito(null);
    try {
      await usuarioAdminApi.cambiarEstado(pendiente.id_usuario, habilitar);
      setExito(
        `Cuenta de ${pendiente.nombre} ${pendiente.apellido} ` +
          (habilitar ? "habilitada." : "deshabilitada. El acceso queda bloqueado."),
      );
      setPendiente(null);
      await recargar();
    } catch (err) {
      setError(mensajeDeError(err));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <>
      {error && <Alerta tipo="error">{error}</Alerta>}
      {exito && <Alerta tipo="exito">{exito}</Alerta>}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Cuentas del sistema</h2>
            <p>
              Las cuentas se deshabilitan, nunca se borran: así se conservan los turnos y
              la auditoría.
            </p>
          </div>
          <span className="text-sm font-semibold text-slate-500">
            {total} {total === 1 ? "cuenta" : "cuentas"}
          </span>
        </div>

        <div className="p-6 space-y-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto]">
            <label className="relative block">
              <span className="sr-only">Buscar cuenta</span>
              <Icon
                name="search"
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              />
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Buscar por DNI, nombre, apellido o correo"
                className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm"
              />
            </label>

            <label className="block">
              <span className="sr-only">Filtrar por rol</span>
              <select
                value={rol}
                onChange={(e) => setRol(e.target.value as "" | RolUsuario)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {FILTROS_ROL.map((opcion) => (
                  <option key={opcion.valor} value={opcion.valor}>
                    {opcion.etiqueta}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="sr-only">Filtrar por estado</span>
              <select
                value={estado}
                onChange={(e) => setEstado(e.target.value as FiltroEstado)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {FILTROS_ESTADO.map((opcion) => (
                  <option key={opcion.valor} value={opcion.valor}>
                    {opcion.etiqueta}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {cargando ? (
            <div className="space-y-2">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : usuarios.length === 0 ? (
            <p className="text-sm text-slate-500 italic">
              No hay cuentas que coincidan con los filtros.
            </p>
          ) : (
            <div className="space-y-2">
              {usuarios.map((usuario) => {
                const esActual = usuario.id_usuario === actual?.id_usuario;
                return (
                  <div
                    key={usuario.id_usuario}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 px-4 py-3"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-bold text-slate-700">
                        {iniciales(usuario.nombre, usuario.apellido)}
                      </span>
                      <div className="min-w-0">
                        <p className="flex flex-wrap items-center gap-2 font-semibold text-slate-900">
                          {usuario.nombre} {usuario.apellido}
                          {esActual && <Status tone="blue">Tu cuenta</Status>}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          DNI {usuario.dni} · {usuario.email}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">
                        {NOMBRE_ROL[usuario.rol]}
                      </span>
                      <Status tone={usuario.habilitado ? "green" : "gray"}>
                        {usuario.habilitado ? "Habilitada" : "Deshabilitada"}
                      </Status>
                      <Boton
                        variante={usuario.habilitado ? "peligro" : "secundario"}
                        className="w-auto px-3 py-1.5 text-xs"
                        disabled={esActual}
                        aria-label={`${usuario.habilitado ? "Deshabilitar" : "Habilitar"} cuenta de ${usuario.nombre} ${usuario.apellido}`}
                        title={
                          esActual ? "No podés deshabilitar tu propia cuenta." : undefined
                        }
                        onClick={() => setPendiente(usuario)}
                      >
                        {usuario.habilitado ? "Deshabilitar" : "Habilitar"}
                      </Boton>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>

      <ModalConfirmacion
        abierto={pendiente !== null}
        titulo={pendiente?.habilitado ? "Deshabilitar cuenta" : "Habilitar cuenta"}
        mensaje={
          pendiente
            ? pendiente.habilitado
              ? `¿Deshabilitar la cuenta de ${pendiente.nombre} ${pendiente.apellido}? ` +
                "No va a poder iniciar sesión y se revocan sus sesiones activas. " +
                "La cuenta y su historial se conservan."
              : `¿Habilitar la cuenta de ${pendiente.nombre} ${pendiente.apellido}? ` +
                "Va a poder iniciar sesión con sus credenciales actuales."
            : ""
        }
        textoConfirmar={pendiente?.habilitado ? "Deshabilitar" : "Habilitar"}
        cargando={guardando}
        onConfirmar={() => void confirmarCambio()}
        onCancelar={() => setPendiente(null)}
      />
    </>
  );
}
