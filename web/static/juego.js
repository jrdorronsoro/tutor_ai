/* Motor de la actividad.
 *
 * Reglas que este archivo hace cumplir, aprendidas a base de fallos reales:
 *  · Una sola voz, la del servidor, con un único reproductor desbloqueado.
 *    Crear un Audio por frase hacía que algunas cayeran al TTS del móvil
 *    (latinoamericano) y otras no sonaran.
 *  · Todo lo que se dice se registra en /api/dicho para poder leerlo después.
 *  · Nunca se corrige con un «no»: se ayuda mostrando.
 *  · Los objetos no aceptan toques hasta que están montados (clase `listo`).
 *  · Al colocar un objeto se copia solo la imagen, sin clases: el clon de la
 *    ficha arrastraba la selección y el siguiente toque movía la copia.
 */
(() => {
  'use strict';

  const escena = document.querySelector('.escena');
  if (!escena) return;

  const d = {
    actividad: escena.dataset.actividad,
    mecanica: escena.dataset.mecanica,
    indice: Number(escena.dataset.indice || 0),
    inicio: Number(escena.dataset.inicio || 0),
    presupuesto: Number(escena.dataset.presupuesto || 0),
    maximo: Number(escena.dataset.maximo || 0),
    total: Number(escena.dataset.total || 0),
    items: (escena.dataset.items || '').split(',').filter(Boolean),
    patron: (escena.dataset.patron || '').split(',').filter(Boolean),
    instruccion: escena.dataset.instruccion || '',
    ayuda: escena.dataset.ayuda || '',
    refuerzo: escena.dataset.refuerzo || '¡Muy bien!',
    cierre: escena.dataset.cierre || '',
    modo: escena.dataset.modo || 'filtrar',
    preview: escena.dataset.preview === '1',
    versionImg: escena.dataset.versionImg || '',
    paso: Number(escena.dataset.paso || 1),
    totalPasos: Number(escena.dataset.totalPasos || 6),
    final: escena.dataset.final === '1',
    companero: escena.dataset.companero || '',
    emoji: escena.dataset.emoji || '',
    saludo: escena.dataset.saludo || '',
    animo: escena.dataset.animo || '',
  };

  let terminado = false;
  let empezado = d.inicio * 1000 || Date.now();
  let dichoHace = 0;                 // cuándo se dijo la última frase

  // ------------------------------------------------------------------ audio --
  // La voz viaja como WAV del servidor y se reproduce con Web Audio. Con un
  // elemento <audio> había dos problemas: el móvil bloqueaba algunas locuciones
  // (y caíamos al TTS latinoamericano) y cambiar de src cortaba la anterior.
  const cache = new Map();
  let ctx = null;
  let fuente = null;
  let vozServidor = true;
  let fallosSeguidos = 0;
  let pendiente = null;        // frase que aún no ha podido sonar
  let ultimaDuracion = 2.5;    // segundos de la última frase sonada
  let ultimoTexto = '';
  let mudo = false;

  function desbloquearAudio() {
    if (!ctx) {
      const Creador = window.AudioContext || window.webkitAudioContext;
      if (!Creador) return;
      ctx = new Creador();
    }
    if (ctx.state === 'suspended') ctx.resume();
  }

  function vozEspanola() {
    if (!('speechSynthesis' in window)) return null;
    const voces = window.speechSynthesis.getVoices() || [];
    const esES = voces.filter(v => /es[-_]ES/i.test(v.lang));
    return esES.find(v => /google/i.test(v.name)) || esES[0] || null;
  }

  function decirNavegador(texto) {
    const v = vozEspanola();
    if (!v) return;                       // sin castellano, silencio
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(texto);
    u.voice = v;
    u.lang = v.lang;
    u.rate = 0.9;
    u.pitch = 1.0;
    window.speechSynthesis.speak(u);
  }

  async function sonarServidor(texto) {
    if (!ctx) return 'permiso';
    if (ctx.state !== 'running') {
      try { await ctx.resume(); } catch (e) { /* sigue abajo */ }
      if (ctx.state !== 'running') return 'permiso';
    }
    const url = '/api/voz?t=' + encodeURIComponent(texto);
    let bufer = cache.get(url);
    if (!bufer) {
      const r = await fetch(url);
      if (!r.ok) return 'fallo';
      bufer = await ctx.decodeAudioData(await r.arrayBuffer());
      if (cache.size > 60) cache.clear();
      cache.set(url, bufer);
    }
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya parada */ } }
    ultimaDuracion = bufer.duration || 2.5;
    fuente = ctx.createBufferSource();
    fuente.buffer = bufer;
    fuente.connect(ctx.destination);
    fuente.start();
    return 'ok';
  }

  async function decir(texto) {
    if (!texto) return;
    ultimoTexto = texto;
    dichoHace = Date.now();
    // Se registra aunque esté silenciado: es el guion que revisa el adulto.
    try {
      navigator.sendBeacon('/api/dicho', new Blob([JSON.stringify({
        texto: texto,
        actividad: d.actividad,
        indice: d.indice,
      })], { type: 'application/json' }));
    } catch (e) { /* sin registro se sigue jugando */ }

    if (mudo) return;
    if (vozServidor) {
      const resultado = await sonarServidor(texto);
      if (resultado === 'ok') { fallosSeguidos = 0; return ultimaDuracion; }
      if (resultado === 'permiso') { pendiente = texto; return; }
      fallosSeguidos += 1;
      if (fallosSeguidos < 2) return;
      vozServidor = false;
    }
    decirNavegador(texto);
    return 2.5;
  }

  function callar() {
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya parada */ } fuente = null; }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  }

  // --------------------------------------------------------------- efectos --
  function flash(clase) {
    const f = document.createElement('div');
    f.className = 'flash ' + clase;
    document.body.appendChild(f);
    requestAnimationFrame(() => f.classList.add('activo'));
    setTimeout(() => f.remove(), 700);
  }

  function sube(texto) {
    const s = document.createElement('div');
    s.className = 'sube';
    s.textContent = texto;
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 900);
  }

  // ------------------------------------------------------------ progreso ----
  function enviar(acierto, ayuda) {
    if (terminado) return;
    terminado = true;
    const ms = Date.now() - empezado;
    fetch('/api/intento', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ indice: d.indice, acierto: acierto, ayuda: !!ayuda, ms: ms }),
    })
      .then(r => r.json())
      .then(res => {
        const destino = d.preview ? '/adulto' : (res.siguiente || '/fin');
        setTimeout(() => { window.location.href = destino; }, acierto ? 1900 : 1500);
      })
      .catch(() => { window.location.href = d.preview ? '/adulto' : '/fin'; });
  }

  function acierto() {
    if (terminado) return;
    flash('bien');
    sube('⭐');
    decir(d.refuerzo);
    enviar(true, fallos >= 2 ? 2 : (fallos === 1 ? 1 : 0));
  }

  // Equivocarse no termina la actividad: es un paso más del aprendizaje.
  // Primero una pista; si vuelve a fallar, se le señala la respuesta y es él
  // quien la toca. Solo entonces se pasa de pantalla, con el nivel de ayuda
  // anotado (0 solo, 1 pista, 2 guiado).
  let fallos = 0;

  function pista() {
    if (terminado) return;
    fallos += 1;
    flash('mal');
    if (fallos === 1) {
      decir(d.ayuda || 'Vamos a mirarlo juntos.');
      return;
    }
    decir(d.animo || 'Casi. Mira otra vez.');
    senalar();
  }

  function senalar() {
    escena.classList.add('guiando');
    const pista = d.mecanica === 'contar-y-elegir'
      ? [...document.querySelectorAll('.numeros button')].find(b => b.textContent.trim() === String(d.maximo))
      : (document.querySelector('.ficha[data-ok="1"]') || document.querySelector('#opciones button'));
    if (pista) pista.classList.add('pista');
  }

  function ayuda() { pista(); }

  // ------------------------------------------------------------- arrastrar ---
  function arrastrar(ficha, destinos, alSoltar) {
    let fantasma = null;
    let origen = null;

    ficha.addEventListener('pointerdown', (e) => {
      if (terminado) return;
      origen = { x: e.clientX, y: e.clientY };
      try { ficha.setPointerCapture(e.pointerId); } catch (err) { /* sin captura */ }
    });

    ficha.addEventListener('pointermove', (e) => {
      if (!origen) return;
      if (!fantasma && Math.hypot(e.clientX - origen.x, e.clientY - origen.y) > 8) {
        // Copia flotante: la ficha original se queda para que el tablero no baile.
        fantasma = ficha.cloneNode(true);
        fantasma.classList.add('fantasma');
        document.body.appendChild(fantasma);
        ficha.style.visibility = 'hidden';
      }
      if (fantasma) {
        fantasma.style.left = (e.clientX - 44) + 'px';
        fantasma.style.top = (e.clientY - 44) + 'px';
      }
    });

    ficha.addEventListener('pointerup', (e) => {
      if (!origen) return;
      origen = null;
      const habia = !!fantasma;
      if (fantasma) { fantasma.remove(); fantasma = null; }
      ficha.style.visibility = '';
      if (!habia) return;                    // ha sido un toque, no un arrastre
      const el = document.elementFromPoint(e.clientX, e.clientY);
      const destino = el && el.closest('[data-destino]');
      if (destino && destinos.includes(destino)) alSoltar(destino);
    });

    // Toque sin arrastre: se selecciona y luego se toca el destino.
    ficha.addEventListener('click', () => {
      if (terminado) return;
      document.querySelectorAll('.ficha.sel').forEach(o => {
        if (o !== ficha) { o.classList.remove('sel'); o.style.outline = ''; }
      });
      // Sin locución al seleccionar: el contorno azul ya lo dice y hablar en
      // cada toque pisa el refuerzo de la jugada anterior.
      const sel = ficha.classList.toggle('sel');
      ficha.style.outline = sel ? '4px solid var(--azul)' : '';
      if (sel) nombrar(ficha);
    });
  }

  // Nombrar lo que se toca: la primera vez que coge un objeto, el tutor dice
  // qué es. Es la parte de exploración: descubrir antes de que se lo pidan.
  const NOMBRES = {
    balon: 'balón', pokeball: 'pokébol', tenedor: 'tenedor', galleta: 'galleta',
    huella: 'huella', capa: 'capa', escudo: 'escudo', plato: 'plato', huevo: 'huevo',
  };
  const COLORES = {
    roja: 'roja', rojo: 'rojo', azul: 'azul', verde: 'verde',
    amarilla: 'amarilla', amarillo: 'amarillo', blanca: 'blanca',
  };
  const nombrados = new Set();

  function nombreDe(ident) {
    if (!ident) return '';
    const partes = ident.split('-');
    const objeto = NOMBRES[partes[0]] || '';
    const color = partes.find(p => COLORES[p]) ? COLORES[partes.find(p => COLORES[p])] : '';
    const forma = partes.includes('circulo') ? 'redondo' : (partes.includes('cuadrado') ? 'cuadrado' : '');
    if (!objeto) return '';
    return [objeto, color, forma].filter(Boolean).join(' ');
  }

  function nombrar(ficha) {
    const ident = ficha && ficha.dataset && ficha.dataset.id;
    if (!ident || nombrados.has(ident)) return false;
    const nombre = nombreDe(ident);
    if (!nombre) return false;
    nombrados.add(ident);
    decir(nombre);
    return true;
  }

  function copiarEn(destino, ficha) {
    if (!destino.querySelector('.dentro')) {
      const capa = document.createElement('div');
      capa.className = 'dentro';
      destino.appendChild(capa);
    }
    // Solo la imagen: copiar la ficha entera metía su clase .sel dentro de la
    // caja y el siguiente toque agarraba la copia.
    const img = document.createElement('img');
    img.src = ficha.querySelector('img').getAttribute('src');
    img.alt = '';
    destino.querySelector('.dentro').appendChild(img);
    ficha.classList.remove('sel');
    ficha.style.outline = '';
    ficha.remove();
  }

  // ----------------------------------------------------------------- modos ---
  function montarElegir() {
    const fichas = [...document.querySelectorAll('.ficha.quieta')];
    const total = fichas.length || d.maximo;
    const contenedor = document.getElementById('numeros');

    const opciones = new Set([total]);
    let delta = 1;
    while (opciones.size < 3 && delta < 7) {
      if (total - delta >= 1) opciones.add(total - delta);
      if (opciones.size < 3 && total + delta <= 10) opciones.add(total + delta);
      delta += 1;
    }

    [...opciones].sort(() => Math.random() - 0.5).forEach(n => {
      const b = document.createElement('button');
      b.textContent = n;
      b.setAttribute('aria-label', n + ' elementos');
      b.addEventListener('click', () => {
        if (terminado) return;
        if (n === total) { acierto(); return; }
        b.classList.add('mal');
        setTimeout(() => b.classList.remove('mal'), 320);
        ayuda();
        // Se le cuenta señalando, sin decirle que se ha equivocado.
        fichas.forEach((f, i) => setTimeout(() => {
          f.classList.add('destacada');
          decir(String(i + 1));
          setTimeout(() => f.classList.remove('destacada'), 550);
        }, 700 + i * 620));
      });
      contenedor.appendChild(b);
    });

    fichas.forEach((f, i) => f.addEventListener('click', () => {
      f.classList.add('destacada');
      decir(String(i + 1));
      setTimeout(() => f.classList.remove('destacada'), 500);
    }));
  }

  function montarContar() {
    const fichas = [...document.querySelectorAll('.ficha')];
    const cuenta = document.getElementById('cuenta');
    let contados = 0;

    fichas.forEach(f => {
      f.addEventListener('click', () => {
        if (terminado || f.classList.contains('contada')) return;
        f.classList.add('contada');
        contados += 1;
        cuenta.textContent = String(contados);
        decir(String(contados));
        if (contados === fichas.length) acierto();
      });
    });
  }

  function montarFiltrar() {
    const caja = document.getElementById('caja');
    const fichas = [...document.querySelectorAll('.ficha.arrastrable')];
    const objetivo = fichas.filter(f => f.dataset.ok === '1').length;
    let dentro = 0;

    function colocar(ficha) {
      if (terminado || !ficha.parentNode) return;
      if (ficha.dataset.ok !== '1') { ayuda(); return; }
      copiarEn(caja, ficha);
      dentro += 1;
      if (Date.now() - dichoHace > 1200) decir('¡Dentro!');
      if (dentro === objetivo) setTimeout(acierto, 600);
    }

    fichas.forEach(f => arrastrar(f, [caja], () => colocar(f)));
    caja.addEventListener('click', () => {
      const sel = document.querySelector('.ficha.sel');
      if (sel) colocar(sel);
    });
  }

  function montarRepartir() {
    const platos = [...document.querySelectorAll('.plato')];
    const fichas = [...document.querySelectorAll('.ficha.arrastrable')];
    let colocadas = 0;

    function colocar(ficha, plato) {
      if (terminado || !ficha.parentNode) return;
      copiarEn(plato, ficha);
      colocadas += 1;
      if (Date.now() - dichoHace > 1200) decir('¡Una más!');
      if (colocadas === fichas.length) preguntar();
    }

    fichas.forEach(f => arrastrar(f, platos, (destino) => colocar(f, destino)));
    platos.forEach(p => p.addEventListener('click', () => {
      const sel = document.querySelector('.ficha.sel');
      if (sel) colocar(sel, p);
    }));

    function preguntar() {
      setTimeout(() => {
        const cuenta = p => p.querySelectorAll('.dentro img').length;
        if (cuenta(platos[0]) === cuenta(platos[1])) {
          // Repartir es dejar lo mismo: si ya está, se acabó.
          decir('Los dos platos tienen lo mismo. ¡Genial!');
          acierto();
          return;
        }
        // Reparto desigual: no se pregunta «¿cuál tiene más?», se pide arreglarlo.
        const lleno = cuenta(platos[0]) > cuenta(platos[1]) ? platos[0] : platos[1];
        const vacio = lleno === platos[0] ? platos[1] : platos[0];
        platos.forEach(p => p.classList.add('elegida'));
        decir('Hay más en un plato. Pasa una galleta al otro.');
        lleno.querySelectorAll('.dentro img').forEach(img => {
          img.style.pointerEvents = 'auto';
          img.addEventListener('click', () => {
            if (terminado) return;
            vacio.querySelector('.dentro').appendChild(img);
            img.style.pointerEvents = 'none';
            if (cuenta(platos[0]) === cuenta(platos[1])) {
              decir('Los dos platos tienen lo mismo. ¡Genial!');
              acierto();
            } else {
              preguntar();
            }
          }, { once: true });
        });
      }, 1200);
    }
  }

  function montarPatron() {
    const serie = document.getElementById('serie');
    const opciones = document.getElementById('opciones');
    const patron = d.patron;
    if (!patron.length) { montarFiltrar(); return; }

    const visibles = 4;
    const correcta = patron[visibles % patron.length];

    for (let i = 0; i < visibles; i += 1) {
      const img = document.createElement('img');
      img.src = '/img/' + patron[i % patron.length] + '.svg?v=' + d.versionImg;
      img.alt = '';
      serie.appendChild(img);
    }
    const hueco = document.createElement('div');
    hueco.className = 'hueco';
    hueco.innerHTML = '<span>?</span>';
    serie.appendChild(hueco);

    const candidatas = [...new Set([correcta, ...patron.filter(p => p !== correcta)])].slice(0, 3);
    candidatas.sort(() => Math.random() - 0.5);

    candidatas.forEach(id => {
      const b = document.createElement('button');
      b.innerHTML = '<img src="/img/' + id + '.svg?v=' + d.versionImg + '" alt="">';
      b.addEventListener('click', () => {
        if (terminado) return;
        if (id === correcta) { acierto(); return; }
        b.classList.add('mal');
        setTimeout(() => b.classList.remove('mal'), 320);
        ayuda();
      });
      opciones.appendChild(b);
    });
  }

  if (d.modo === 'patron') montarPatron();
  else if (d.modo === 'repartir') montarRepartir();
  else if (d.mecanica === 'contar-y-elegir') montarElegir();
  else if (d.mecanica === 'contar-y-tocar') montarContar();
  else montarFiltrar();

  escena.classList.add('listo');
  document.addEventListener('pointerdown', desbloquearAudio, { once: true });

  // Si una frase quedó esperando permiso, suena en cuanto el niño toca algo.
  document.addEventListener('pointerdown', () => {
    if (!pendiente) return;
    const texto = pendiente;
    pendiente = null;
    decir(texto);
  }, { capture: true });

  // ------------------------------------------------------------ cabecera ----
  document.getElementById('repetir').addEventListener('click', () => decir(ultimoTexto || d.instruccion));

  document.getElementById('silencio').addEventListener('click', (e) => {
    mudo = !mudo;
    e.currentTarget.textContent = mudo ? '🔇' : '🔈';
    if (mudo) {
      callar();
    } else {
      decir(ultimoTexto || d.instruccion);
    }
  });

  const reloj = document.getElementById('reloj');
  function tic() {
    if (!reloj) return;
    if (d.preview) { reloj.textContent = 'vista previa'; return; }
    const transcurrido = (Date.now() - empezado) / 1000;
    const quedan = Math.max(0, Math.round((d.presupuesto - transcurrido) / 60));
    reloj.textContent = quedan + ' min';
  }
  tic();
  setInterval(tic, 20000);

  // --------------------------------------------------------------- arranque --
  const pantallaInicio = document.getElementById('inicio');
  const yaDesbloqueado = (() => {
    try { return sessionStorage.getItem('voz-ok') === '1'; } catch (e) { return false; }
  })();

  async function hablarInstruccion() {
    // En el primer paso se presenta el compañero y, cuando termina de hablar,
    // se dice el reto: si se lanzan a la vez se pisan.
    if (d.paso === 1 && d.saludo) {
      const duracion = await decir(d.saludo);
      setTimeout(() => { if (!terminado) decir(d.instruccion); }, (duracion || 2.5) * 1000 + 250);
    } else {
      decir(d.instruccion);
    }
    empezado = Date.now();
  }

  if (pantallaInicio && !yaDesbloqueado) {
    pantallaInicio.querySelector('button').addEventListener('click', () => {
      desbloquearAudio();
      pantallaInicio.classList.add('fuera');
      setTimeout(() => pantallaInicio.remove(), 250);
      try { sessionStorage.setItem('voz-ok', '1'); } catch (e) { /* modo privado */ }
      hablarInstruccion();
    }, { once: true });
  } else {
    if (pantallaInicio) pantallaInicio.remove();
    hablarInstruccion();
  }

  window.addEventListener('pagehide', callar);
})();
