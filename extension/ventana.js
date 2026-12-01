// La ventanita que aparece al pulsar el icono del Descargador en la barra del navegador.
// No hace el trabajo ella misma: se lo pide a fondo.js con mensajes, porque esta ventana
// se cierra en cuanto pulsas fuera de ella (y con ella, lo que estuviera haciendo).

const $ = (id) => document.getElementById(id);
const pedir = (mensaje) => chrome.runtime.sendMessage(mensaje);
const TODAS_LAS_WEBS = { origins: ["<all_urls>"] };
const texto = (clave, ...valores) => chrome.i18n.getMessage(clave, valores);

// Cada elemento con el atributo data-i18n recibe el texto de esa clave, en el idioma del
// navegador.
for (const elemento of document.querySelectorAll("[data-i18n]")) {
  elemento.textContent = texto(elemento.dataset.i18n);
}
document.documentElement.lang = chrome.i18n.getUILanguage();

async function pestanaActual() {
  const [pestana] = await chrome.tabs.query({ active: true, currentWindow: true });
  return { id: pestana.id, url: pestana.url, title: pestana.title };
}

async function mostrarEstado() {
  const estado = await pedir({ tipo: "estado" });
  $("punto").className = estado ? "si" : "no";
  $("texto").textContent = estado
    ? texto("estado_conectado", estado.version)
    : texto("estado_cerrado");
  $("abrir").hidden = Boolean(estado);
}

// En Firefox, el permiso para las webs se concede aparte (en Chrome viene al instalar).
// Sin él no podemos leer los enlaces de la página ni tus cookies.
async function mostrarPermiso() {
  $("permiso").hidden = await chrome.permissions.contains(TODAS_LAS_WEBS);
}

$("abrir").addEventListener("click", async () => {
  $("texto").textContent = texto("abriendo");
  await pedir({ tipo: "abrir", pestana: await pestanaActual() });
  await mostrarEstado();
});

$("permiso").addEventListener("click", async () => {
  // permissions.request solo funciona como respuesta directa a un clic.
  await chrome.permissions.request(TODAS_LAS_WEBS);
  await mostrarPermiso();
});

$("descargar").addEventListener("click", async () => {
  pedir({ tipo: "descargar_pagina", pestana: await pestanaActual() });
  window.close();
});

$("capturar").addEventListener("click", async () => {
  pedir({ tipo: "capturar_pagina", pestana: await pestanaActual() });
  window.close();
});

// La casilla se guarda en chrome.storage: fondo.js la lee en cada descarga.
$("interceptar").addEventListener("change", (evento) => {
  chrome.storage.local.set({ interceptar: evento.target.checked });
});

(async () => {
  const { interceptar } = await chrome.storage.local.get({ interceptar: false });
  $("interceptar").checked = interceptar;
  await Promise.all([mostrarEstado(), mostrarPermiso()]);
})();
