// Descargador: el "cerebro" de la extensión.
//
// Este script corre en segundo plano (en Chrome es un "service worker": el navegador lo
// despierta cuando pasa algo, como un clic en el menú, y lo duerme cuando no hace nada).
// Se encarga de:
//   1. Los menús del botón derecho.
//   2. Hablar con el programa: peticiones HTTP a 127.0.0.1:9614 (ver descargador/puente.py).
//   3. Si el programa está cerrado, abrirlo con un enlace "descargador://".
//   4. Opcional: "interceptar" las descargas del navegador y mandarlas al programa.
//
// Usamos "chrome.*", que funciona en Chrome, Edge, Brave, Opera y también en Firefox.

const API = "http://127.0.0.1:9614";
// Los textos, en el idioma del navegador (_locales/es o _locales/en/messages.json).
// $1 en el texto se rellena con el segundo argumento.
const texto = (clave, ...valores) => chrome.i18n.getMessage(clave, valores);
const ESPERA_ARRANQUE_MS = 20000;   // cuánto esperar a que el programa abra
const PAUSA_MS = 500;

// --------------------------------------------------------------------------------------
// Hablar con el programa
// --------------------------------------------------------------------------------------

// ¿Está abierto? Devuelve {programa, version} o null. AbortSignal.timeout: si en 1,5 s
// no contesta, nos rendimos (si no, fetch podría esperar mucho).
async function programaAbierto() {
  try {
    const respuesta = await fetch(`${API}/estado`, { signal: AbortSignal.timeout(1500) });
    return respuesta.ok ? await respuesta.json() : null;
  } catch {
    return null;   // no hay nadie escuchando: el programa está cerrado
  }
}

const dormir = (ms) => new Promise((listo) => setTimeout(listo, ms));

// Abre el programa con un enlace "descargador://" (el programa lo registra en Windows).
// El navegador preguntará "¿Abrir Descargador?" (puedes marcar "permitir siempre").
async function abrirPrograma(idPestana) {
  try {
    if (idPestana !== undefined) {
      // En la pestaña actual: un enlace a otro programa no cambia la página.
      await chrome.tabs.update(idPestana, { url: "descargador://abrir" });
      return;
    }
  } catch {
    // Algunas pestañas (p. ej. las del propio navegador) no se dejan: probamos otra forma.
  }
  const pestana = await chrome.tabs.create({ url: "descargador://abrir", active: false });
  setTimeout(() => chrome.tabs.remove(pestana.id).catch(() => {}), 5000);
}

async function esperarPrograma() {
  const limite = Date.now() + ESPERA_ARRANQUE_MS;
  while (Date.now() < limite) {
    if (await programaAbierto()) return true;
    await dormir(PAUSA_MS);
  }
  return false;
}

// Manda enlaces al programa. accion: "descargar" (a la cola) o "capturar" (al capturador,
// para elegir). Si el programa está cerrado, lo abre y espera a que esté listo.
async function enviar(accion, enlaces, titulo = "", idPestana = undefined) {
  if (!enlaces.length) {
    avisar(texto("no_hay_enlaces"));
    return false;
  }
  if (!(await programaAbierto())) {
    await abrirPrograma(idPestana);
    if (!(await esperarPrograma())) {
      avisar(texto("no_conecta"));
      return false;
    }
  }
  try {
    const respuesta = await fetch(`${API}/enlaces`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ accion, enlaces, titulo }),
    });
    if (!respuesta.ok) {
      const { error } = await respuesta.json().catch(() => ({}));
      avisar(texto("no_acepto", String(error || respuesta.status)));
      return false;
    }
    return true;
  } catch (error) {
    avisar(texto("no_enviar", error.message));
    return false;
  }
}

function avisar(mensaje) {
  chrome.notifications.create({
    type: "basic",
    iconUrl: chrome.runtime.getURL("iconos/128.png"),
    title: texto("nombre"),
    message: mensaje,
  });
}

// Las cookies que el navegador mandaría a ESE enlace (tu sesión iniciada en esa web), en
// el formato de la cabecera Cookie: "nombre=valor; otro=valor". El programa solo las usa
// con ese mismo servidor, y no las guarda en disco.
async function cookiesDe(url) {
  try {
    const lista = await chrome.cookies.getAll({ url });
    return lista.map((c) => `${c.name}=${c.value}`).join("; ");
  } catch {
    return "";   // sin permiso para esa web, o una dirección rara
  }
}

async function enlaceCompleto(url, referer = "", nombre = "") {
  return { url, referer, nombre, cookies: await cookiesDe(url) };
}

const esWeb = (url) => /^https?:\/\//i.test(url || "");

// --------------------------------------------------------------------------------------
// Leer enlaces de la página (se ejecuta DENTRO de la página, con chrome.scripting)
// --------------------------------------------------------------------------------------

// OJO: estas dos funciones no se ejecutan aquí, sino en la página: no pueden usar nada
// de este archivo. Devuelven datos sencillos (texto y listas).
function enlacesDeLaPagina() {
  const urls = new Set([location.href]);       // la propia página (por si es un vídeo)
  for (const a of document.querySelectorAll("a[href]")) urls.add(a.href);
  // Vídeos, audios e iframes (p. ej. un YouTube incrustado). "blob:" no sirve fuera.
  for (const m of document.querySelectorAll("video[src], audio[src], source[src], iframe[src]")) {
    if (!m.src.startsWith("blob:")) urls.add(m.src);
  }
  return { titulo: document.title, urls: [...urls] };
}

function enlacesDeLaSeleccion() {
  const seleccion = getSelection();
  const urls = new Set();
  // containsNode(nodo, true): ¿está el enlace (aunque sea en parte) dentro de lo seleccionado?
  for (const a of document.querySelectorAll("a[href]")) {
    if (seleccion.containsNode(a, true)) urls.add(a.href);
  }
  // Y los enlaces escritos como texto ("descárgalo de https://...").
  for (const url of seleccion.toString().match(/https?:\/\/[^\s<>"']+/g) || []) urls.add(url);
  return { titulo: document.title, urls: [...urls] };
}

async function leerDeLaPestana(idPestana, funcion) {
  const [resultado] = await chrome.scripting.executeScript({ target: { tabId: idPestana }, func: funcion });
  return resultado.result;
}

async function capturarPagina(pestana, funcion = enlacesDeLaPagina) {
  try {
    const { titulo, urls } = await leerDeLaPestana(pestana.id, funcion);
    // Cada enlace va con tu sesión (las cookies de SU web) y con la página como Referer:
    // así el capturador comprueba y baja, por ejemplo, un vídeo de YouTube con límite de
    // edad como si fueras tú. Las cookies se leen una vez por web (no una por enlace).
    const porWeb = new Map();
    const enlaces = [];
    for (const url of urls.filter(esWeb)) {
      const web = new URL(url).host;
      if (!porWeb.has(web)) porWeb.set(web, await cookiesDe(url));
      enlaces.push({ url, referer: pestana.url || "", cookies: porWeb.get(web) });
    }
    await enviar("capturar", enlaces, titulo, pestana.id);
  } catch (error) {
    // Páginas del propio navegador (chrome://, la tienda de extensiones...) no se dejan leer.
    avisar(texto("no_leer_pagina", error.message));
  }
}

async function descargarPagina(pestana) {
  if (!esWeb(pestana.url)) {
    avisar(texto("no_descargable"));
    return;
  }
  await enviar("descargar", [await enlaceCompleto(pestana.url, "", pestana.title)], "", pestana.id);
}

// --------------------------------------------------------------------------------------
// Menús del botón derecho
// --------------------------------------------------------------------------------------

function crearMenus() {
  // removeAll primero: si ya existían (al reiniciar el navegador), no se duplican.
  chrome.contextMenus.removeAll(() => {
    const menus = [
      ["enlace", ["link"]],
      ["medio", ["video", "audio", "image"]],
      ["seleccion", ["selection"]],
      ["pagina", ["page"]],
      ["pagina_descargar", ["page"]],
    ];
    for (const [id, contexts] of menus) {
      chrome.contextMenus.create({ id, title: texto(`menu_${id}`), contexts });
    }
  });
}

chrome.runtime.onInstalled.addListener(crearMenus);
chrome.runtime.onStartup.addListener(crearMenus);

chrome.contextMenus.onClicked.addListener(async (info, pestana) => {
  switch (info.menuItemId) {
    case "enlace":
      // linkText solo existe en Firefox; en Chrome el programa saca el nombre del servidor.
      await enviar("descargar", [await enlaceCompleto(info.linkUrl, info.pageUrl, info.linkText || "")],
                   "", pestana?.id);
      break;
    case "medio": {
      // Los vídeos de muchas webs son "blob:" (trozos que arma la página): no se pueden
      // bajar sueltos, pero yt-dlp sabe sacar el vídeo de la página.
      const url = esWeb(info.srcUrl) ? info.srcUrl : info.pageUrl;
      await enviar("descargar", [await enlaceCompleto(url, info.pageUrl)], "", pestana?.id);
      break;
    }
    case "seleccion":
      await capturarPagina(pestana, enlacesDeLaSeleccion);
      break;
    case "pagina":
      await capturarPagina(pestana);
      break;
    case "pagina_descargar":
      await descargarPagina(pestana);
      break;
  }
});

// --------------------------------------------------------------------------------------
// Interceptar las descargas del navegador (opcional, como IDM)
// --------------------------------------------------------------------------------------

chrome.downloads.onCreated.addListener(async (descarga) => {
  const { interceptar } = await chrome.storage.local.get({ interceptar: false });
  const url = descarga.finalUrl || descarga.url;
  // Solo enlaces web normales (no "blob:" ni "data:", que son datos de la propia página)
  // y no las que inicia otra extensión.
  if (!interceptar || !esWeb(url) || descarga.byExtensionId) return;
  // Si el programa está cerrado, que la baje el navegador como siempre: mejor eso que
  // hacerte esperar.
  if (!(await programaAbierto())) return;

  await chrome.downloads.cancel(descarga.id).catch(() => {});
  const [ahora] = await chrome.downloads.search({ id: descarga.id });
  if (ahora && ahora.state === "complete") return;  // era tan pequeña que ya terminó
  chrome.downloads.erase({ id: descarga.id }).catch(() => {});   // fuera de la lista del navegador

  const nombre = (descarga.filename || "").split(/[\\/]/).pop();
  await enviar("descargar", [await enlaceCompleto(url, descarga.referrer || "", nombre)]);
});

// --------------------------------------------------------------------------------------
// Mensajes de la ventanita del botón (ventana.js)
// --------------------------------------------------------------------------------------

chrome.runtime.onMessage.addListener((mensaje, _remitente, responder) => {
  (async () => {
    switch (mensaje.tipo) {
      case "estado":
        return await programaAbierto();
      case "abrir":
        await abrirPrograma(mensaje.pestana?.id);
        return await esperarPrograma();
      case "descargar_pagina":
        return await descargarPagina(mensaje.pestana);
      case "capturar_pagina":
        return await capturarPagina(mensaje.pestana);
    }
  })().then(responder);
  return true;   // "responderé más tarde" (la respuesta es asíncrona)
});
