import { HttpResponse, http } from "msw";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { refreshDemo, usuarioDemo } from "@/test/fixtures";
import { renderApp, simularCookieCsrf } from "@/test/render";
import { server } from "@/test/server";

const MEDICO = {
  id_medico: "med-1",
  id_usuario: "u-med",
  dni: "10000002",
  email: "medico@example.com",
  nombre: "María",
  apellido: "López",
  id_especialidad: "esp-1",
  especialidad_nombre: "Clínica Médica",
  matricula: "MP 1234",
  activo: true,
  fecha_creacion: "2026-01-01T00:00:00Z",
};

const HORARIO_EXISTENTE = {
  id_horario: "hor-1",
  id_medico: "med-1",
  dia_semana: 0,
  hora_inicio: "14:00:00",
  hora_fin: "18:00:00",
  duracion_minutos: 30,
  activo: true,
};

describe("AdminPage", () => {
  it("lista los médicos y agrega un bloque horario enviando la agenda completa", async () => {
    const user = userEvent.setup();
    simularCookieCsrf();
    let cuerpoPut: unknown;

    server.use(
      http.post("*/api/v1/auth/refresh", () =>
        HttpResponse.json(
          refreshDemo(usuarioDemo({ rol: "ADMINISTRADOR", nombre: "Admin" })),
        ),
      ),
      http.get("*/api/v1/medicos", () =>
        HttpResponse.json({ total: 1, items: [MEDICO] }),
      ),
      http.get("*/api/v1/medicos/med-1/horarios", () =>
        HttpResponse.json([HORARIO_EXISTENTE]),
      ),
      http.put("*/api/v1/medicos/med-1/horarios", async ({ request }) => {
        cuerpoPut = await request.json();
        return HttpResponse.json([
          HORARIO_EXISTENTE,
          {
            id_horario: "hor-2",
            id_medico: "med-1",
            dia_semana: 0,
            hora_inicio: "09:00:00",
            hora_fin: "13:00:00",
            duracion_minutos: 30,
            activo: true,
          },
        ]);
      }),
    );

    renderApp("/admin");

    expect(
      await screen.findByRole("heading", { name: /administración de agendas/i }),
    ).toBeInTheDocument();

    const botonMedico = await screen.findByRole("button", { name: /maría lópez/i });
    await user.click(botonMedico);

    expect(await screen.findByText(/14:00 – 18:00/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^agregar$/i }));

    expect(await screen.findByText(/horarios actualizados\./i)).toBeInTheDocument();
    expect(cuerpoPut).toEqual({
      horarios: [
        {
          dia_semana: 0,
          hora_inicio: "14:00:00",
          hora_fin: "18:00:00",
          duracion_minutos: 30,
          activo: true,
        },
        {
          dia_semana: 0,
          hora_inicio: "09:00:00",
          hora_fin: "13:00:00",
          duracion_minutos: 30,
          activo: true,
        },
      ],
    });
  });

  it("lista cuentas y deshabilita un usuario con confirmación", async () => {
    const user = userEvent.setup();
    simularCookieCsrf();
    let cuerpoPatch: unknown;
    let pacienteHabilitado = true;

    const ADMIN = {
      ...usuarioDemo({ rol: "ADMINISTRADOR", nombre: "Admin", apellido: "General" }),
      habilitado: true,
      fecha_creacion: "2026-01-01T00:00:00Z",
    };
    const PACIENTE = {
      id_usuario: "22222222-2222-2222-2222-222222222222",
      dni: "30111222",
      email: "ana@example.com",
      nombre: "Ana",
      apellido: "Pérez",
      rol: "PACIENTE",
      habilitado: true,
      debe_cambiar_password: false,
      fecha_creacion: "2026-01-02T00:00:00Z",
      ultimo_login: null,
    };

    server.use(
      http.post("*/api/v1/auth/refresh", () =>
        HttpResponse.json(
          refreshDemo(usuarioDemo({ rol: "ADMINISTRADOR", nombre: "Admin" })),
        ),
      ),
      http.get("*/api/v1/medicos", () => HttpResponse.json({ total: 0, items: [] })),
      http.get("*/api/v1/usuarios", () =>
        HttpResponse.json({
          total: 2,
          page: 1,
          page_size: 100,
          pages: 1,
          items: [ADMIN, { ...PACIENTE, habilitado: pacienteHabilitado }],
        }),
      ),
      http.patch("*/api/v1/usuarios/22222222-2222-2222-2222-222222222222", async ({ request }) => {
        cuerpoPatch = await request.json();
        pacienteHabilitado = false;
        return HttpResponse.json({ ...PACIENTE, habilitado: false });
      }),
    );

    renderApp("/admin");

    await user.click(await screen.findByRole("button", { name: /usuarios/i }));

    expect(
      await screen.findByRole("heading", { name: /administración de usuarios/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/ana pérez/i)).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: /deshabilitar cuenta de ana pérez/i }),
    );

    const dialogo = await screen.findByRole("dialog");
    expect(within(dialogo).getByText(/no va a poder iniciar sesión/i)).toBeInTheDocument();
    await user.click(within(dialogo).getByRole("button", { name: /^deshabilitar$/i }));

    expect(cuerpoPatch).toEqual({ habilitado: false });
    expect(
      await screen.findByText(/cuenta de ana pérez deshabilitada/i),
    ).toBeInTheDocument();
    expect(await screen.findByText(/^deshabilitada$/i)).toBeInTheDocument();
  });
});
