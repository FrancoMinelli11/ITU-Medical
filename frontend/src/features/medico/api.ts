import { clienteApi } from "@/api/client";
import type { components } from "@/api/schema";
import type { TurnoResponse, TurnosListResponse } from "@/features/turnos/types";

export type NotaSeguimientoOut = components["schemas"]["NotaSeguimientoOut"];
export type HorarioOut = components["schemas"]["HorarioOut"];
export type MedicoOut = components["schemas"]["MedicoOut"];

export interface HorarioItem {
  dia_semana: number;
  hora_inicio: string; // "HH:MM:SS"
  hora_fin: string;
  duracion_minutos: number;
  activo: boolean;
}

export interface FiltrosTurnos {
  idMedico?: string;
  estado?: string;
  fechaDesde?: string;
  fechaHasta?: string;
  tamanoPagina?: number;
}

export const medicoApi = {
  async obtenerTurnos(filtros: FiltrosTurnos = {}): Promise<TurnosListResponse> {
    const params = new URLSearchParams();
    if (filtros.idMedico) params.append("id_medico", filtros.idMedico);
    if (filtros.estado) params.append("estado", filtros.estado);
    if (filtros.fechaDesde) params.append("fecha_desde", filtros.fechaDesde);
    if (filtros.fechaHasta) params.append("fecha_hasta", filtros.fechaHasta);
    if (filtros.tamanoPagina) params.append("tamano_pagina", String(filtros.tamanoPagina));
    const query = params.toString() ? `?${params.toString()}` : "";
    return clienteApi.get<TurnosListResponse>(`/turnos${query}`);
  },

  async atenderTurno(idTurno: string): Promise<TurnoResponse> {
    return clienteApi.post<TurnoResponse>(`/turnos/${idTurno}/atender`, {});
  },

  async listarNotasPaciente(idPaciente: string): Promise<NotaSeguimientoOut[]> {
    return clienteApi.get<NotaSeguimientoOut[]>(`/notas/paciente/${idPaciente}`);
  },

  async crearNota(datos: {
    id_paciente: string;
    id_turno?: string;
    contenido: string;
  }): Promise<NotaSeguimientoOut> {
    return clienteApi.post<NotaSeguimientoOut>("/notas", datos);
  },

  async modificarNota(
    idNota: string,
    datos: { contenido: string }
  ): Promise<NotaSeguimientoOut> {
    return clienteApi.put<NotaSeguimientoOut>(`/notas/${idNota}`, datos);
  },

  /** Obtener el perfil de médico del usuario actual (busca por todos los médicos y filtra por id_usuario). */
  async obtenerMiPerfil(idUsuario: string): Promise<MedicoOut | null> {
    const res = await clienteApi.get<{ items: MedicoOut[]; total: number }>(
      "/medicos?page_size=100"
    );
    return res.items.find((m) => m.id_usuario === idUsuario) ?? null;
  },

  async obtenerHorarios(idMedico: string): Promise<HorarioOut[]> {
    return clienteApi.get<HorarioOut[]>(`/medicos/${idMedico}/horarios`);
  },

  async configurarHorarios(idMedico: string, horarios: HorarioItem[]): Promise<HorarioOut[]> {
    return clienteApi.put<HorarioOut[]>(`/medicos/${idMedico}/horarios`, { horarios });
  },

  /** Admin: listar todos los médicos. */
  async listarMedicos(): Promise<MedicoOut[]> {
    const res = await clienteApi.get<{ items: MedicoOut[]; total: number }>(
      "/medicos?page_size=100"
    );
    return res.items;
  },
};
