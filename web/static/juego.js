/* Motor de la sesión.
 *
 * La sesión se juega en una sola página: al terminar un paso se pide el
 * siguiente fragmento y se cambia la escena sin recargar. No es por estética:
 * cada recarga crea un AudioContext nuevo y el móvil exige un toque para
 * volver a permitir el sonido, así que la voz solo sonaba tras responder.
 *
 * Reglas de casa: nunca se dice «no», nunca se bloquea, el error es un paso más
 * (pista → se señala → el niño toca) y todo lo que se dice queda registrado.
 */
(() => {
  'use strict';

  let escena = document.querySelector('.escena');
  let d = {};
  let terminado = false;
  let empezado = Date.now();
  let dichoHace = 0;

  // ------------------------------------------------------------------ audio --
  const cache = new Map();
  let ctx = null;
  let fuente = null;
  let vozServidor = true;
  let fallosSeguidos = 0;
  let pendiente = null;
  let mudo = false;
  let ultimoTexto = '';
  let ultimaDuracion = 2.5;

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
      if (cache.size > 80) cache.clear();
      cache.set(url, bufer);
    }
    ultimaDuracion = bufer.duration || 2.5;
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya parada */ } }
    fuente = ctx.createBufferSource();
    fuente.buffer = bufer;
    fuente.connect(ctx.destination);
    fuente.start();
    return 'ok';
  }

  async function decir(texto) {
    // El bocadillo late mientras el compañero habla: da la sensación de que la
    // frase sale de él y no de la nada.
    const globo = document.getElementById('bocadillo');
    if (globo) globo.classList.add('hablando');
    try {
      return await decirCrudo(texto);
    } finally {
      if (globo) globo.classList.remove('hablando');
    }
  }

  async function decirCrudo(texto) {
    if (!texto) return;
    ultimoTexto = texto;
    dichoHace = Date.now();
    try {
      navigator.sendBeacon('/api/dicho', new Blob([JSON.stringify({
        texto: texto, actividad: d.actividad, indice: d.indice,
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
  // Un toque sin respuesta física en la mano se siente muerto. Donde el
  // navegador lo permite, el móvil vibra: 12 ms al tocar, un patrón al acertar.
  function zumba(patron) {
    try { navigator.vibrate && navigator.vibrate(patron); } catch (e) { /* sin permiso */ }
  }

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
  let fallos = 0;

  function pista() {
    if (terminado) return;
    fallos += 1;
    flash('mal');
    if (fallos === 1) { decir(d.ayuda || 'Vamos a mirarlo juntos.'); return; }
    decir(d.animo || 'Casi. Mira otra vez.');
    senalar();
  }

  function senalar() {
    escena.classList.add('guiando');
    const cual = d.mecanica === 'contar-y-elegir'
      ? [...document.querySelectorAll('.numeros button')].find(b => b.textContent.trim() === String(d.maximo))
      : (document.querySelector('.ficha[data-ok="1"]') || document.querySelector('#opciones button'));
    if (cual) cual.classList.add('pista');
  }

  const ayuda = pista;

  function acierto() {
    if (terminado) return;
    terminado = true;
    zumba([18, 55, 18]);
    flash('bien');
    sube('⭐');
    decir(d.refuerzo);
    enviar(true, fallos >= 2 ? 2 : (fallos === 1 ? 1 : 0));
  }

  function enviar(acierto, nivelAyuda) {
    const ms = Date.now() - empezado;
    fetch('/api/intento', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ indice: d.indice, acierto: acierto, ayuda: nivelAyuda, ms: ms }),
    })
      .then(r => r.json())
      .then(res => {
        if (d.preview) { window.location.href = '/adulto'; return; }
        setTimeout(() => siguiente(d.indice + 1), acierto ? 1700 : 1200);
      })
      .catch(() => { window.location.href = d.preview ? '/adulto' : '/fin'; });
  }

  // Cambio de paso sin recargar: el AudioContext sigue vivo y la voz no pide
  // permiso otra vez.
  async function siguiente(indice) {
    try {
      const r = await fetch('/api/paso?i=' + indice, { headers: { 'Accept': 'application/json' } });
      const datos = await r.json();
      if (datos.fin) { window.location.href = '/fin'; return; }
      const nuevo = document.createElement('div');
      nuevo.innerHTML = datos.html.trim();
      const nodo = nuevo.firstElementChild;
      escena.replaceWith(nodo);
      escena = nodo;
      // La URL acompaña al paso para que recargar no vuelva al principio.
      try { history.replaceState(null, '', '/j/' + datos.indice); } catch (e) { /* da igual */ }
      pintarPuntos(datos.indice, datos.total);
      montar({ conSaludo: false });
    } catch (e) {
      window.location.href = '/j/' + indice;
    }
  }

  function pintarPuntos(indice, total) {
    document.querySelectorAll('.puntos .punto').forEach((p, i) => {
      p.classList.toggle('hecho', i < indice);
      p.classList.toggle('ahora', i === indice);
    });
  }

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
      if (!habia) return;
      const el = document.elementFromPoint(e.clientX, e.clientY);
      const destino = el && el.closest('[data-destino]');
      if (destino && destinos.includes(destino)) alSoltar(destino);
    });

    ficha.addEventListener('click', () => {
      if (terminado) return;
      document.querySelectorAll('.ficha.sel').forEach(o => {
        if (o !== ficha) { o.classList.remove('sel'); o.style.outline = ''; }
      });
      const sel = ficha.classList.toggle('sel');
      ficha.style.outline = sel ? '4px solid var(--azul)' : '';
      if (sel) nombrar(ficha);
    });
  }

  // Nombrar lo que se toca: exploración antes de la orden.
  const NOMBRES = {
    balon: 'balón', pokeball: 'pokébol', tenedor: 'tenedor', galleta: 'galleta',
    huella: 'huella', capa: 'capa', escudo: 'escudo', plato: 'plato', huevo: 'huevo',
  };
  const COLORES = {
    roja: 'roja', rojo: 'rojo', azul: 'azul', verde: 'verde',
    amarilla: 'amarilla', amarillo: 'amarillo', blanca: 'blanca',
  };
  let nombrados = new Set();

  function nombreDe(ident) {
    if (!ident) return '';
    const partes = ident.split('-');
    const objeto = NOMBRES[partes[0]] || '';
    const color = partes.find(p => COLORES[p]) ? COLORES[partes.find(p => COLORES[p])] : '';
    const forma = partes.includes('circulo') ? 'redondo'
      : (partes.includes('cuadrado') ? 'cuadrado' : (partes.includes('triangulo') ? 'triángulo' : ''));
    if (!objeto) return '';
    return [objeto, color, forma].filter(Boolean).join(' ');
  }

  function nombrar(ficha) {
    const ident = ficha && ficha.dataset && ficha.dataset.id;
    if (!ident || nombrados.has(ident)) return;
    const nombre = nombreDe(ident);
    if (!nombre) return;
    nombrados.add(ident);
    decir(nombre);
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
        if (n === total) {
          b.classList.add('bien');
          setTimeout(() => b.classList.remove('bien'), 900);
          acierto();
          return;
        }
        b.classList.add('mal');
        setTimeout(() => b.classList.remove('mal'), 320);
        pista();
        fichas.forEach((f, i) => setTimeout(() => {
          f.classList.add('destacada');
          decir(String(i + 1));
          setTimeout(() => f.classList.remove('destacada'), 550);
        }, 700 + i * 620));
      });
      contenedor.appendChild(b);
    });

    // Tocar los objetos no era más que un destello: el niño no veía crecer
    // ninguna cuenta. Ahora cada objeto distinto suma y el marcador lo enseña,
    // que es justo lo que hace al contar con el dedo.
    const cuenta = document.getElementById('cuenta');
    const marcador = document.getElementById('marcador');
    const tocadas = new Set();
    fichas.forEach(f => f.addEventListener('click', () => {
      if (terminado) return;
      zumba(12);
      f.classList.add('destacada');
      setTimeout(() => f.classList.remove('destacada'), 500);
      const id = f.dataset.id || String(fichas.indexOf(f));
      if (!tocadas.has(id)) {
        tocadas.add(id);
        f.classList.add('contada');
        if (marcador) marcador.classList.add('visible');
        if (cuenta) cuenta.textContent = String(tocadas.size);
        decir(String(tocadas.size));
      } else {
        decir('otra vez');
      }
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
        if (cuenta) cuenta.textContent = String(contados);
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
    // El objetivo se calcula al montar, pero el niño puede quedarse sin fichas
    // válidas (una variante que trae menos de las que el escalón promete). Se
    // cuenta lo que queda en el tablero: si no queda ninguna, la actividad está
    // hecha y no se deja la pantalla muerta, que es lo que pasó.
    const quedanValidas = () =>
      document.querySelectorAll('.tablero .ficha.arrastrable[data-ok="1"]').length;

    function colocar(ficha) {
      if (terminado || !ficha.parentNode) return;
      if (ficha.dataset.ok !== '1') {
        pista();
        // Si ya no queda ninguna válida, no hay nada más que hacer aquí.
        if (quedanValidas() === 0) setTimeout(acierto, 600);
        return;
      }
      copiarEn(caja, ficha);
      dentro += 1;
      if (Date.now() - dichoHace > 1200) decir('¡Dentro!');
      if (quedanValidas() === 0 || dentro >= objetivo) setTimeout(acierto, 500);
    }

    // Ninguna ficha válida en pantalla: no se puede resolver. Mejor pasar de
    // largo contándolo como necesitado de cambio que dejar al niño atascado.
    if (objetivo === 0 && fichas.length) setTimeout(acierto, 700);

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
          decir('Los dos platos tienen lo mismo. ¡Genial!');
          acierto();
          return;
        }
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

    [...new Set([correcta, ...patron.filter(p => p !== correcta)])].slice(0, 3)
      .sort(() => Math.random() - 0.5)
      .forEach(id => {
        const b = document.createElement('button');
        b.innerHTML = '<img src="/img/' + id + '.svg?v=' + d.versionImg + '" alt="">';
        b.addEventListener('click', () => {
          if (terminado) return;
          if (id === correcta) { acierto(); return; }
          b.classList.add('mal');
          setTimeout(() => b.classList.remove('mal'), 320);
          pista();
        });
        opciones.appendChild(b);
      });
  }

  // ------------------------------------------------------------- arranque ---
  function montar({ conSaludo = true } = {}) {
    const ds = escena.dataset;
    d = {
      actividad: ds.actividad, mecanica: ds.mecanica, indice: Number(ds.indice || 0),
      inicio: Number(ds.inicio || 0), presupuesto: Number(ds.presupuesto || 0),
      maximo: Number(ds.maximo || 0), total: Number(ds.total || 0),
      items: (ds.items || '').split(',').filter(Boolean),
      patron: (ds.patron || '').split(',').filter(Boolean),
      instruccion: ds.instruccion || '', ayuda: ds.ayuda || '',
      refuerzo: ds.refuerzo || '¡Muy bien!', cierre: ds.cierre || '',
      modo: ds.modo || 'filtrar', preview: ds.preview === '1',
      versionImg: ds.versionImg || '', paso: Number(ds.paso || 1),
      totalPasos: Number(ds.totalPasos || 6), final: ds.final === '1',
      companero: ds.companero || '', saludo: ds.saludo || '',
      animo: ds.animo || '', emoji: ds.emoji || '',
    };
    terminado = false;
    fallos = 0;
    nombrados = new Set();
    dichoHace = 0;

    if (d.modo === 'patron') montarPatron();
    else if (d.modo === 'repartir') montarRepartir();
    else if (d.mecanica === 'contar-y-elegir') montarElegir();
    else if (d.mecanica === 'contar-y-tocar') montarContar();
    else montarFiltrar();

    escena.classList.add('listo');
    empezado = Date.now();
    tic();

    if (conSaludo && d.paso === 1 && d.saludo) {
      decir(d.saludo).then(duracion => {
        setTimeout(() => { if (!terminado) decir(d.instruccion); }, (duracion || 2.5) * 1000 + 250);
      });
    } else {
      decir(d.instruccion);
    }
  }

  if (!escena) return;

  const reloj = document.getElementById('reloj');
  function tic() {
    if (!reloj) return;
    if (d.preview) { reloj.textContent = 'vista previa'; return; }
    const transcurrido = (Date.now() - (d.inicio * 1000 || Date.now())) / 1000;
    reloj.textContent = Math.max(0, Math.round((d.presupuesto - transcurrido) / 60)) + ' min';
  }
  setInterval(tic, 20000);

  document.getElementById('repetir').addEventListener('click', () => decir(ultimoTexto || d.instruccion));
  document.getElementById('silencio').addEventListener('click', (e) => {
    mudo = !mudo;
    e.currentTarget.textContent = mudo ? '🔇' : '🔈';
    if (mudo) callar(); else decir(ultimoTexto || d.instruccion);
  });

  document.addEventListener('pointerdown', desbloquearAudio, { once: true });
  document.addEventListener('pointerdown', () => {
    if (!pendiente) return;
    const texto = pendiente;
    pendiente = null;
    decir(texto);
  }, { capture: true });

  const pantallaInicio = document.getElementById('inicio');
  const yaDesbloqueado = (() => {
    try { return sessionStorage.getItem('voz-ok') === '1'; } catch (e) { return false; }
  })();

  if (pantallaInicio && !yaDesbloqueado) {
    pantallaInicio.querySelector('button').addEventListener('click', () => {
      desbloquearAudio();
      pantallaInicio.classList.add('fuera');
      setTimeout(() => pantallaInicio.remove(), 250);
      try { sessionStorage.setItem('voz-ok', '1'); } catch (e) { /* modo privado */ }
      montar();
    }, { once: true });
  } else {
    if (pantallaInicio) pantallaInicio.remove();
    desbloquearAudio();
    montar();
  }

  window.addEventListener('pagehide', callar);
})();
