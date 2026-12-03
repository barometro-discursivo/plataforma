"""Acceso del equipo de investigación.

En el esqueleto el formulario es visible pero el inicio de sesión todavía
no está conectado a la base de datos.
"""

from shiny import reactive, render, ui


def panel():
    return ui.nav_panel(
        "Equipo",
        ui.tags.section(
            ui.tags.h1("Acceso del equipo"),
            ui.tags.p(
                "Espacio del equipo de investigación para registrar y codificar "
                "discursos.",
                class_="entradilla",
            ),
            ui.input_text("eq_correo", "Correo electrónico", width="100%"),
            ui.input_password("eq_clave", "Contraseña", width="100%"),
            ui.input_action_button("eq_entrar", "Entrar", class_="btn-principal"),
            ui.output_ui("eq_mensaje"),
            class_="contenedor bloque angosto",
        ),
        value="equipo",
    )


def server(input, output, session):
    @render.ui
    @reactive.event(input.eq_entrar)
    def eq_mensaje():
        return ui.tags.p(
            "El acceso del equipo se habilitará próximamente.", class_="respuesta"
        )
