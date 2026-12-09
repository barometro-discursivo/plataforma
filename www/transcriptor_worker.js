// Transcripción con Whisper dentro del navegador (sin cuentas ni llaves).
// Corre en segundo plano para que la página no se congele. La primera vez,
// el navegador descarga el modelo (unos cientos de MB) desde Hugging Face y
// lo guarda; las siguientes veces lo usa sin volver a descargarlo.

import { pipeline } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2/dist/transformers.min.js";

const MODELO = "onnx-community/whisper-large-v3-turbo";
const MUESTRAS_POR_SEGUNDO = 16000;
const VENTANA_SEGUNDOS = 30; // Whisper trabaja en tramos de 30 segundos

// Frases que Whisper inventa en los silencios
const ALUCINACIONES = [/amara\.org/i, /subt[ií]tulos realizados por/i, /^\s*gracias\.?\s*$/i];

let transcriptor = null;

// Modelo: Whisper large-v3-turbo, el que dio mejor calidad en español en las pruebas
// (whisper-small repetía frases y omitía partes). Pesa unos 700 MB y se descarga una vez.
// Con tarjeta gráfica compatible (WebGPU) transcribe unas 3 veces más rápido que el audio.
// Sin ella usa el procesador, que es mucho más lento.
async function elegirOpciones() {
  try {
    const adaptador = navigator.gpu && (await navigator.gpu.requestAdapter());
    if (adaptador && adaptador.features.has("shader-f16")) {
      return { device: "webgpu", dtype: { encoder_model: "q4f16", decoder_model_merged: "fp16" } };
    }
  } catch (e) { /* sin WebGPU */ }
  return { device: "wasm", dtype: { encoder_model: "q4", decoder_model_merged: "q8" } };
}

async function cargar() {
  const opciones = await elegirOpciones();
  const webgpu = opciones.device === "webgpu";
  const archivos = {};
  transcriptor = await pipeline("automatic-speech-recognition", MODELO, {
    ...opciones,
    progress_callback: (p) => {
      if (p.status === "progress" && p.total) {
        archivos[p.file] = [p.loaded, p.total];
        let cargado = 0, total = 0;
        Object.values(archivos).forEach(([c, t]) => { cargado += c; total += t; });
        self.postMessage({ tipo: "descarga", porcentaje: Math.round((100 * cargado) / total) });
      }
    },
  });
  self.postMessage({ tipo: "listo", acelerado: webgpu });
}

// Quita los bucles en que Whisper repite la misma frase muchas veces
function limpiar(texto) {
  return texto.replace(/(\b[^.?!]{2,60}?)(?:[\s,]+\1){2,}/gi, "$1").replace(/\s+/g, " ").trim();
}

function marca(segundos) {
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  const s = Math.floor(segundos % 60);
  const dos = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${dos(m)}:${dos(s)}` : `${dos(m)}:${dos(s)}`;
}

self.onmessage = async (evento) => {
  try {
    if (!transcriptor) await cargar();
    const audio = evento.data.audio;
    const ventana = VENTANA_SEGUNDOS * MUESTRAS_POR_SEGUNDO;
    const total = Math.ceil(audio.length / ventana);
    for (let i = 0; i < total; i++) {
      const tramo = audio.subarray(i * ventana, (i + 1) * ventana);
      let texto = "";
      if (tramo.length > MUESTRAS_POR_SEGUNDO) {
        // Con marcas de tiempo, Whisper transcribe el tramo completo en lugar de detenerse antes
        const r = await transcriptor(tramo, { language: "spanish", task: "transcribe", return_timestamps: true });
        texto = limpiar(r.text || "");
        if (ALUCINACIONES.some((a) => a.test(texto))) texto = "";
      }
      self.postMessage({ tipo: "tramo", indice: i, total, texto: texto ? `[${marca(i * VENTANA_SEGUNDOS)}] ${texto}` : "" });
    }
    self.postMessage({ tipo: "fin" });
  } catch (e) {
    self.postMessage({ tipo: "error", mensaje: String((e && e.message) || e) });
  }
};
