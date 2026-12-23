/* ======================================================================
   v2 · El jardín de luces — motor nuevo.
   La escena se construye aquí a partir de /api/escena (JSON). Nada del
   motor anterior: misma voz del servidor, mismo /api/intento.
   ====================================================================== */
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const PAL = { 1:'uno',2:'dos',3:'tres',4:'cuatro',5:'cinco',6:'seis',7:'siete',8:'ocho',9:'nueve',10:'diez' };

  const S = { i: 0, total: 12, data: null, terminado: false, cerrado: false, fallos: 0, empezado: Date.now(), mudo: false, pista: false, iniciado: false };
  let ctx = null, fuente = null, turno = 0, hablando = false;
  let ultimoFallo = 0;
  const cache = new Map();          // url de voz -> AudioBuffer (lo descargado)
  const enVuelo = new Map();        // url -> promesa de descarga (se comparte)
  let cola = [], actual = null, bombeando = false;
  let temporizadoresMarca = [];     // avisos visuales sincronizados con un WAV

  // ---- registro de voz: cada frase deja rastro en el log del servidor para
  // poder revisar la fluidez sin oírlo (docker logs | grep voz) ----
  // Los eventos se acumulan y salen en un solo POST (antes: un beacon por
  // evento, 40-55 peticiones por paso).
  const pendientesLog = [];
  let relojLog = 0;
  function volcarLog() {
    relojLog = 0;
    if (!pendientesLog.length) return;
    const lote = pendientesLog.splice(0);
    try {
      const cuerpo = JSON.stringify(lote);
      if (navigator.sendBeacon) {
        navigator.sendBeacon('/api/log', new Blob([cuerpo], { type: 'application/json' }));
      } else {
        fetch('/api/log', { method: 'POST', body: cuerpo, headers: { 'Content-Type': 'application/json' }, keepalive: true });
      }
    } catch (e) { /* el registro nunca rompe el juego */ }
  }
  function vozEvento(tipo, datos) {
    try {
      pendientesLog.push(Object.assign({ t: Math.round(performance.now()), tipo, i: S.i, cat: 'voz' }, datos || {}));
      if (pendientesLog.length >= 24) return volcarLog();
      if (!relojLog) relojLog = setTimeout(volcarLog, 2000);
    } catch (e) { /* nunca rompe el juego */ }
  }
  // Eventos de interfaz (pulsos, errores, red): mismo buzón que la voz, pero
  // el servidor los marca [ui] y los guarda en la tabla `eventos`.
  function uiEvento(tipo, datos) {
    try {
      pendientesLog.push(Object.assign({ t: Math.round(performance.now()), tipo, i: S.i, cat: 'ui' }, datos || {}));
      if (pendientesLog.length >= 24) return volcarLog();
      if (!relojLog) relojLog = setTimeout(volcarLog, 2000);
    } catch (e) { /* nunca rompe el juego */ }
  }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') volcarLog(); });
  window.addEventListener('pagehide', volcarLog);

  // fetch con tope de tiempo: en el móvil una petición puede quedarse colgada
  // y sin esto la pantalla no avanzaba nunca (ni la voz, ni el intento, ni la
  // escena siguiente). Todo lo que cruza la red pasa por aquí.
  async function pedir(url, opciones, ms, leer) {
    const ctl = new AbortController();
    const reloj = setTimeout(() => ctl.abort(), ms || 6000);
    try {
      const r = await fetch(url, { ...(opciones || {}), signal: ctl.signal });
      // El tope cubre también el cuerpo: si `json()` se queda colgado (red que
      // corta a medias), el reloj sigue vivo hasta leerlo.
      if (leer === 'json') return { r, datos: await r.json() };
      if (leer === 'buffer') return { r, datos: await r.arrayBuffer() };
      return { r };
    } finally { clearTimeout(reloj); }
  }

  // ------------------------------------------------------------- audio ---
  // Un solo locutor: las frases se ponen EN COLA y suenan una detrás de otra
  // sin solaparse (antes cada decir() cortaba a la anterior y dos respuestas
  // de red desordenadas se pisaban). `cortarVoz()` vacía la cola y calla lo
  // que esté sonando: se usa al cambiar de escena o al acertar.
  function despertarAudio() {
    if (!ctx) {
      const C = window.AudioContext || window.webkitAudioContext;
      if (C) ctx = new C();
      vozEvento('audio', { estado: ctx ? ctx.state : 'sin_ctx' });
      if (ctx) {
        ctx.onstatechange = () => {
          vozEvento('audio', { estado: ctx.state });
          if (ctx.state === 'running') bombear();   // lo que quedó en pausa, sigue
        };
      }
    }
    if (ctx && ctx.state === 'suspended') {
      ctx.resume().catch(() => {});
    }
  }
  function urlVoz(texto) {
    return '/api/voz?t=' + encodeURIComponent(texto) + '&v=' +
      ((S.data && S.data.versionVoz) || '');
  }
  function guardarCache(url, bufer) {
    cache.delete(url); cache.set(url, bufer);
    if (cache.size > 48) cache.delete(cache.keys().next().value);
  }
  // Una sola descarga por frase aunque la pidan `calentar` y `decir` a la vez.
  function descargar(texto) {
    const url = urlVoz(texto);
    if (enVuelo.has(url)) return enVuelo.get(url);
    const p = (async () => {
      const t1 = performance.now();
      for (let intento = 1; intento <= 2; intento += 1) {
        try {
          const res = await pedir(url, null, 9000, 'buffer');
          if (!res.r.ok) {
            vozEvento(intento === 1 ? 'reintento' : 'error', { texto, motivo: 'http' + res.r.status, intento });
            if (intento < 2) { await new Promise(r => setTimeout(r, 300)); continue; }
            return null;
          }
          if (!ctx) return null;
          const bufer = await ctx.decodeAudioData(res.datos);
          guardarCache(url, bufer);
          vozEvento('baja', { texto, ms: Math.round(performance.now() - t1), intento });
          return bufer;
        } catch (e) {
          vozEvento(intento === 1 ? 'reintento' : 'error', { texto, motivo: 'red', intento });
          if (intento < 2) await new Promise(r => setTimeout(r, 300));
        }
      }
      return null;
    })().finally(() => enVuelo.delete(url));
    enVuelo.set(url, p);
    return p;
  }
  function calentar(texto) {
    // Deja el audio en caché desde ya: cuando toque sonar no se espera al TTS.
    if (!texto || !ctx || S.mudo) return;
    const url = urlVoz(texto);
    if (cache.has(url)) return;
    descargar(texto).catch(() => {});
  }
  function limpiarMarcas() {
    for (const t of temporizadoresMarca) clearTimeout(t);
    temporizadoresMarca = [];
  }
  function cortarVoz(motivo) {
    const sonaba = actual ? actual.texto : '';
    const n = cola.length;
    turno += 1;
    limpiarMarcas();
    const pend = cola; cola = [];
    const act = actual; actual = null;
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya */ } fuente = null; }
    hablando = false;
    const g = $('#bocadillo'); if (g) g.classList.remove('hablando');
    if (act || n) vozEvento('corte', { motivo, sonaba, q: n });
    if (act && act.resolver) act.resolver('cortada');
    pend.forEach(x => { if (x.resolver) x.resolver('cortada'); });
  }
  // Un golpecito musical corto para los aciertos que no llevan frase (cada
  // ficha que entra en la caja o en un plato). Antes se repetía «¡Dentro!» una
  // vez por ficha, que con cuatro fichas era un eco.
  function tintinear(freq) {
    if (!ctx || ctx.state !== 'running' || S.mudo) return;
    try {
      const t = ctx.currentTime;
      const osc = ctx.createOscillator(), g = ctx.createGain();
      const f = freq || 880;
      osc.type = 'sine';
      osc.frequency.setValueAtTime(f, t);
      osc.frequency.exponentialRampToValueAtTime(f * 1.45, t + 0.08);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.06, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.17);
      osc.connect(g); g.connect(ctx.destination);
      osc.start(t); osc.stop(t + 0.19);
    } catch (e) { /* el efecto es opcional */ }
  }
  async function reproducir(texto, mio, marcas, alMarca) {
    if (S.mudo) { vozEvento('mudo', { texto }); return 'mudo'; }
    if (!ctx) { vozEvento('sin_ctx', { texto }); return 'error'; }
    if (ctx.state !== 'running') {
      try { await Promise.race([ctx.resume(), new Promise(r => setTimeout(r, 500))]); } catch (e) { /* sigue */ }
      if (ctx.state !== 'running') { vozEvento('suspendido', { texto }); return 'suspendido'; }
    }
    const url = urlVoz(texto);
    let bufer = cache.get(url), origen = 'cache';
    if (bufer) guardarCache(url, bufer);
    else {
      const b = await descargar(texto);
      bufer = b || cache.get(url);
      origen = 'red';
      if (!bufer) return 'error';
    }
    if (mio !== turno) { vozEvento('descartada', { texto }); return 'cortada'; }
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya */ } }
    const nodo = ctx.createBufferSource();
    nodo.buffer = bufer; nodo.connect(ctx.destination);
    fuente = nodo;   // para detener la voz y para el silencio
    const dur = bufer.duration || 2.5;
    const t0 = performance.now();
    vozEvento('suena', { texto, origen, dur: Math.round(dur * 1000) / 1000 });
    let tope = 0;
    limpiarMarcas();
    const fin = await new Promise(res => {
      let hecho = false;
      const cerrar = (m) => { if (!hecho) { hecho = true; clearTimeout(tope); if (fuente === nodo) fuente = null; res(m); } };
      nodo.onended = () => cerrar('ok');
      tope = setTimeout(() => cerrar('tope'), Math.round((dur + 1.2) * 1000));
      try {
        nodo.start();
        if (marcas && alMarca) {
          marcas.forEach((s, k) => {
            const ms = Math.max(0, Math.round(s * 1000) - 30);
            temporizadoresMarca.push(setTimeout(() => {
              if (mio === turno) { try { alMarca(k); } catch (e) { /* no */ } }
            }, ms));
          });
        }
      } catch (e) { cerrar('error'); }
    });
    vozEvento('fin', { texto, r: fin, ms: Math.round(performance.now() - t0) });
    return fin;
  }
  function bombear() {
    if (bombeando || !cola.length) return;
    bombeando = true;
    (async () => {
      try {
        while (cola.length) {
          const x = cola.shift();
          actual = x;
          const mio = turno;
          // El siguiente de la cola se va descargando mientras suena este
          if (cola.length) calentar(cola[0].texto);
          const globo = $('#bocadillo'); if (globo) globo.classList.add('hablando');
          hablando = true;
          let r;
          try { r = await reproducir(x.texto, mio, x.marcas, x.alMarca); } catch (e) { r = 'error'; }
          if (actual === x) actual = null;
          if (r === 'suspendido') {
            // El móvil durmió el AudioContext (bloqueo, otra app). La frase no
            // se oye, pero NO se hace esperar a la pantalla: se resuelve y se
            // sigue. Cualquier toque despierta el audio (pointerdown global) y
            // el contexto avisa por onstatechange; la próxima frase ya sale.
            vozEvento('pausa', { texto: x.texto });
          }
          if (!cola.length) {
            hablando = false;
            if (globo) globo.classList.remove('hablando');
          }
          if (x.resolver) x.resolver(r);
        }
      } finally {
        bombeando = false;
        if (cola.length) bombear();      // algo entró justo al terminar el bucle
      }
    })();
  }
  function decir(texto, opciones) {
    if (!texto) return Promise.resolve('vacio');
    const o = opciones || {};
    const it = { texto: String(texto), resolver: null, marcas: o.marcas || null, alMarca: o.alMarca || null };
    const p = new Promise(res => { it.resolver = res; });
    cola.push(it);
    vozEvento('encola', { texto: it.texto, q: cola.length + (actual ? 1 : 0) });
    bombear();
    return p;
  }

  // --------------------------------------------------------- utilidades ---
  function el(tag, cls, txt) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt !== undefined) n.textContent = txt;
    return n;
  }
  function img(id) {
    // El arte de una familia es el mismo aunque cambie el número de instancia
    // (`tenedor-1`..`tenedor-5`): canonicalizar ahorra 32 peticiones y 199 KB
    // por sesión de doce pasos y sigue pasando por ARTE.
    const canon = String(id || '').replace(/-\d+$/, '');
    const i = document.createElement('img');
    i.src = '/img/' + canon + '.svg?v=' + (S.data.versionImg || '');
    i.alt = ''; i.draggable = false;
    return i;
  }
  const precargas = [];
  function precargarEscena(d) {
    // Adelanta las imágenes de la escena que ya viene en /api/intento: para
    // cuando el niño toca y se monta la siguiente pantalla ya están en caché.
    try {
      const esc = (d && d.escalon) || {};
      const ids = [...(esc.imagenes || []), ...(esc.patron || [])];
      if (esc.palabra) ids.push(String(esc.palabra).toLowerCase() + '-1');
      if (esc.silabas) ids.push(String(esc.silabas && esc.palabra ? esc.palabra : '').toLowerCase() + '-1');
      if (esc.grupos && esc.imagenes) ids.push(...esc.imagenes);
      const vistos = new Set();
      ids.forEach(id => {
        if (!id) return;
        const canon = String(id).replace(/-\d+$/, '');
        if (vistos.has(canon) || vistos.size >= 12) return;
        vistos.add(canon);
        const im = new Image();
        im.src = '/img/' + canon + '.svg?v=' + ((d && d.versionImg) || S.data.versionImg || '');
        precargas.push(im);
      });
      if (precargas.length > 40) precargas.splice(0, precargas.length - 40);
    } catch (e) { /* precargar es opcional */ }
  }
  function barajar(a) { return a.map(v => [Math.random(), v]).sort((x, y) => x[0] - y[0]).map(v => v[1]); }
  // Un toque infantil dura mucho más que un clic de ratón: el dedo se apoya,
  // aguanta y levanta. El navegador puede cancelar el clic (selección, menú
  // contextual), así que la respuesta se resuelve en pointerup si el dedo
  // empezó y terminó en el mismo botón. El clic de teclado o de
  // `element.click()` sigue valiendo (y no se duplica con el de pointerup).
  function pulsar(elx, fn, nombre) {
    let pid = null, t0 = 0, ultimo = -1e9;
    const dentro = (e) => {
      const r = elx.getBoundingClientRect();
      return e.clientX >= r.left - 2 && e.clientX <= r.right + 2 &&
             e.clientY >= r.top - 2 && e.clientY <= r.bottom + 2;
    };
    elx.addEventListener('pointerdown', (e) => { pid = e.pointerId; t0 = performance.now(); });
    elx.addEventListener('pointerup', (e) => {
      if (pid === null || e.pointerId !== pid) return;
      pid = null; ultimo = performance.now();
      if (!dentro(e)) {
        // El dedo se fue del botón antes de levantar: no es una respuesta.
        uiEvento('pulso', { ok: false, motivo: 'fuera', ms: Math.round(ultimo - t0), q: String(nombre || '') });
        return;
      }
      uiEvento('pulso', { ok: true, ms: Math.round(ultimo - t0), q: String(nombre || '') });
      fn(e);
    });
    elx.addEventListener('pointercancel', () => {
      if (pid !== null) uiEvento('pulso', { ok: false, motivo: 'cancel', ms: Math.round(performance.now() - t0), q: String(nombre || '') });
      pid = null;
    });
    elx.addEventListener('click', (e) => {
      if (performance.now() - ultimo < 700) return;
      pid = null; ultimo = performance.now();
      uiEvento('pulso', { ok: true, ms: 0, q: String(nombre || ''), via: 'click' });
      fn(e);
    });
    elx.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault(); ultimo = performance.now();
      uiEvento('pulso', { ok: true, ms: 0, q: String(nombre || ''), via: 'teclado' });
      fn(e);
    });
  }
  function voz() { return (S.data && S.data.actividad.voz) || {}; }
  function refuerzo() { const r = voz().refuerzo || []; return r[S.fallos > 0 ? 1 : 0] || r[0] || '¡Muy bien!'; }

  function pips(indice, total) {
    const c = $('#pips'); c.innerHTML = '';
    c.setAttribute('role', 'progressbar');
    c.setAttribute('aria-valuemin', '0');
    c.setAttribute('aria-valuemax', String(total));
    c.setAttribute('aria-valuenow', String(indice));
    for (let k = 0; k < total; k++) {
      const d = el('span', 'pip' + (k < indice ? ' hecho' : (k === indice ? ' ahora' : '')));
      c.appendChild(d);
    }
  }
  function destellos(elx) {
    if (!elx) return;
    const r = elx.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const col = ['#ffe08a', '#b7f56b', '#3fe0c5', '#ff93b5', '#ffffff'];
    for (let k = 0; k < 16; k++) {
      const d = el('div', 'destello');
      const ang = Math.random() * Math.PI * 2, dist = 50 + Math.random() * 90;
      d.style.left = cx + 'px'; d.style.top = cy + 'px';
      d.style.background = col[k % col.length];
      d.style.setProperty('--dx', Math.cos(ang) * dist + 'px');
      d.style.setProperty('--dy', Math.sin(ang) * dist + 'px');
      d.style.width = d.style.height = (6 + Math.random() * 8) + 'px';
      document.body.appendChild(d);
      setTimeout(() => d.remove(), 800);
    }
    const luz = document.querySelector('.lucecita') || (() => { const l = el('div', 'lucecita'); document.body.appendChild(l); return l; })();
    luz.classList.add('on'); setTimeout(() => luz.classList.remove('on'), 260);
  }
  function aro(elx) { const a = el('span', 'aro'); elx.appendChild(a); setTimeout(() => a.remove(), 650); }
  // Número flotante encima de un objeto (los <img> no pueden tener hijos: el
  // globo va en <body>, en coordenadas de pantalla, y se borra al cambiar de escena).
  function badgeSobre(elx, n) {
    const r = elx.getBoundingClientRect();
    const b = el('span', 'num-badge', String(n));
    b.style.left = (r.right - 11) + 'px';
    b.style.top = (r.top - 8) + 'px';
    document.body.appendChild(b);
    return b;
  }
  // Cortes de voz de un conteo continuo («uno, dos, tres.»): devuelve el inicio
  // de cada número para encender el globo a la vez que suena. El WAV lo genera
  // Piper con pausas de coma; se detectan por energía (4 % del máximo, huecos
  // de >= 80 ms). Si no cuadra el número de tramos, se devuelve null y se usa
  // un reparto proporcional.
  function marcasDeConteo(bufer, n) {
    try {
      const datos = bufer.getChannelData(0);
      const sr = bufer.sampleRate;
      const win = Math.max(1, Math.round(sr * 0.02));
      const marcos = [];
      let maxRms = 0;
      for (let i = 0; i + win <= datos.length; i += win) {
        let s = 0;
        for (let j = 0; j < win; j++) { const v = datos[i + j]; s += v * v; }
        const r = Math.sqrt(s / win);
        marcos.push(r);
        if (r > maxRms) maxRms = r;
      }
      if (!maxRms) return null;
      const umbral = maxRms * 0.04;
      const intervalos = [];
      let ini = -1;
      for (let k = 0; k < marcos.length; k++) {
        if (marcos[k] >= umbral) { if (ini < 0) ini = k; }
        else if (ini >= 0) { intervalos.push([ini * win / sr, k * win / sr]); ini = -1; }
      }
      if (ini >= 0) intervalos.push([ini * win / sr, marcos.length * win / sr]);
      const unidos = [];
      for (const [a, b] of intervalos) {
        const u = unidos[unidos.length - 1];
        if (u && a - u[1] < 0.085) u[1] = b;
        else unidos.push([a, b]);
      }
      const tramos = unidos.filter(([a, b]) => b - a >= 0.08);
      if (tramos.length === n) return tramos.map(x => x[0]);
      return null;
    } catch (e) { return null; }
  }

  // Cuenta en voz alta con UNA frase natural («uno, dos, tres») y enciende cada
  // número en el instante en que se oye. Antes eran N WAVs de una palabra con
  // duraciones muy distintas (uno 0,33 s, cinco 0,79 s) y 90 ms de espera entre
  // ellos: sonaba a trompicones y a velocidades distintas.
  async function numerar(elementos, desde, callar) {
    const n0 = desde || 1;
    const total = elementos.length;
    if (!total) return n0 - 1;
    const pintar = (k) => {
      const o = elementos[k];
      if (!o || o.classList.contains('contada')) return;
      badgeSobre(o, n0 + k);
      try { o.classList.add('contada'); } catch (e) { /* no */ }
      vozEvento('num', { n: n0 + k });
    };
    const soloVisual = async () => {
      for (let k = 0; k < total; k += 1) {
        pintar(k);
        await new Promise(r => setTimeout(r, 70));
      }
    };
    if (callar || !ctx || ctx.state !== 'running' || S.mudo) {
      await soloVisual();
      return n0 + total - 1;
    }
    const palabras = [];
    for (let k = 0; k < total; k += 1) palabras.push(PAL[n0 + k] || String(n0 + k));
    const frase = palabras.join(', ') + '.';
    let bufer = null;
    try { bufer = await descargar(frase); } catch (e) { bufer = null; }
    if (!bufer) { await soloVisual(); return n0 + total - 1; }
    let marcas = marcasDeConteo(bufer, total);
    if (!marcas) {
      const dur = bufer.duration || 2.5;
      marcas = Array.from({ length: total }, (_, k) => dur * (k + 0.15) / total);
    }
    await decir(frase, { marcas, alMarca: (k) => pintar(k) });
    // Red de seguridad: si el corte dejó algún número sin encender, se pinta.
    for (let k = 0; k < total; k += 1) pintar(k);
    return n0 + total - 1;
  }

  // ----------------------------------------------------------- arrastre ---
  // Arrastrar de verdad: una copia flotante sigue al dedo, el destino se
  // enciende al pasar por encima y al soltar cae ahí. Tocar (ficha y luego
  // destino) también vale: a los cuatro años el arrastre fino no siempre sale.
  let ultimoArrastre = 0;
  function arrastrarFicha(ficha, destinos, alSoltar) {
    let origen = null, fantasma = null, movido = false, destino = null, pid = null;
    const apagar = () => destinos.forEach(d => d.classList.remove('listo'));

    const mover = (e) => {
      if (!origen || (pid !== null && e.pointerId !== pid)) return;
      if (!movido && Math.hypot(e.clientX - origen.x, e.clientY - origen.y) < 8) return;
      if (!movido) {
        movido = true;
        fantasma = ficha.cloneNode(true);
        fantasma.className = 'ficha fantasma';
        document.body.appendChild(fantasma);
        ficha.style.visibility = 'hidden';
        if (navigator.vibrate) { try { navigator.vibrate(8); } catch (err) { /* no */ } }
      }
      // 28 px por encima del dedo: la mano tapa lo que arrastra si va centrada.
      fantasma.style.left = (e.clientX - 36) + 'px';
      fantasma.style.top = (e.clientY - 72) + 'px';
      const bajo = document.elementFromPoint(e.clientX, e.clientY);
      const en = bajo && bajo.closest ? bajo.closest('[data-destino]') : null;
      destino = (en && destinos.indexOf(en) >= 0) ? en : null;
      destinos.forEach(d => d.classList.toggle('listo', d === destino));
    };
    const terminar = (e) => {
      if (!origen) return;
      origen = null;
      document.removeEventListener('pointermove', mover);
      document.removeEventListener('pointerup', terminar);
      document.removeEventListener('pointercancel', terminar);
      const fue = movido, r = destino;
      movido = false; destino = null; pid = null;
      apagar();
      if (fantasma) { fantasma.remove(); fantasma = null; }
      ficha.style.visibility = '';
      if (fue) {
        ultimoArrastre = Date.now();
        if (r) alSoltar(r);
      }
    };
    ficha.addEventListener('pointerdown', (e) => {
      if (S.terminado) return;
      origen = { x: e.clientX, y: e.clientY };
      movido = false; destino = null; pid = e.pointerId;
      // Se escucha en el documento: la ficha puede quedarse sin captura (el
      // CDP y algunos WebView no la dan) y sin esto la copia no se movía.
      document.addEventListener('pointermove', mover);
      document.addEventListener('pointerup', terminar);
      document.addEventListener('pointercancel', terminar);
    });
  }

  // --------------------------------------------------------- resolución ---
  function reaccion(clase) {
    const c = $('#careta');
    if (!c) return;
    c.classList.remove('salta', 'duda'); void c.offsetWidth; c.classList.add(clase);
    setTimeout(() => c.classList.remove(clase), 700);
  }

  // El último aviso que arrancó al pulsar un botón (un número, una letra). Si
  // el toque resulta fallido, la ayuda se encola detrás en vez de cortarlo a
  // mitad de palabra.
  let vozDeBoton = 0;
  function previa(texto) {
    if (!texto) return;
    vozDeBoton += 1;
    const token = vozDeBoton;
    decir(texto).then(() => { if (vozDeBoton === token) vozDeBoton = 0; });
  }

  function fallo(elx) {
    // Doble toque del mismo fallo = un solo fallo (si no, salta la pista).
    const ahora = Date.now();
    if (ahora - ultimoFallo < 350) return;
    ultimoFallo = ahora;
    S.fallos += 1;
    reaccion('duda');
    if (elx) { elx.classList.add('mal'); setTimeout(() => elx.classList.remove('mal'), 420); }
    // Si venía de pulsar un botón, se deja terminar su número («Es cinco.») y
    // la ayuda entra detrás; si no, se corta la consigna para oírla ya.
    if (vozDeBoton) vozDeBoton = 0;
    else cortarVoz('fallo');
    if (S.fallos === 1) decir(voz().ayuda || 'Mira otra vez.');
    else { decir('Casi. Mira otra vez.'); senalar(); }
  }
  function senalar() {
    const ok = document.querySelector('[data-ok="1"]');
    if (ok) { ok.classList.add('pista'); S.pista = true; }
  }
  async function pedirIntento(acierto, ayuda) {
    const ms = Date.now() - S.empezado;
    const cuerpo = JSON.stringify({ indice: S.i, acierto, ayuda, ms });
    for (let n = 0; n < 2; n += 1) {
      try {
        const env = await pedir('/api/intento', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: cuerpo,
        }, 5000, 'json');
        if (env.r.ok) return env.datos;
        if (env.r.status === 401) { location.href = '/entrar'; return null; }
      } catch (e) { /* se reintenta una vez */ }
    }
    return null;
  }
  async function trasIntento(res) {
    if (res && res.fin) { cerrar(res.motivo || 'fin'); return; }
    // El servidor devuelve la escena siguiente en la misma respuesta (un viaje
    // de red por paso). Si no viene —reintento fallido—, se pide aparte.
    if (res && res.escena && aplicar(S.i + 1, res.escena)) return;
    await cargar(S.i + 1);
  }
  function nivelAyuda() {
    // 0 solo · 1 con pista · 2 guiado (se le señaló y la tocó): así el servidor
    // puede bajar el nivel cuando toca.
    return S.pista ? 2 : (S.fallos > 0 ? 1 : 0);
  }
  function vuelaEstrella(origen) {
    const pip = document.querySelector('.pip.ahora') || document.querySelector('.pip.hecho');
    if (!origen || !pip) return;
    const a = origen.getBoundingClientRect(), b = pip.getBoundingClientRect();
    const s = el('span', 'vuela');
    s.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2l2.9 6.2 6.8.8-5 4.7 1.3 6.7L12 17.1 6 20.4l1.3-6.7-5-4.7 6.8-.8z" fill="#ffd75e" stroke="#b67a00" stroke-width="1.2"/></svg>';
    s.style.left = (a.left + a.width / 2 - 10) + 'px';
    s.style.top = (a.top + a.height / 2 - 14) + 'px';
    s.style.setProperty('--dx', (b.left + b.width / 2 - (a.left + a.width / 2)) + 'px');
    s.style.setProperty('--dy', (b.top + b.height / 2 - (a.top + a.height / 2)) + 'px');
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 800);
  }

  async function exito(elx, frase, explicar) {
    if (elx) aro(elx);
    reaccion('salta');
    vuelaEstrella(elx);
    destellos(elx || $('#opciones'));
    if (navigator.vibrate) { try { navigator.vibrate([18, 30, 18]); } catch (e) { /* no */ } }
    const es = $('#escena'); if (es) es.classList.add('explicando');
    // Con el acierto ya no se puede tocar nada: los botones quedan desactivados.
    document.querySelectorAll('#opciones button').forEach(x => { x.disabled = true; });
    // Lo que quede en cola (varios «¡Dentro!» de una caja, la consigna) se
    // calla: lo que toca es la explicación y el refuerzo de este acierto.
    cortarVoz('exito');
    // El intento sale a la red ya: mientras se cuenta la explicación, el
    // servidor ya está mandando la escena siguiente (se solapan, no se suman).
    const promesa = pedirIntento(true, nivelAyuda());
    const une = (a, b) => (a ? String(a).replace(/[.!?…\s]+$/, '') + '. ' + b : b);
    const final = frase ? une(frase, refuerzo()) : refuerzo();
    // La frase final (frase + refuerzo) se calienta ya, mientras se explica:
    // antes se calentaba solo el refuerzo suelto, que no es la URL que suena.
    calentar(final);
    if (explicar) { try { await explicar(); } catch (e) { /* sigue */ } }
    const dicho = decir(final);
    const res = await promesa;
    // La consigna del paso siguiente se descarga mientras suena el refuerzo:
    // al montar ya está en caché y arranca sin hueco.
    if (res && res.escena && res.escena.actividad) {
      calentar(((res.escena.actividad || {}).voz || {}).instruccion || '');
      precargarEscena(res.escena);
    }
    // Tope de seguridad: la consigna final ya se calentó mientras se explicaba.
    await Promise.race([dicho, new Promise(r => setTimeout(r, 6000))]);
    await trasIntento(res);
  }
  function resolver(elx, ok, alAcertar) {
    if (S.terminado) return;
    if (!ok) { fallo(elx); return; }
    S.terminado = true;
    cortarVoz('acierto');
    elx.classList.add('bien');
    let frase = null, explicar = null;
    if (alAcertar) {
      try {
        const r = alAcertar();
        if (r && typeof r === 'object') { frase = r.frase; explicar = r.explicar; }
        else frase = r;
      } catch (e) { /* sigue */ }
    }
    exito(elx, frase, explicar);
  }

  // ---------------------------------------------------------- construir ---
  function botonesNum(valores, correcta, alAcertar) {
    const caja = $('#opciones');
    valores.forEach(v => {
      const b = el('button', 'num', String(v));
      if (Number(v) === Number(correcta)) b.dataset.ok = '1';
      // Pulsar la respuesta correcta no la recita: el acierto cortaba esa voz
      // a la mitad y luego el número salía tres veces seguidas. Soltar una
      // equivocada sí la dice, con frase corta para que el ritmo sea parejo.
      b.addEventListener('pointerdown', () => {
        if (S.terminado || hablando || b.dataset.ok === '1') return;
        previa('Es ' + (PAL[v] || v) + '.');
      });
      pulsar(b, () => resolver(b, Number(v) === Number(correcta), alAcertar), 'num-' + v);
      caja.appendChild(b);
    });
  }
  function opcionesAlrededor(n, cuantas, max) {
    const tope = max || 10;
    const out = new Set([n]); let d = 1;
    while (out.size < cuantas && d < 9) {
      if (n - d >= 1) out.add(n - d);
      if (out.size < cuantas && n + d <= tope) out.add(n + d);
      d += 1;
    }
    return barajar([...out]);
  }

  function buildContar(act, esc, par) {
    const total = S.data.total_items;
    const lista = esc.imagenes || par.imagenes || [];
    const cont = el('div', 'objetos');
    cont.dataset.n = String(total);
    cont.setAttribute('role', 'img');
    cont.setAttribute('aria-label', (voz().instruccion || '') + ' ' + total);
    for (let k = 0; k < total; k++) {
      const o = img(lista[k % Math.max(1, lista.length)]);
      o.classList.add('obj');
      // Los objetos NO se tocan: tocar uno a uno se desincroniza (toques
      // repetidos, dedos que llegan antes que la voz) y confunde. Se miran y
      // la respuesta se elige tocando uno de los tres números.
      cont.appendChild(o);
    }
    $('#zona').appendChild(cont);
    botonesNum(opcionesAlrededor(total, 3), total, () => ({
      explicar: () => numerar(cont.querySelectorAll('.obj'), 1),
      frase: total === 1 ? 'Es uno.' : `Son ${PAL[total] || total}.`,
    }));
  }

  function buildElegir(act, esc, par) {
    const modo = act.modo || '';
    const zona = $('#zona'), caja = $('#opciones');
    const lista = esc.imagenes || par.imagenes || [];

    if (modo === 'suma') {
      const a = Number(esc.a || 0), b = Number(esc.b || 0);
      const cuenta = el('div', 'cuenta');
      cuenta.dataset.n = String(a + b);
      const g1 = el('div', 'grupo'), g2 = el('div', 'grupo');
      for (let k = 0; k < a; k++) g1.appendChild(img(lista[k % lista.length]));
      for (let k = 0; k < b; k++) g2.appendChild(img(lista[(a + k) % lista.length]));
      const res = el('div', 'resultado', '?');
      cuenta.append(g1, el('span', 'signo', '+'), g2, el('span', 'signo', '='), res);
      zona.appendChild(cuenta);
      cuenta.querySelectorAll('img').forEach(i => i.classList.add('obj'));
      // Al acertar se lee la cuenta en voz alta y el hueco se llena.
      botonesNum(opcionesAlrededor(a + b, 3), a + b, () => ({
        // Primero se cuentan todos seguidos (con el número encima de cada
        // balón: 1, 2… 3) y después se dice la cuenta: dos más uno son tres.
        explicar: async () => {
          // 1..a en voz alta y con globos; 2º grupo con globos mudos; y una
          // frase natural: «dos más uno son tres». Antes eran dos frases
          // sueltas («más uno» y «son tres») con ritmos muy distintos.
          const o1 = [...g1.children], o2 = [...g2.children];
          g1.classList.add('foco');
          await numerar(o1, 1);
          g1.classList.remove('foco');
          g2.classList.add('foco');
          await numerar(o2, 1, true);      // números encima, sin voz
          res.textContent = String(a + b); res.classList.add('lleno');
          // Continúa la cuenta que acaba de terminar en «seis»: «más dos son
          // ocho». Así no se repite «seis» dos veces seguidas al cambiar de
          // frase, y el ritmo es el de una sola explicación.
          await decir(`más ${PAL[b] || b} son ${PAL[a + b] || (a + b)}.`);
          g2.classList.remove('foco');
        },
      }));
      return;
    }

    if (modo === 'cifra') {
      const cifra = Number(esc.cifra || 0);
      const grupos = esc.grupos || [];
      const grande = el('button', 'cifra-grande', String(cifra));
      pulsar(grande, () => { if (!S.terminado && !hablando) decir('Es ' + (PAL[cifra] || cifra) + '.'); }, 'cifra-grande');
      zona.appendChild(grande);
      grupos.forEach(n => {
        const b = el('button', 'op-grupo');
        if (n === cifra) b.dataset.ok = '1';
        // Rejilla según la cantidad: 4 → 2×2, 6 → 3+3, 8 → 4+4, 10 → 5+5.
        // Con flex-wrap, el grupo de 9 partía en 8+1 y parecía un fallo.
        b.style.setProperty('--cols', n <= 4 ? 2 : (n <= 6 ? 3 : (n <= 8 ? 4 : 5)));
        for (let k = 0; k < n; k++) b.appendChild(img(lista[k % Math.max(1, lista.length)]));
        b.addEventListener('pointerdown', () => {
          if (S.terminado || hablando || b.dataset.ok === '1') return;
          previa('Hay ' + (PAL[n] || n) + '.');
        });
        pulsar(b, () => resolver(b, n === cifra, () => ({
          explicar: () => numerar(b.querySelectorAll('img'), 1),
          frase: `Ese grupo tiene ${PAL[cifra] || cifra}.`,
        })), 'grupo-' + n);
        caja.appendChild(b);
      });
      caja.classList.add('cifras');
      return;
    }

    if (modo === 'descomponer') {
      const nido = Number(esc.total_nido || par.total_nido || 4);
      const visibles = Number(esc.visibles || 0);
      const faltan = Math.max(0, nido - visibles);
      const cols = nido <= 4 ? 2 : (nido <= 6 ? 3 : 5);
      const fila = el('div', 'nido-fila');
      fila.style.setProperty('--sitio', 'clamp(56px, min(17vw, 14vh), 96px)');
      const hojas = [];
      const sitios = [];
      for (let k = 0; k < nido; k++) {
        const s = el('div', 'sitio');
        const o = img(lista[k % Math.max(1, lista.length)]);
        if (k < visibles) { s.appendChild(o); }
        else {
          const hoja = img('hoja'); hoja.classList.add('hoja');
          s.append(o, hoja); hojas.push(hoja);
        }
        sitios.push(s);
      }
      for (let k = 0; k < sitios.length; k += cols) {
        const linea = el('div', 'nido-linea');
        sitios.slice(k, k + cols).forEach(s => linea.appendChild(s));
        fila.appendChild(linea);
      }
      zona.appendChild(fila);
      const nom = n => PAL[n] || String(n);
      botonesNum(opcionesAlrededor(faltan, 3), faltan, () => ({
        explicar: async () => {
          hojas.forEach((h, k) => setTimeout(() => h.parentElement.classList.add('abierto'), k * 120));
          await new Promise(r => setTimeout(r, hojas.length * 120 + 200));
          await numerar([...fila.querySelectorAll('.sitio')], 1);
        },
        frase: visibles ? `${nom(visibles)} y ${nom(faltan)} son ${nom(nido)}.` : `Faltan ${nom(faltan)}.`,
      }));
      return;
    }

    if (modo === 'letra') {
      const letra = (esc.letra || 'E').trim();
      zona.appendChild(el('div', 'letra-grande', letra));
      // En el YAML `letras` es una lista; llegar como cadena era el fallo que
      // dejaba la pantalla sin botones (TypeError: .split is not a function).
      const crudo = par.letras;
      const pool = (Array.isArray(crudo) ? crudo : String(crudo || 'E,A,I,O,U,M,S,P,L').split(','))
        .map(l => String(l).trim().toLowerCase()).filter(Boolean);
      const correcta = letra.toLowerCase();
      const otras = barajar([...new Set(pool.filter(l => l !== correcta))]);
      const cuantas = Math.max(2, Number(esc.opciones || 3));
      const vals = barajar([correcta, ...otras.slice(0, cuantas - 1)]);
      vals.forEach(v => {
        const b = el('button', 'letra-op', v);
        if (v === correcta) b.dataset.ok = '1';
        b.addEventListener('pointerdown', () => {
          if (!S.terminado && !hablando && b.dataset.ok !== '1') previa(v);
        });
        pulsar(b, () => resolver(b, v === correcta), 'letra-' + v);
        caja.appendChild(b);
      });
      return;
    }

    if (modo === 'sonido') {
      const palabra = (esc.palabra || '').trim();
      const letra = (esc.letra || 'E').trim().toUpperCase();
      const alt = el('button', 'altavoz');
      alt.setAttribute('aria-label', 'Oír la palabra');
      alt.innerHTML = '<svg viewBox="0 0 48 48" fill="none" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<path d="M8 19h7l9-7v22l-9-7H8z" fill="#DDF1FF" stroke="#8FB6E0" stroke-width="2.6"/>' +
        '<path d="M31 17c3 3.5 3 10.5 0 14" stroke="#FFC24B" stroke-width="3"/>' +
        '<path d="M37 12c5.5 6 5.5 18 0 24" stroke="#FFD97A" stroke-width="3" opacity=".7"/></svg>';
      pulsar(alt, () => decir(palabra), 'altavoz');
      // El dibujo de la palabra apoya la escucha (la voz ya dice la palabra:
      // la imagen no revela la letra inicial, que es lo que se pregunta).
      if (palabra) {
        const dib = img(palabra.toLowerCase() + '-1');
        dib.classList.add('dibujo-palabra');
        zona.appendChild(dib);
      }
      zona.appendChild(alt);
      // La consigna ya dice la palabra («Elefante. ¿Con qué letra empieza?»);
      // decir la palabra sola aquí pisaba la consigna (turno de voz nuevo).
      const crudo = par.letras;
      const pool = (Array.isArray(crudo) ? crudo : String(crudo || 'E,A,I,O,U,M,S,P,L').split(','))
        .map(l => String(l).trim().toUpperCase()).filter(Boolean);
      const otras = barajar([...new Set(pool.filter(l => l !== letra))]);
      const cuantas = Math.max(2, Number(esc.opciones || 3));
      const vals = barajar([letra, ...otras.slice(0, cuantas - 1)]);
      vals.forEach(v => {
        const b = el('button', 'letra-op', v);
        if (v === letra) b.dataset.ok = '1';
        b.addEventListener('pointerdown', () => {
          if (!S.terminado && !hablando && b.dataset.ok !== '1') previa(v);
        });
        pulsar(b, () => resolver(b, v === letra), 'letra-sonido-' + v);
        caja.appendChild(b);
      });
      return;
    }

    if (modo === 'silabas') {
      // Leer juntando sílabas: la consigna enseña a juntar letras («eme con a:
      // ma») y el niño toca las sílabas en orden. Al terminar se ve el dibujo
      // de la palabra y se lee entera. Solo consonantes M, P, T y N.
      const crudoS = esc.silabas || par.silabas || [];
      const sil = (Array.isArray(crudoS) ? crudoS : String(crudoS || '').split(','))
        .map(s => String(s).trim().toUpperCase()).filter(Boolean);
      if (!sil.length) { setTimeout(() => { S.terminado = true; exito(null); }, 800); return; }
      const palabra = String(esc.palabra || sil.join('')).toUpperCase();
      const NOMBRE = { M: 'eme', P: 'pe', T: 'te', N: 'ene' };
      const VOCAL = { A: 'a', E: 'e', I: 'i', O: 'o', U: 'u' };
      const formula = s => (s.length === 2 && NOMBRE[s[0]] && VOCAL[s[1]])
        ? `La ${NOMBRE[s[0]]} con la ${VOCAL[s[1]]} suena ${s.toLowerCase()}.`
        : `Suena ${s.toLowerCase()}.`;
      const huecos = el('div', 'huecos silabas');
      sil.forEach((s, k) => {
        if (k > 0) huecos.appendChild(el('span', 'signo', '+'));
        const h = el('span', 'hueco-letra hueco-silaba');
        // La letra y la vocal, para que se vea el «M + A = MA» que suena.
        const pista = el('span', 'sil-letras');
        pista.append(el('b', '', s[0]), el('i', '', '+'), el('b', '', s[1]));
        h.appendChild(pista);
        huecos.appendChild(h);
      });
      huecos.appendChild(el('span', 'signo', '='));
      const res = el('span', 'silaba-res', '?');
      huecos.appendChild(res);
      zona.appendChild(huecos);
      let puestas = 0;
      const botones = [];
      // Distractores: nivel 1 solo las dos sílabas; desde el 2, una más que no toca.
      const nivelS = Number(esc.nivel || 1);
      const pozo = ['MA', 'ME', 'MI', 'MO', 'MU', 'PA', 'PE', 'PI', 'PO', 'PU',
                    'TA', 'TE', 'TI', 'TO', 'TU', 'NA', 'NE', 'NI', 'NO', 'NU'];
      const opciones = sil.slice();
      for (const cand of barajar(pozo)) {
        if (opciones.length >= sil.length + (nivelS >= 2 ? 1 : 0)) break;
        if (opciones.indexOf(cand) < 0) opciones.push(cand);
      }
      const marcarHueco = () => [...huecos.querySelectorAll('.hueco-silaba')].forEach((h, i) => h.classList.toggle('ahora', i === puestas));
      // La sílaba que toca va marcada con data-ok: así la pista (`senalar`) y
      // el QA saben cuál es la siguiente.
      const marcar = () => {
        botones.forEach(o => delete o.dataset.ok);
        if (puestas >= sil.length) return;
        const o = botones.find(x => !x.dataset.usada && x.textContent === sil[puestas]);
        if (o) o.dataset.ok = '1';
      };
      // Sílabas de UNA EN UNA: se dice «la te con la o suena to» y se espera a
      // que toque TO; solo entonces se pide la siguiente. Si toca otra, se lee
      // esa misma («la te con la a suena ta») y se repite la que toca.
      const boca = () => $('#bocadillo-txt');
      function pedir() {
        if (puestas >= sil.length) return;
        const toca = sil[puestas];
        const txt = boca(); if (txt) txt.textContent = '¿Dónde está ' + toca + '?';
        // PATATA lleva TA dos veces seguidas: no se repite la fórmula entera
        // («La te con la a suena ta» dos veces), solo se pide otra vez.
        const repetida = puestas > 0 && sil[puestas] === sil[puestas - 1];
        decir(repetida ? `Otra vez ${toca.toLowerCase()}.` : formula(toca));
      }
      barajar(opciones).forEach(s => {
        const b = el('button', 'letra-op silaba-op', s);
        pulsar(b, () => {
          if (S.terminado || b.dataset.usada) return;
          if (s === sil[puestas]) {
            b.dataset.usada = '1'; b.classList.add('usada'); b.disabled = true;
            const h = huecos.querySelectorAll('.hueco-silaba')[puestas];
            h.innerHTML = ''; h.appendChild(el('b', 'puesta', s));
            puestas += 1; marcarHueco(); marcar();
            cortarVoz('silaba');
            if (puestas === sil.length) {
              S.terminado = true;
              res.textContent = palabra; res.classList.add('lleno');
              const dibujo = el('img', 'dibujo-palabra');
              dibujo.src = '/img/' + palabra.toLowerCase() + '-1.svg?v=' + (S.data.versionImg || '');
              dibujo.alt = '';
              zona.appendChild(dibujo);   // debajo de la ecuación, no dentro
              // La burbuja también lo dice: la palabra descubierta se lee y se ve.
              const txt = boca();
              if (txt) txt.textContent = '¡' + palabra + '!';
              vozEvento('palabra', { palabra });
              exito(huecos, `${sil.map(x => x.toLowerCase()).join(', ')}... ${palabra.toLowerCase()}`);
              return;
            }
            pedir();   // la siguiente sílaba, cuando la anterior ya está puesta
            return;
          }
          // Sílaba equivocada: se lee igual que las buenas y se repite la que
          // toca (a la segunda vez, además se señala el botón).
          reaccion('duda');
          b.classList.add('mal'); setTimeout(() => b.classList.remove('mal'), 420);
          S.fallos += 1;
          cortarVoz('fallo');
          decir(formula(s));
          decir(formula(sil[puestas]));
          if (S.fallos >= 2) senalar();
        }, 'silaba-' + s);
        botones.push(b);
        caja.appendChild(b);
      });
      marcar(); marcarHueco();   // el data-ok inicial va DESPUÉS de crear los botones
      pedir();   // primera sílaba (la instrucción general la salta montar())
      return;
    }

    // Modo desconocido: se pasa para no dejar la pantalla muerta.
    setTimeout(() => { S.terminado = true; exito(null); }, 800);
  }

  function buildArrastrar(act, esc, par) {
    const zona = $('#zona'), caja = $('#opciones');
    const lista = esc.imagenes || par.imagenes || [];

    if (par.total) { // repartir en dos platos
      const total = Number(esc.total || par.total || lista.length);
      const platos = lista.filter(i => i.indexOf('plato') >= 0).slice(0, 2);
      const fichas = lista.filter(i => i.indexOf('plato') < 0).slice(0, total);
      const cont = el('div', 'platos');
      const p1 = el('div', 'plato'), p2 = el('div', 'plato');
      const tab = el('div', 'tablero');
      // Ojo: #escena lleva la clase «dentro» (entrada de escena), así que
      // `p.querySelectorAll('.dentro img')` dentro de un plato muerde TODAS las
      // imágenes de la escena, incluida la foto del propio plato: contaba un
      // plato de 2 fichas como 3 («cuatro tenedores: tres y tres») y al
      // devolver una ficha podía mover el dibujo del plato. Se busca dentro
      // del div concreto.
      const dentroDe = (p) => p.querySelector('.dentro');
      const fichasEn = (p) => { const d = dentroDe(p); return d ? [...d.querySelectorAll('img')] : []; };
      [p1, p2].forEach((p, idx) => {
        p.appendChild(img(platos[idx] || (idx ? 'plato-rojo' : 'plato-azul')));
        p.setAttribute('data-destino', '1');
        p.appendChild(el('div', 'dentro'));
        pulsar(p, () => {
          if (Date.now() - ultimoArrastre < 350) return;
          const sel = document.querySelector('.ficha.sel');
          if (!sel) return;
          p.querySelector('.dentro').appendChild(img(sel.dataset.id));
          sel.remove();
          tintinear(660);
          comprobar();
        });
        cont.appendChild(p);
      });
      zona.append(cont, tab);
      function repartir(id) {
        const f = el('button', 'ficha arrastrable');
        f.dataset.id = id; f.appendChild(img(id));
        f.setAttribute('aria-label', 'Ficha ' + String(id).replace(/-/g, ' '));
        pulsar(f, () => {
          if (Date.now() - ultimoArrastre < 350) return;
          document.querySelectorAll('.ficha.sel').forEach(o => o.classList.remove('sel'));
          f.classList.add('sel');
        });
        arrastrarFicha(f, [p1, p2], (dest) => {
          dest.querySelector('.dentro').appendChild(img(id));
          f.remove();
          tintinear(660);
          comprobar();
        });
        tab.appendChild(f);
      }
      fichas.forEach(repartir);
      function comprobar() {
        if (S.terminado) return;
        if (tab.querySelectorAll('.ficha').length > 0) return;
        const a = fichasEn(p1).length;
        const b = fichasEn(p2).length;
        if (a === b) {
          S.terminado = true;
          // La explicación a la vista: un número en cada plato y un «=» entre
          // ellos; la voz dice «dos y dos son cuatro» (sin contar en voz alta
          // los dos platos, que repetía uno, dos, uno, dos, dos y dos).
          [p1, p2].forEach(p => p.appendChild(el('span', 'cuenta-plato', String(a))));
          p1.after(el('span', 'signo igual-platos', '='));
          const totalPlatos = 2 * a;
          exito(p1, `${PAL[a] || a} y ${PAL[a] || a} son ${PAL[totalPlatos] || totalPlatos}.`,
            async () => { await numerar(fichasEn(p1), 1, true);
                          await numerar(fichasEn(p2), 1, true); });
          return;
        }
        decir('Hay más en un plato. Pasa una al otro.');
        const lleno = a > b ? p1 : p2;
        const im = fichasEn(lleno)[0];
        if (im) {
          const id = im.src.split('/').pop().split('.')[0];
          im.remove();
          repartir(id || 'galleta-1');
          tab.querySelectorAll('.ficha.sel').forEach(o => o.classList.remove('sel'));
        }
      }
      return;
    }

    if (par.patron && par.patron.length) {
      const patron = esc.patron || par.patron;
      const visibles = Number(esc.visibles || 2);
      const serie = el('div', 'serie');
      for (let k = 0; k < visibles; k++) {
        const d = el('div', 'ficha'); d.appendChild(img(patron[k % patron.length])); d.classList.add('usada'); d.style.opacity = 1; d.style.boxShadow = 'none'; d.style.background = 'none'; d.style.width = 'auto'; d.style.height = 'auto';
        d.querySelector('img').style.width = 'clamp(52px,15vw,80px)'; d.querySelector('img').style.height = 'clamp(52px,15vw,80px)';
        serie.appendChild(d);
      }
      serie.appendChild(el('div', 'hueco', '?'));
      zona.appendChild(serie);
      const correcta = patron[visibles % patron.length];
      const opciones = [...new Set(patron)];
      barajar(opciones).forEach(col => {
        const b = el('button', 'ficha');
        b.appendChild(img(col));
        b.setAttribute('aria-label', 'Ficha ' + String(col).replace(/-/g, ' '));
        if (col === correcta) b.dataset.ok = '1';
        pulsar(b, () => resolver(b, col === correcta), 'ficha-' + col);
        caja.appendChild(b);
      });
      return;
    }

    // filtrar: caja y fichas buenas/malas
    const validos = esc.validos || par.validos || [];
    const cajaEl = el('div', 'caja');
    cajaEl.setAttribute('data-destino', '1');
    cajaEl.appendChild(el('div', 'dentro'));
    zona.appendChild(cajaEl);
    const tab = el('div', 'tablero');
    const fichas = lista.slice();
    fichas.forEach(id => {
      const f = el('button', 'ficha arrastrable');
      f.dataset.id = id;
      if (validos.indexOf(id) >= 0) f.dataset.ok = '1';
      f.appendChild(img(id));
      f.setAttribute('aria-label', 'Ficha ' + String(id).replace(/-/g, ' '));
      const meter = () => {
        if (S.terminado) return;
        if (!f.dataset.ok) { fallo(f); return; }
        cajaEl.querySelector('.dentro').appendChild(img(id));
        f.remove();
        cajaEl.classList.remove('recibe'); void cajaEl.offsetWidth; cajaEl.classList.add('recibe');
        tintinear(880);
        if (!tab.querySelector('.ficha[data-ok="1"]')) { S.terminado = true; exito(cajaEl); }
      };
      pulsar(f, () => { if (Date.now() - ultimoArrastre < 350) return; meter(); }, 'ficha-' + id);
      arrastrarFicha(f, [cajaEl], () => meter());
      tab.appendChild(f);
    });
    // Filas equilibradas: 4 → 2+2, 5 → 3+2, 7 → 4+3 (flex-wrap a lo ancho
    // dejaba una ficha sola en la segunda fila y parecía señalada).
    const nFichas = fichas.length;
    const colsF = nFichas <= 3 ? Math.max(1, nFichas) : (nFichas === 4 ? 2 : (nFichas <= 6 ? 3 : 4));
    tab.style.maxWidth = (colsF * 78) + 'px';
    zona.appendChild(tab);
    if (tab.querySelectorAll('.ficha').length && !tab.querySelector('.ficha[data-ok="1"]')) {
      setTimeout(() => { S.terminado = true; exito(null); }, 900);
    }
  }

  function build(act, esc, par) {
    if (act.mecanica === 'contar-y-elegir' || act.mecanica === 'contar-y-tocar') return buildContar(act, esc, par);
    if (act.mecanica === 'elegir') return buildElegir(act, esc, par);
    if (act.mecanica === 'arrastrar-a-la-caja') return buildArrastrar(act, esc, par);
    setTimeout(() => { S.terminado = true; exito(null); }, 800);
  }

  // ------------------------------------------------------------- flujo ---
  function guardarIndice(i) {
    if (location.pathname !== '/v2') return;   // la previa /v2/ver no se toca
    const u = new URL(location.href);
    if (u.searchParams.get('i') === String(i)) return;
    u.searchParams.set('i', String(i));
    history.replaceState({ i }, '', u.pathname + u.search + u.hash);
  }

  function montar() {
    const d = S.data, act = d.actividad, esc = d.escalon, par = act.parametros || {};
    S.terminado = false; S.fallos = 0; S.pista = false; S.empezado = Date.now();
    pips(d.indice, d.total);
    const nom = $('#nombre-comp');
    if (nom && d.companero && d.companero.nombre) nom.textContent = d.companero.nombre;
    const careta = $('#careta');
    if (careta) {
      const arte = { zum: 'r-cohete', rex: 'r-dino', piko: 'r-pelota' }[(d.companero || {}).id] || 'r-cohete';
      careta.src = '/static/arte/' + arte + '.webp?v=' + (S.data.versionImg || '');
    }
    const escEl = $('#escena');
    escEl.dataset.indice = String(d.indice);
    escEl.dataset.actividad = act.id;
    escEl.dataset.mecanica = act.mecanica;
    escEl.dataset.modo = act.modo || '';
    escEl.dataset.instruccion = (act.voz || {}).instruccion || '';
    $('#bocadillo-txt').textContent = (act.voz || {}).instruccion || '';
    document.querySelectorAll('.num-badge').forEach(x => x.remove());
    $('#zona').innerHTML = ''; $('#opciones').innerHTML = '';
    $('#opciones').className = 'respuestas';
    $('#opciones').style.cssText = '';
    // Calla cualquier resto de la escena anterior ANTES de construir: la
    // construcción encola la lección de sílabas, que no se debe cortar.
    cortarVoz('escena');
    build(act, esc, par);
    [...escEl.children].forEach((n, i) => n.style.setProperty('--i', i));
    escEl.classList.remove('dentro', 'sale', 'explicando');
    void escEl.offsetWidth;
    requestAnimationFrame(() => requestAnimationFrame(() => escEl.classList.add('dentro')));
    const ins = (act.voz || {}).instruccion || '';
    vozEvento('escena', { act: act.id, ins });
    const idx = d.indice;
    if (act.modo !== 'silabas') {
      // En silabas la voz la lleva la actividad (sílaba a sílaba, desde build()).
      calentar(ins);
      const dichoIns = decir(ins);
      // La ayuda solo se descarga si el niño tarda o falla: antes se bajaban
      // ~500 KB de ayuda por sesión que casi nunca se usaba.
      Promise.race([dichoIns, new Promise(r => setTimeout(r, 2500))]).then(() => {
        setTimeout(() => { if (S.i === idx && !S.terminado && !S.cerrado) calentar(voz().ayuda || ''); }, 2200);
      });
    }
  }

  function aplicar(i, datos) {
    // Pinta una escena ya recibida (de /api/escena o de la respuesta de /api/intento).
    if (!datos || typeof datos !== 'object') return false;
    if (datos.fin) { cerrar(datos.motivo || 'fin'); return true; }
    if (!datos.actividad) return false;
    S.i = i; S.data = datos;
    if (!S.data.versionImg) S.data.versionImg = '';
    guardarIndice(i);
    try { montar(); } catch (e) { vozEvento('pintado', { error: String(e) }); return false; }
    return true;
  }

  async function cargar(i) {
    for (let n = 0; n < 4; n += 1) {
      let datos = null;
      try {
        const { r, datos: cuerpo } = await pedir('/api/escena?i=' + i,
          { headers: { Accept: 'application/json' } }, 6000, 'json');
        // Sesión caducada: el fetch sigue el 303 hasta /entrar (HTML 200).
        if (r.status === 401 || r.status === 403 || r.redirected || /\/entrar/.test(r.url || '')) {
          location.href = '/entrar'; return;
        }
        if (!r.ok || !cuerpo) throw new Error('escena inválida');
        datos = cuerpo;
      } catch (e) { await new Promise(r2 => setTimeout(r2, 500 * (n + 1))); continue; }
      if (aplicar(i, datos)) return;
      await new Promise(r2 => setTimeout(r2, 400));
    }
    // Cuatro intentos sin red: se dice y se deja reintentar tocando la escena.
    uiEvento('sin_red', { i: Number(i) || 0 });
    const b = $('#bocadillo-txt');
    if (b) b.textContent = 'Sin conexión. Toca aquí para seguir.';
    S.terminado = true;
    const seguir = () => { S.terminado = false; cargar(i); };
    ['#bocadillo', '#escena'].forEach(sel => {
      const elx = $(sel); if (elx) elx.addEventListener('click', seguir, { once: true });
    });
  }

  function cerrar(motivo) {
    if (S.cerrado) return;
    S.cerrado = true; S.terminado = true;
    const des = (S.data && S.data.companero && S.data.companero.despedida) || '';
    const irse = () => { location.href = '/fin?motivo=' + encodeURIComponent(motivo || 'fin'); };
    // La despedida no puede dejar la pantalla congelada: como mucho 2,5 s en
    // sonar y 4 s de red de seguridad (ADR-031).
    if (des) { Promise.race([decir(des), new Promise(r => setTimeout(r, 2500))]).then(irse); setTimeout(irse, 4000); }
    else irse();
  }

  // ------------------------------------------------------------- arranque --
  function empezar() {
    if (S.iniciado) return;
    S.iniciado = true;
    despertarAudio();
    const ini = $('#inicio');
    if (ini) { ini.classList.add('fuera'); setTimeout(() => ini.remove(), 350); }
    const crudo = new URLSearchParams(location.search).get('i');
    const i = /^\d+$/.test(crudo || '') ? Number(crudo) : 0;
    cargar(i);
  }
  function init() {
    document.addEventListener('pointerdown', despertarAudio, { passive: true, capture: true });
    window.addEventListener('error', (e) => uiEvento('js_error', { msg: String(e.message || '').slice(0, 140), linea: e.lineno || 0 }));
    window.addEventListener('unhandledrejection', (e) => uiEvento('js_error', { msg: String((e.reason && e.reason.message) || e.reason || '').slice(0, 140) }));
    // La pulsación larga de un niño no debe abrir el menú contextual ni
    // seleccionar texto: el dedo se queda apoyado sin consecuencias.
    document.addEventListener('contextmenu', (e) => {
      if (e.target.closest && e.target.closest('button, .orbe, #bocadillo, #escena')) e.preventDefault();
    });
    const ini = $('#inicio');
    if (ini) {
      const orb = ini.querySelector('.orbe');
      if (orb) { pulsar(orb, empezar, 'empezar'); orb.focus(); }
      ini.addEventListener('click', e => { if (e.target === ini) empezar(); });
    }
    const rep = $('#repetir');
    if (rep) pulsar(rep, () => { despertarAudio(); if (S.data) decir(voz().instruccion || ''); }, 'repetir');
    const sil = $('#silencio');
    if (sil) pulsar(sil, () => {
      S.mudo = !S.mudo;
      sil.classList.toggle('mudo', S.mudo);
      sil.setAttribute('aria-pressed', String(S.mudo));
      sil.setAttribute('aria-label', S.mudo ? 'Quitar silencio' : 'Silenciar');
      if (S.mudo) { if (ctx && fuente) { try { fuente.stop(); } catch (e) { /* ya */ } } }
      else if (S.data) decir(voz().instruccion || '');
    }, 'silencio');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
