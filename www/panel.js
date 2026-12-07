// Panel del equipo: comportamiento de botones que no necesita ir al servidor.

// Grupo de botones de una sola elección (puntuación 0 a 4, confianza).
// Marca el botón elegido, muestra su descripción y envía el valor a Shiny.
function barometroElegir(boton) {
  var grupo = boton.getAttribute("data-grupo");
  var valor = boton.getAttribute("data-valor");
  document.querySelectorAll('[data-grupo="' + grupo + '"]').forEach(function (b) {
    b.classList.remove("activo");
    b.setAttribute("aria-pressed", "false");
  });
  boton.classList.add("activo");
  boton.setAttribute("aria-pressed", "true");
  var destino = document.getElementById(grupo + "_descripcion");
  if (destino) {
    destino.textContent = boton.getAttribute("data-descripcion") || "";
  }
  Shiny.setInputValue(grupo, valor, { priority: "event" });
}

// Acciones de la lista de discursos y de la barra de pasos.
function barometroAccion(nombre, valor) {
  Shiny.setInputValue(nombre, { valor: valor, marca: Date.now() }, { priority: "event" });
}
