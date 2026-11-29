import { clienteApi } from "@/api/client";
import type { components } from "@/api/schema";

export type UsuarioAdminOut = components["schemas"]["UsuarioAdminOut"];
export type RolUsuario = components["schemas"]["RolUsuario"];

export interface FiltrosUsuarios {
  q?: string;
  rol?: RolUsuario | "";
  habilitado?: boolean;
  pageSize?: number;
}

export interface PaginaUsuarios {
  items: UsuarioAdminOut[];
  total: number;
}

export const usuarioAdminApi = {
  async listar(filtros: FiltrosUsuarios = {}): Promise<PaginaUsuarios> {
    const params = new URLSearchParams();
    if (filtros.q?.trim()) params.append("q", filtros.q.trim());
    if (filtros.rol) params.append("rol", filtros.rol);
    if (filtros.habilitado !== undefined) {
      params.append("habilitado", String(filtros.habilitado));
    }
    params.append("page_size", String(filtros.pageSize ?? 100));
    return clienteApi.get<PaginaUsuarios>(`/usuarios?${params.toString()}`);
  },

  async cambiarEstado(idUsuario: string, habilitado: boolean): Promise<UsuarioAdminOut> {
    return clienteApi.patch<UsuarioAdminOut>(`/usuarios/${idUsuario}`, { habilitado });
  },
};
