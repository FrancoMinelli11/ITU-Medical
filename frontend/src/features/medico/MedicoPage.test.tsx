import { HttpResponse, http } from "msw";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { refreshDemo, usuarioDemo } from "@/test/fixtures";
import { renderApp, simularCookieCsrf } from "@/test/render";
import { server } from "@/test/server";

describe("MedicoPage", () => {
  it("muestra los turnos asignados y permite registrar la atención y notas médicas", async () => {
    const user = userEvent.setup();
    simularCookieCsrf();
    server.use(
      http.post("*/api/v1/auth/refresh", () =>
        HttpResponse.json(refreshDemo(usuarioDemo({ rol: "MEDICO", nombre: "Doctor" }))),
      ),
      http.get("*/api/v1/turnos", ({ request }) => {
        // La agenda del médico debe pedir únicamente el día de hoy.
        const url = new URL(request.url);
        const desde = url.searchParams.get("fecha_desde");
        const hasta = url.searchParams.get("fecha_hasta");
        expect(desde).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        expect(hasta).toBe(desde);
        return HttpResponse.json({
          total: 1,
          items: [
            {
              id_turno: "turn-1",
              id_paciente: "pac-1",
              id_medico: "med-1",
              fecha_hora: "2026-11-15T11:00:00Z",
              duracion_minutos: 30,
              estado: "EN_ESPERA",
              fecha_hora_llegada: "2026-11-15T10:50:00Z",
              fecha_hora_cancelacion: null,
              motivo_cancelacion: null,
              detalle_cancelacion: null,
              medico_nombre: "Doctor",
              medico_apellido: "Clínico",
              especialidad_nombre: "Clínica Médica",
              paciente_nombre: "Juan",
              paciente_apellido: "Pérez",
              paciente_dni: "20111222",
              fecha_creacion: "2026-11-10T00:00:00Z",
            },
          ],
        });
      }),
      http.get("*/api/v1/notas/paciente/pac-1", () =>
        HttpResponse.json([
          {
            id_nota: "nota-1",
            id_medico: "med-1",
            id_paciente: "pac-1",
            id_turno: "turn-1",
            contenido: "Paciente con buena respuesta al tratamiento.",
            fecha_creacion: "2026-11-10T11:30:00Z",
            fecha_modificacion: "2026-11-10T11:30:00Z",
            medico_nombre: "Doctor",
            medico_apellido: "Clínico",
            especialidad_nombre: "Clínica Médica",
          },
        ]),
      ),
      http.post("*/api/v1/turnos/turn-1/atender", () =>
        HttpResponse.json({
          id_turno: "turn-1",
          id_paciente: "pac-1",
          id_medico: "med-1",
          fecha_hora: "2026-11-15T11:00:00Z",
          duracion_minutos: 30,
          estado: "ATENDIDO",
          fecha_hora_llegada: "2026-11-15T10:50:00Z",
          fecha_hora_cancelacion: null,
          motivo_cancelacion: null,
          detalle_cancelacion: null,
          medico_nombre: "Doctor",
          medico_apellido: "Clínico",
          especialidad_nombre: "Clínica Médica",
          paciente_nombre: "Juan",
          paciente_apellido: "Pérez",
          paciente_dni: "20111222",
          fecha_creacion: "2026-11-10T00:00:00Z",
        }),
      ),
    );

    renderApp("/medico");

    expect(
      await screen.findByRole("heading", { name: /consultorio médico/i }),
    ).toBeInTheDocument();
    expect((await screen.findAllByText(/juan pérez/i)).length).toBeGreaterThan(0);
    expect(
      await screen.findByText(/buena respuesta al tratamiento/i),
    ).toBeInTheDocument();

    const botonAtender = screen.getByRole("button", { name: /marcar como atendido/i });
    await user.click(botonAtender);

    expect(await screen.findByText(/atención registrada con éxito/i)).toBeInTheDocument();
  });

  it("muestra los horarios del médico en solo lectura", async () => {
    simularCookieCsrf();
    server.use(
      http.post("*/api/v1/auth/refresh", () =>
        HttpResponse.json(refreshDemo(usuarioDemo({ rol: "MEDICO", nombre: "Doctor" }))),
      ),
      http.get("*/api/v1/turnos", () => HttpResponse.json({ total: 0, items: [] })),
      http.get("*/api/v1/medicos", () =>
        HttpResponse.json({
          total: 1,
          items: [
            {
              id_medico: "med-1",
              id_usuario: usuarioDemo().id_usuario,
              dni: "10000002",
              email: "medico@example.com",
              nombre: "Doctor",
              apellido: "Clínico",
              id_especialidad: "esp-1",
              especialidad_nombre: "Clínica Médica",
              matricula: "MP 1234",
              activo: true,
              fecha_creacion: "2026-01-01T00:00:00Z",
            },
          ],
        }),
      ),
      http.get("*/api/v1/medicos/med-1/horarios", () =>
        HttpResponse.json([
          {
            id_horario: "hor-1",
            id_medico: "med-1",
            dia_semana: 0,
            hora_inicio: "09:00:00",
            hora_fin: "13:00:00",
            duracion_minutos: 30,
            activo: true,
          },
          {
            id_horario: "hor-2",
            id_medico: "med-1",
            dia_semana: 2,
            hora_inicio: "14:00:00",
            hora_fin: "17:00:00",
            duracion_minutos: 30,
            activo: false,
          },
        ]),
      ),
    );

    renderApp("/medico?tab=horarios");

    expect(
      await screen.findByRole("heading", { name: /mis horarios de atención/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/09:00 – 13:00/i)).toBeInTheDocument();
    expect(
      screen.getByText(/la configuración de horarios está a cargo de la administración/i),
    ).toBeInTheDocument();

    expect(screen.queryByRole("button", { name: /eliminar/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /desactivar/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /agregar/i })).not.toBeInTheDocument();
  });

  it("el administrador no ve la pestaña de horarios del consultorio", async () => {
    simularCookieCsrf();
    server.use(
      http.post("*/api/v1/auth/refresh", () =>
        HttpResponse.json(
          refreshDemo(usuarioDemo({ rol: "ADMINISTRADOR", nombre: "Admin" })),
        ),
      ),
      http.get("*/api/v1/turnos", () => HttpResponse.json({ total: 0, items: [] })),
    );

    renderApp("/medico?tab=horarios");

    expect(await screen.findByText(/agenda de hoy/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /mis horarios de atención/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/agenda de todos los profesionales/i)).toBeInTheDocument();
  });
});
