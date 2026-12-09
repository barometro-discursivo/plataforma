// Obtener la transcripción de un discurso.
// - Desde el enlace: el servidor busca los subtítulos; si no hay, descarga el
//   audio y este archivo lo transcribe con Whisper en el navegador.
// - Desde un archivo: el archivo no sale del computador; se transcribe aquí mismo.

var barometroTranscriptor = (function () {
  var trabajador = null;
  var ocupado = false;
  // Cada página indica dónde mostrar el avance y dónde escribir el texto
  var estadoId = "tr_estado";
  var destinoId = "reg_transcripcion";

  function usar(destino, estadoEl) {
    if (destino) destinoId = destino;
    if (estadoEl) estadoId = estadoEl;
  }

  function estado(texto, tipo) {
    var el = document.getElementById(estadoId);
    if (!el) return;
    el.textContent = texto || "";
    el.className = "estado-transcripcion" + (tipo ? " " + tipo : "");
  }

  function escribir(texto) {
    var el = document.getElementById(destinoId);
    if (!el) return;
    el.value = texto;
    // Avisar a Shiny que el cuadro cambió
    window.jQuery(el).trigger("input").trigger("change");
  }

  function obtenerTrabajador() {
    if (!trabajador) {
      trabajador = new Worker("transcriptor_worker.js", { type: "module" });
    }
    return trabajador;
  }

  async function aAudio16k(datos) {
    var ctx = new AudioContext({ sampleRate: 16000 });
    try {
      var buf = await ctx.decodeAudioData(datos);
      if (buf.numberOfChannels === 1) return buf.getChannelData(0);
      var a = buf.getChannelData(0), b = buf.getChannelData(1);
      var mezcla = new Float32Array(a.length);
      for (var i = 0; i < a.length; i++) mezcla[i] = (a[i] + b[i]) / 2;
      return mezcla;
    } finally {
      ctx.close();
    }
  }

  async function transcribir(datos) {
    if (ocupado) {
      estado("Ya hay una transcripción en curso. Espere a que termine.", "aviso");
      return;
    }
    ocupado = true;
    try {
      estado("Preparando el audio...");
      var audio = await aAudio16k(datos);
      var minutos = Math.round(audio.length / 16000 / 60);
      var partes = [];
      var w = obtenerTrabajador();
      await new Promise(function (resolver, rechazar) {
        w.onmessage = function (e) {
          var m = e.data;
          if (m.tipo === "descarga") {
            estado("Descargando el modelo de transcripción, unos 700 MB, solo la primera vez en este navegador: " + m.porcentaje + "%. Con una conexión lenta puede tardar más de 10 minutos.");
          } else if (m.tipo === "listo") {
            estado("Transcribiendo" + (m.acelerado ? "" : " (sin aceleración gráfica, puede tardar más)") + "...");
          } else if (m.tipo === "tramo") {
            if (m.texto) partes.push(m.texto);
            escribir(partes.join("\n\n"));
            estado("Transcribiendo: " + Math.round((100 * (m.indice + 1)) / m.total) + "% de " +
                   (minutos || "menos de 1") + " min. No cierre esta página.");
          } else if (m.tipo === "fin") {
            resolver();
          } else if (m.tipo === "error") {
            rechazar(new Error(m.mensaje));
          }
        };
        w.postMessage({ audio: audio }, [audio.buffer]);
      });
      estado("Transcripción lista. Revise y corrija los nombres o palabras mal entendidas.", "exito");
    } catch (e) {
      estado("No fue posible transcribir: " + e.message +
             ". Pruebe con otro archivo o pegue la transcripción.", "error");
    } finally {
      ocupado = false;
    }
  }

  async function desdeUrl(url) {
    try {
      estado("Recibiendo el audio...");
      var r = await fetch(url);
      if (!r.ok) throw new Error("el audio ya no está disponible");
      await transcribir(await r.arrayBuffer());
    } catch (e) {
      estado("No fue posible transcribir: " + e.message + ".", "error");
    }
  }

  function elegirArchivo(destino, estadoEl) {
    if (ocupado) {
      estado("Ya hay una transcripción en curso. Espere a que termine.", "aviso");
      return;
    }
    usar(destino, estadoEl);
    // El campo se crea aquí y no en la página, para que el archivo nunca se envíe al servidor
    var campo = document.createElement("input");
    campo.type = "file";
    campo.accept = "audio/*,video/*";
    campo.onchange = async function () {
      var archivo = campo.files && campo.files[0];
      if (!archivo) return;
      estado("Leyendo " + archivo.name + "...");
      try {
        await transcribir(await archivo.arrayBuffer());
      } catch (e) {
        estado("No fue posible leer el archivo: " + e.message, "error");
      }
    };
    campo.click();
  }

  function copiarInstruccion(boton, origen) {
    var texto = document.getElementById(origen || "tr_instruccion").textContent;
    navigator.clipboard.writeText(texto).then(function () {
      boton.textContent = "Copiada";
      setTimeout(function () { boton.textContent = "Copiar instrucción"; }, 2000);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    Shiny.addCustomMessageHandler("tr_estado", function (m) { usar(m.destino, m.estado); estado(m.texto, m.tipo); });
    Shiny.addCustomMessageHandler("tr_audio", function (m) { usar(m.destino, m.estado); desdeUrl(m.url); });
  });

  return { elegirArchivo: elegirArchivo, desdeUrl: desdeUrl, copiarInstruccion: copiarInstruccion };
})();
