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

  // Un paso cada vez y ningún temporizador huérfano. Antes, dos toques rápidos
  // encadenaban dos `siguiente()` y la cadena de la pista seguía diciendo
  // números encima del paso siguiente.
  let pasoEnVuelo = false;
  let cerrado = false;
  let timers = [];
  function programar(fn, ms) { const id = setTimeout(fn, ms); timers.push(id); return id; }
  function limpiar() { timers.forEach(clearTimeout); timers = []; }

  // ------------------------------------------------------------------ audio --
  const cache = new Map();
  let ctx = null;
  let fuente = null;
  let turnoVoz = 0;
  let esperando = false;      // acierto en curso: ignora más toques
  let hablando = false;       // hay una frase sonando ahora mismo
  let vozActual = Promise.resolve();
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

  async function sonarServidor(texto, mio) {
    if (!ctx) return 'permiso';
    if (ctx.state !== 'running') {
      try { await ctx.resume(); } catch (e) { /* sigue abajo */ }
      if (ctx.state !== 'running') return 'permiso';
    }
    // La voz va en la URL: el WAV se cachea una semana y sin la huella el móvil
    // seguía sirviendo frases con la voz vieja a mitad de sesión.
    const url = '/api/voz?t=' + encodeURIComponent(texto) + '&v=' + (d.versionVoz || '');
    let bufer = cache.get(url);
    if (!bufer) {
      const r = await fetch(url);
      if (!r.ok) return 'fallo';
      bufer = await ctx.decodeAudioData(await r.arrayBuffer());
      if (cache.size > 80) cache.clear();
      cache.set(url, bufer);
    }
    // Si mientras se descargaba esta frase ya se pidió otra, esta no arranca:
    // si no, la número que tocó el niño y la frase de la suma sonaban juntas.
    // Llegó tarde: no suena. Se dice «descartada», no «ok», para que no cuente
    // como refuerzo oído ni resetee los fallos.
    if (mio !== undefined && mio !== turnoVoz) return 'descartada';
    ultimaDuracion = bufer.duration || 2.5;
    if (fuente) { try { fuente.stop(); } catch (e) { /* ya parada */ } }
    const nodo = ctx.createBufferSource();
    nodo.buffer = bufer;
    nodo.connect(ctx.destination);
    fuente = nodo;
    // Se espera a que suene entera (con un tope por si el navegador no dispara
    // `ended`): así quien decide «pasar de pantalla» no corta la frase.
    await new Promise(resolve => {
      let hecho = false;
      const fin = () => { if (!hecho) { hecho = true; resolve(); } };
      nodo.onended = fin;
      setTimeout(fin, Math.round((ultimaDuracion + 1.5) * 1000));
      try { nodo.start(); } catch (e) { fin(); }
    });
    return 'ok';
  }

  function decir(texto) {
    // El bocadillo late mientras el compañero habla: da la sensación de que la
    // frase sale de él y no de la nada.
    const globo = document.getElementById('bocadillo');
    if (globo) globo.classList.add('hablando');
    hablando = true;
    const yo = ++turnoVoz;    // esta frase es el turno de ahora
    const promesa = decirCrudo(texto, yo).finally(() => {
      // Solo la frase que sigue mandando apaga la bandera: si otra la sustituyó,
      // esta termina después y dejaba «hablando=false» mientras la nueva suena.
      if (yo === turnoVoz) hablando = false;
      if (globo && yo === turnoVoz) globo.classList.remove('hablando');
    });
    vozActual = promesa.catch(() => {});
    return promesa;
  }

  // Espera a la voz, pero con tope: un audio que no arranca nunca no puede
  // dejar al niño con el acierto hecho y la pantalla quieta.
  function decirConTope(texto, topeMs) {
    const voz = decir(texto);
    const reloj = new Promise(r => programar(() => r(null), topeMs || 5000));
    return Promise.race([voz, reloj]).then(dur => (typeof dur === 'number' ? dur : 0));
  }

  async function decirCrudo(texto, turno) {
    if (!texto) return;
    const mio = turno !== undefined ? turno : ++turnoVoz;
    ultimoTexto = texto;
    dichoHace = Date.now();
    try {
      navigator.sendBeacon('/api/dicho', new Blob([JSON.stringify({
        texto: texto, actividad: d.actividad, indice: d.indice,
      })], { type: 'application/json' }));
    } catch (e) { /* sin registro se sigue jugando */ }

    if (mudo) return;
    const resultado = await sonarServidor(texto, mio);
    if (resultado === 'ok') { fallosSeguidos = 0; return ultimaDuracion; }
    if (resultado === 'descartada') return;
    if (resultado === 'permiso') { pendiente = texto; return; }
    // Si el servidor falla NO se cambia a la voz del navegador: es la que sonaba
    // robótica y se mezclaba con la buena. Se calla y se reintenta en la siguiente.
    fallosSeguidos += 1;
    return;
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
    const carita = document.getElementById('carita');
    if (carita) { carita.classList.remove('duda'); void carita.offsetWidth; carita.classList.add('duda'); }
    if (fallos === 1) { decir(d.ayuda || 'Vamos a mirarlo juntos.'); return; }
    decir(d.animo || 'Casi. Mira otra vez.');
    senalar();
  }

  function senalar() {
    escena.classList.add('guiando');
    // Solo la respuesta correcta, marcada al construirla. El respaldo anterior
    // cogía el primer botón del DOM, y como se barajan, señalaba a menudo una
    // respuesta equivocada.
    const cual = document.querySelector('.numeros button[data-ok="1"]')
      || document.querySelector('#opciones button[data-ok="1"]')
      || document.querySelector('.ficha[data-ok="1"]')
      || document.querySelector('.hueco-letra:not(.hecho)');
    if (cual) cual.classList.add('pista');
  }

  const ayuda = pista;

  // Cierre de verdad: para la voz, aborta lo pendiente y sale. El servidor
  // también corta (api_paso), así que recargar no reabre la sesión.
  function cerrar(motivo) {
    if (cerrado || d.preview) return;
    cerrado = true;
    terminado = true;
    limpiar();
    callar();
    const despedida = d.despedida || '';
    const irse = () => { try { window.location.href = '/fin?motivo=' + encodeURIComponent(motivo || 'tiempo'); } catch (e) { /* sin salida */ } };
    // La despedida no puede retener el cierre: si el audio no arranca, a los
    // 2,5 s se va igual (antes eran 6 y el niño se quedaba mirando la última
    // pantalla como si estuviera colgada).
    // Las despedidas del set duran hasta ~5,7 s (p90 3,3): con 2,5 s se cortaban
    // a mitad. 7 s de tope, 9 s de salida forzada.
    if (despedida) { decirConTope(despedida, 7000).then(irse); programar(irse, 9000); } else irse();
  }

  function acierto() {
    if (terminado) return;
    terminado = true;
    limpiar();
    zumba([18, 55, 18]);
    flash('bien');
    sube('⭐');
    const carita = document.getElementById('carita');
    if (carita) { carita.classList.remove('salta'); void carita.offsetWidth; carita.classList.add('salta'); }
    decir(d.refuerzo);
    enviar(true, fallos >= 2 ? 2 : (fallos === 1 ? 1 : 0));
  }

  function enviar(acierto, nivelAyuda) {
    if (cerrado) return;
    const ms = Date.now() - empezado;
    fetch('/api/intento', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ indice: d.indice, acierto: acierto, ayuda: nivelAyuda, ms: ms }),
    })
      .then(r => r.json())
      .then(res => {
        if (d.preview) { window.location.href = '/adulto'; return; }
        // Se deja oír el refuerzo entero antes de cambiar de pantalla; el tope
        // de 7 s evita que una voz colgada atasque el paso.
        const pausa = new Promise(r => setTimeout(r, acierto ? 1200 : 900));
        const tope = new Promise(r => setTimeout(r, 7000));
        Promise.race([Promise.all([pausa, vozActual]), tope])
          .then(() => { if (!cerrado) siguiente(d.indice + 1); });
      })
      .catch(() => { window.location.href = d.preview ? '/adulto' : '/fin'; });
  }

  // Cambio de paso sin recargar: el AudioContext sigue vivo y la voz no pide
  // permiso otra vez.
  async function siguiente(indice) {
    if (pasoEnVuelo || cerrado) return;
    pasoEnVuelo = true;
    try {
      const r = await fetch('/api/paso?i=' + indice, { headers: { 'Accept': 'application/json' } });
      const datos = await r.json();
      if (datos.fin) { cerrar(datos.motivo || 'fin'); return; }
      const nuevo = document.createElement('div');
      nuevo.innerHTML = datos.html.trim();
      const nodo = nuevo.firstElementChild;
      // La escena que se va sale hacia arriba (160 ms) antes de que entre la
      // siguiente: el paso no se corta en seco, se encadena.
      escena.classList.add('sale');
      await new Promise(r => setTimeout(r, 160));
      escena.replaceWith(nodo);
      escena = nodo;
      // La URL acompaña al paso para que recargar no vuelva al principio.
      try { history.replaceState(null, '', '/j/' + datos.indice); } catch (e) { /* da igual */ }
      pintarPuntos(datos.indice, datos.total);
      montar({ conSaludo: false });
    } catch (e) {
      window.location.href = '/j/' + indice;
    } finally {
      pasoEnVuelo = false;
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
        // Imán: la caja que hay debajo se ilumina. El niño ve a dónde va.
        const bajo = document.elementFromPoint(e.clientX, e.clientY);
        const caja = bajo && bajo.closest('[data-destino]');
        destinos.forEach(o => o.classList.toggle('listo', o === caja));
        // Imán: a menos de 26 px del borde la caja ya avisa (`.casi`), así el
        // niño sabe que soltar allí sirve antes de soltar.
        if (!caja) {
          for (const o of destinos) {
            const r = o.getBoundingClientRect();
            const dx = Math.max(r.left - e.clientX, 0, e.clientX - r.right);
            const dy = Math.max(r.top - e.clientY, 0, e.clientY - r.bottom);
            if (Math.hypot(dx, dy) < 26) { o.classList.add('casi'); break; }
          }
        } else {
          destinos.forEach(o => o.classList.remove('casi'));
        }
      }
    });

    ficha.addEventListener('pointerup', (e) => {
      if (!origen) return;
      origen = null;
      const habia = !!fantasma;
      // Se pregunta por el punto ANTES de devolver la visibilidad: con la ficha
      // visible, elementFromPoint devolvía la propia ficha y el soltar se perdía.
      const el = habia ? document.elementFromPoint(e.clientX, e.clientY) : null;
      const destino = el && el.closest('[data-destino]');
      if (fantasma) { fantasma.remove(); fantasma = null; }
      ficha.style.visibility = '';
      destinos.forEach(o => o.classList.remove('listo', 'casi'));
      if (!habia) return;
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
      // La buena queda marcada al construirla: la pista ya no tiene que
      // adivinar cuál es entre botones barajados.
      if (n === total) b.dataset.ok = '1';
      b.addEventListener('pointerdown', () => { if (!terminado) decir(String(n)); });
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
        limpiar();
        fichas.forEach((f, i) => programar(() => {
          f.classList.add('destacada');
          decir(String(i + 1));
          programar(() => f.classList.remove('destacada'), 550);
        }, 900 + i * 700));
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
        // Repetir un objeto ya contado: se vuelve a marcar, sin decirlo. «Otra
        // vez» no le dice nada a quien no lee.
        f.classList.remove('contada');
        requestAnimationFrame(() => f.classList.add('contada'));
        zumba(8);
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
        zumba(10);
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
      // La caja late cuando recibe algo: sin esto, meter una ficha no se nota.
      caja.classList.remove('recibe');
      void caja.offsetWidth;
      caja.classList.add('recibe');
      setTimeout(() => caja.classList.remove('recibe'), 420);
      dentro += 1;
      if (Date.now() - dichoHace > 1200) decir('¡Dentro!');
      if (quedanValidas() === 0 || dentro >= objetivo) setTimeout(acierto, 500);
    }

    // Ninguna ficha válida en pantalla: no se puede resolver. Mejor pasar de
    // largo contándolo como necesitado de cambio que dejar al niño atascado.
    if (objetivo === 0 && fichas.length) setTimeout(acierto, 700);

    fichas.forEach(f => arrastrar(f, [caja], () => colocar(f)));
    // Un toque también coloca: a los cuatro años el arrastre fino no siempre
    // sale, y si no sale la pantalla se queda igual y el niño repite el toque
    // oyendo el mismo nombre. Arrastrar sigue funcionando.
    fichas.forEach(f => f.addEventListener('click', () => colocar(f)));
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

    function dentroDe(plato) {
      let capa = plato.querySelector('.dentro');
      if (!capa) { capa = document.createElement('div'); capa.className = 'dentro'; plato.appendChild(capa); }
      return capa;
    }

    function preguntar() {
      programar(() => {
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
        dentroDe(vacio);
        lleno.querySelectorAll('.dentro img').forEach(original => {
          // Clonar quita los listeners de la ronda anterior: sin esto, un toque
          // lanzaba dos comprobaciones y la frase se repetía.
          const img = original.cloneNode(true);
          original.replaceWith(img);
          img.style.pointerEvents = 'auto';
          img.addEventListener('click', () => {
            if (terminado) return;
            dentroDe(vacio).appendChild(img);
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
        if (id === correcta) b.dataset.ok = '1';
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


  // Números en letras: al sintetizar, «2» sale seco y a veces se lee «dos»
  // pegado a la palabra siguiente. En letras, la frase respira.
  const EN_LETRAS = ['cero', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete',
    'ocho', 'nueve', 'diez', 'once', 'doce', 'trece', 'catorce', 'quince', 'dieciséis',
    'diecisiete', 'dieciocho', 'diecinueve', 'veinte'];
  function enLetras(n) { return EN_LETRAS[n] || String(n); }

  // ------------------------------------------------- elegir (una de tres) ---
  // Una sola mecánica para cuatro ideas distintas —sumar, descomponer, letra
  // pareja y sonido inicial—: la escena se pinta desde el escalón y las
  // opciones se generan aquí. Lo que cambia entre modos es el dibujo, no la
  // regla: tocar la buena avanza, tocar otra da pista y vuelve a intentarlo.
  function montarElegirGenerico() {
    const zona = document.getElementById('zona');
    const caja = document.getElementById('opciones');
    if (!zona || !caja) { montarFiltrar(); return; }
    const modo = zona.dataset.modo || '';
    const objetos = (zona.dataset.objetos || '').split(',').filter(Boolean);
    const cuantas = Math.max(2, Number(zona.dataset.cuantas || 3));
    const pool = (zona.dataset.pool || 'E,A,I,O,U,M,S,P,L').split(',').filter(Boolean);
    // Tres respuestas en una sola fila: en rejilla de dos quedaba un hueco
    // vacío abajo a la derecha que parecía un botón que faltaba.
    caja.classList.add('fila');

    function objeto(i) {
      const img = document.createElement('img');
      img.src = '/img/' + objetos[i % Math.max(1, objetos.length)] + '.svg?v=' + d.versionImg;
      img.alt = '';
      img.draggable = false;
      return img;
    }

    function fichas(cuantas, contenedor, clase) {
      for (let i = 0; i < cuantas; i += 1) {
        const f = document.createElement('div');
        f.className = clase || 'ficha quieta';
        f.appendChild(objeto(i));
        contenedor.appendChild(f);
      }
    }

    function signo(txt) {
      const s = document.createElement('div');
      s.className = 'signo';
      s.textContent = txt;
      return s;
    }

    function botones(valores, correcta, alAcertar, conPuntos) {
      valores.forEach(v => {
        const b = document.createElement('button');
        b.textContent = v;
        // A los cuatro años la cifra todavía se lee despacio: los puntos de
        // debajo dejan emparejar la cantidad sin pasar por el número.
        if (conPuntos && Number(v) > 0 && Number(v) <= 8) {
          const pts = document.createElement('span');
          pts.className = 'puntos-op';
          pts.textContent = '●'.repeat(Number(v));
          b.appendChild(pts);
        }
        b.setAttribute('aria-label', String(v));
        b.dataset.valor = String(v);
        if (String(v) === String(correcta)) b.dataset.ok = '1';
        // El número se oye al tocarlo, antes del resultado: así el botón no es
        // un símbolo mudo.
        b.addEventListener('pointerdown', () => {
          // Si la consigna o el refuerzo están sonando, no se pisa: el número
          // espera. Antes el toque cortaba la frase a media palabra.
          if (!terminado && !hablando) decir(String(v));
        });
        b.addEventListener('click', () => {
          if (terminado) return;
          if (String(v) === String(correcta)) {
            if (esperando) return;           // ya se está celebrando este acierto
            esperando = true;
            b.classList.add('bien');
            setTimeout(() => b.classList.remove('bien'), 900);
            alAcertar();
            return;
          }
          b.classList.add('mal');
          setTimeout(() => b.classList.remove('mal'), 320);
          pista();
        });
        caja.appendChild(b);
      });
    }

    function opcionesDeNumero(correcta, cuantas_) {
      const out = new Set([correcta]);
      let delta = 1;
      while (out.size < cuantas_ && delta < 8) {
        // Nunca el 0: con tres objetos, el cero no se puede acertar contando.
        if (correcta - delta >= 1) out.add(correcta - delta);
        if (out.size < cuantas_) out.add(correcta + delta);
        delta += 1;
      }
      return [...out].sort(() => Math.random() - 0.5);
    }

    const zona2 = document.createElement('div');
    zona2.className = 'escena-elegir';

    if (modo === 'suma') {
      const a = Number(zona.dataset.a || 0);
      const b = Number(zona.dataset.b || 0);
      const g1 = document.createElement('div'); g1.className = 'grupo';
      const g2 = document.createElement('div'); g2.className = 'grupo';
      fichas(a, g1);
      fichas(b, g2);
      // La cuenta se lee entera: grupo + grupo = resultado. Sin el resultado a la
      // vista, el niño solo veía una interrogación y el acierto no enseñaba nada.
      const resultado = document.createElement('div');
      resultado.className = 'resultado';
      resultado.textContent = '?';
      zona2.appendChild(g1); zona2.appendChild(signo('+')); zona2.appendChild(g2);
      zona2.appendChild(signo('=')); zona2.appendChild(resultado);
      zona.appendChild(zona2);
      botones(opcionesDeNumero(a + b, cuantas), a + b, () => {
        resultado.textContent = String(a + b);
        resultado.classList.add('lleno');
        zumba([16, 40, 16]);
        // Primero se dice la cuenta y luego el refuerzo: si sonaran a la vez, se
        // pisarían y no se entendería ninguna de las dos.
        decirConTope(`${enLetras(a)} más ${enLetras(b)} son ${enLetras(a + b)}`, 6000).then(() => {
          programar(() => acierto(), 400);
        });
      });
      return;
    }

    if (modo === 'cifra') {
      // La cifra manda: se ve el número escrito y tres grupos de objetos; se
      // toca el grupo que tiene esa cantidad (grafía ↔ cantidad, 6 a 10).
      const cifra = Number(zona.dataset.cifra || 0);
      const grupos = (zona.dataset.grupos || '').split(',').filter(Boolean).map(Number);
      const grande = document.createElement('button');
      grande.className = 'letra-grande cifra-grande';
      grande.type = 'button';
      grande.textContent = String(cifra);
      grande.setAttribute('aria-label', 'escuchar el número');
      // Tocar la cifra la nombra: la grafía y su nombre se oyen juntos.
      grande.addEventListener('click', () => { if (!terminado && !hablando) decir(String(cifra)); });
      zona2.appendChild(grande);
      zona.appendChild(zona2);
      caja.classList.add('cifras');
      grupos.forEach(n => {
        const b = document.createElement('button');
        b.className = 'grupo-op';
        b.dataset.valor = String(n);
        b.setAttribute('aria-label', String(n));
        if (n === cifra) b.dataset.ok = '1';
        const g = document.createElement('span');
        g.className = 'grupo-chico';
        for (let i = 0; i < n; i += 1) g.appendChild(objeto(i));
        b.appendChild(g);
        b.addEventListener('pointerdown', () => { if (!terminado && !hablando) decir(String(n)); });
        b.addEventListener('click', () => {
          if (terminado) return;
          if (n === cifra) {
            if (esperando) return;
            esperando = true;
            b.classList.add('bien');
            grande.classList.add('acertada');
            setTimeout(() => b.classList.remove('bien'), 900);
            acierto();
            return;
          }
          b.classList.add('mal');
          setTimeout(() => b.classList.remove('mal'), 320);
          pista();
        });
        caja.appendChild(b);
      });
      return;
    }

    if (modo === 'descomponer') {
      const visibles = Number(zona.dataset.visibles || 0);
      const nido = Number(zona.dataset.nido || 4);
      // El nido se dibuja entero: tantos sitios como caben, los que se ven con
      // su huella y los que faltan con una hoja cada uno. La respuesta se cuenta
      // —cuántas hojas hay— en vez de restarse de cabeza, que es lo que pide
      // descomponer el 4 a esta edad. Antes había UNA hoja para cualquier
      // cantidad oculta y el dibujo decía «queda una» con la respuesta en dos.
      // La rejilla la elige el total, no la pantalla: 2 columnas hasta 4 (el 4
      // queda en cuadrado exacto), 3 con 5 o 6 (5 es 3+2 centrado) y 5 a partir
      // de 7, como el marco de diez. En filas explícitas, porque así el 3 y el 5
      // quedan centrados de verdad y no como un escalón pegado a la izquierda.
      const columnas = nido <= 4 ? 2 : (nido <= 6 ? 3 : 5);
      const fila = document.createElement('div');
      fila.className = 'nido-fila';
      fila.style.setProperty('--cols', String(columnas));
      const hojas = [];
      const faltan = Math.max(0, nido - visibles);
      const sitios = [];
      for (let i = 0; i < nido; i += 1) {
        const sitio = document.createElement('div');
        if (i < visibles) {
          sitio.className = 'sitio';
          sitio.appendChild(objeto(i));
        } else {
          sitio.className = 'sitio escondido';
          const oculta = objeto(i);
          oculta.className = 'dentro-hoja';
          const hoja = document.createElement('img');
          hoja.className = 'hoja';
          hoja.alt = '';
          hoja.src = '/img/hoja.svg?v=' + d.versionImg;
          hoja.draggable = false;
          sitio.appendChild(oculta);
          sitio.appendChild(hoja);
          hojas.push(hoja);
        }
        sitios.push(sitio);
      }
      for (let i = 0; i < sitios.length; i += columnas) {
        const linea = document.createElement('div');
        linea.className = 'nido-linea';
        sitios.slice(i, i + columnas).forEach(s => linea.appendChild(s));
        fila.appendChild(linea);
      }
      zona2.appendChild(fila);
      zona.appendChild(zona2);
      botones(opcionesDeNumero(faltan, cuantas), faltan, () => {
        // Se levantan las hojas una a una: el niño ve las dos partes del cuatro.
        hojas.forEach((h, k) => programar(() => {
          h.classList.add('levantada');
          if (h.parentElement) h.parentElement.classList.add('abierto');
        }, k * 170));
        decirConTope(`${enLetras(visibles)} y ${enLetras(faltan)} son ${enLetras(nido)}`, 6000).then(() => {
          programar(() => acierto(), 400);
        });
      }, true);
      return;
    }

    if (modo === 'letra') {
      const letra = (zona.dataset.letra || 'E').trim();
      const grande = document.createElement('div');
      grande.className = 'letra-grande';
      grande.textContent = letra;
      zona2.appendChild(grande);
      zona.appendChild(zona2);
      const correcta = letra.toLowerCase();
      const otras = pool.map(l => l.toLowerCase()).filter(l => l !== correcta);
      const vals = [correcta, ...otras.slice(0, cuantas - 1)].sort(() => Math.random() - 0.5);
      botones(vals, correcta, acierto);
      return;
    }

    if (modo === 'sonido') {
      const palabra = (zona.dataset.palabra || '').trim();
      const letra = (zona.dataset.letra || 'E').trim();
      const altavoz = document.createElement('button');
      altavoz.className = 'altavoz';
      altavoz.textContent = '🔊';
      altavoz.setAttribute('aria-label', 'escuchar otra vez');
      altavoz.addEventListener('click', async () => {
        altavoz.classList.add('sonando');
        await decir(palabra);
        setTimeout(() => altavoz.classList.remove('sonando'), 400);
      });
      zona2.appendChild(altavoz);
      zona.appendChild(zona2);
      const correcta = letra.toUpperCase();
      const otras = pool.map(l => l.toUpperCase()).filter(l => l !== correcta);
      const vals = [correcta, ...otras.slice(0, cuantas - 1)].sort(() => Math.random() - 0.5);
      botones(vals, correcta, acierto);
      return;
    }

    if (modo === 'palabra') {
      const palabra = (zona.dataset.palabra || '').toUpperCase().replace(/[^A-ZÁÉÍÓÚÑ]/g, '');
      const huecos = document.createElement('div');
      huecos.className = 'huecos';
      for (let i = 0; i < palabra.length; i += 1) {
        const h = document.createElement('span');
        h.className = 'hueco-letra';
        h.dataset.pos = String(i);
        // La letra se ve en gris muy claro: es el modelo que se copia. Sin él,
        // cuatro rayas no dicen qué palabra hay que formar.
        const guia = document.createElement('b');
        guia.className = 'letra-guia';   // no `.fantasma`: esa es la ficha flotante
        guia.textContent = palabra[i];
        h.appendChild(guia);
        huecos.appendChild(h);
      }
      zona2.appendChild(huecos);
      zona.appendChild(zona2);

      const letras = palabra.split('');
      let colocadas = 0;
      const botonesLetra = [];
      const mezcladas = [...letras].sort(() => Math.random() - 0.5);
      // La letra que toca va marcada con data-ok: sin eso la pista (`senalar`)
      // no tenía a qué apuntar y el niño oía «mira otra vez» sin nada que mirar.
      // Se vuelve a marcar después de cada acierto, que cambia cuál toca.
      const marcarSiguiente = () => {
        botonesLetra.forEach(b => delete b.dataset.ok);
        const objetivo = letras[colocadas];
        const libre = botonesLetra.find(b => !b.classList.contains('usada') && b.textContent === objetivo);
        if (libre) libre.dataset.ok = '1';
      };
      mezcladas.forEach((l, idx) => {
        const b = document.createElement('button');
        b.textContent = l;
        b.className = 'letra-suelta';
        b.dataset.pos = String(idx);
        botonesLetra.push(b);
        b.addEventListener('click', () => {
          if (terminado || b.classList.contains('usada')) return;
          if (l === letras[colocadas]) {
            huecos.children[colocadas].innerHTML = '<b class="puesta">' + l + '</b>';
            b.classList.add('usada');
            colocadas += 1;
            zumba(12);
            decir(l);
            marcarSiguiente();
            if (colocadas === letras.length) setTimeout(acierto, 350);
            return;
          }
          b.classList.add('mal');
          setTimeout(() => b.classList.remove('mal'), 320);
          pista();
        });
        caja.appendChild(b);
      });
      marcarSiguiente();
      return;
    }

    // Modo desconocido: mejor una pantalla honesta que un lienzo vacío.
    zona2.textContent = '…';
    zona.appendChild(zona2);
    setTimeout(acierto, 600);
  }

  // ------------------------------------------------------------- trazo ------
  // Repasar con el dedo: el glifo se dibuja punteado y se mide cuántos puntos de
  // la guía ha tocado el trazo. Cubrir dos tercios se da por bueno —a los cuatro
  // años el temblor es la norma— y se ve un porcentaje que sube.
  const GLIFOS = {
    '0': [elipse(50, 50, 25, 34)],
    '1': [[[36, 26], [50, 14], [50, 86]], [[34, 86], [66, 86]]],
    '2': [[[26, 32], [31, 22], [42, 16], [54, 16], [65, 23], [68, 35], [63, 47], [30, 86], [73, 86]]],
    '3': [[[28, 21], [44, 15], [60, 20], [65, 32], [55, 45], [43, 46]],
          [[43, 46], [58, 48], [68, 60], [63, 76], [48, 84], [33, 79], [27, 69]]],
    '4': [[[58, 14], [24, 66], [78, 66]], [[58, 14], [58, 86]]],
    'E': [[[70, 14], [34, 14], [34, 86], [70, 86]], [[34, 50], [63, 50]]],
    'e': [[[30, 56], [68, 56], [66, 40], [54, 32], [42, 34], [32, 44], [28, 58], [33, 73], [46, 82], [60, 79], [67, 73]]],
  };

  function elipse(cx, cy, rx, ry, n = 54) {
    const pts = [];
    for (let i = 0; i <= n; i += 1) {
      const t = (i / n) * Math.PI * 2;
      pts.push([cx + Math.cos(t) * rx, cy + Math.sin(t) * ry]);
    }
    return pts;
  }

  function muestrear(trazos, paso) {
    const out = [];
    trazos.forEach(pts => {
      for (let i = 1; i < pts.length; i += 1) {
        const [x0, y0] = pts[i - 1];
        const [x1, y1] = pts[i];
        const largo = Math.hypot(x1 - x0, y1 - y0);
        const n = Math.max(1, Math.round(largo / paso));
        for (let k = 0; k < n; k += 1) {
          out.push([x0 + ((x1 - x0) * k) / n, y0 + ((y1 - y0) * k) / n]);
        }
      }
    });
    return out;
  }

  function montarTrazo() {
    const zona = document.getElementById('zona');
    const lienzo = document.getElementById('lienzo');
    const pistaEl = document.getElementById('trazo-pista');
    if (!zona || !lienzo) { montarFiltrar(); return; }
    const glifos = (zona.dataset.glifos || '').split(',').filter(Boolean);
    let indice = 0;

    const ctx2 = lienzo.getContext('2d');
    const W = lienzo.width;
    const H = lienzo.height;
    const margen = W * 0.12;
    const escala = (W - margen * 2) / 100;
    const aLienzo = ([x, y]) => [margen + x * escala, margen + y * escala];

    let guia = [];        // puntos de la guía en coordenadas del lienzo
    let tocados = new Set();
    let pintando = false;
    let ultimo = null;

    function pintarGuia() {
      ctx2.clearRect(0, 0, W, H);
      // Silueta tenue del glifo: da forma sin decir «hazlo así».
      ctx2.lineWidth = W * 0.055;
      ctx2.lineCap = 'round';
      ctx2.lineJoin = 'round';
      ctx2.strokeStyle = 'rgba(255,255,255,0.10)';
      (GLIFOS[glifos[indice]] || []).forEach(pts => {
        ctx2.beginPath();
        pts.map(aLienzo).forEach(([x, y], i) => (i ? ctx2.lineTo(x, y) : ctx2.moveTo(x, y)));
        ctx2.stroke();
      });
      // Guía punteada.
      guia = muestrear(GLIFOS[glifos[indice]] || [], 3.2).map(aLienzo);
      tocados = new Set();
      ctx2.fillStyle = 'rgba(255,214,102,0.85)';
      guia.forEach(([x, y]) => {
        ctx2.beginPath();
        ctx2.arc(x, y, W * 0.006, 0, Math.PI * 2);
        ctx2.fill();
      });
      // Punto verde de salida.
      const [sx, sy] = guia[0] || [margen, margen];
      ctx2.beginPath();
      ctx2.fillStyle = '#57c96b';
      ctx2.arc(sx, sy, W * 0.022, 0, Math.PI * 2);
      ctx2.fill();
      if (pistaEl) {
        pistaEl.textContent = glifos.length > 1
          ? 'Empieza en el punto verde · ' + (indice + 1) + ' de ' + glifos.length
          : 'Empieza en el punto verde';
      }
    }

    function pos(e) {
      const r = lienzo.getBoundingClientRect();
      return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H];
    }

    function marcar(x, y) {
      const nuevos = [];
      for (let i = 0; i < guia.length; i += 1) {
        if (tocados.has(i)) continue;
        const [gx, gy] = guia[i];
        if (Math.hypot(gx - x, gy - y) < W * 0.045) { tocados.add(i); nuevos.push([gx, gy]); }
      }
      // Lo repasado se queda verde: la huella dice por dónde va sin escribir un
      // porcentaje que el niño no puede leer.
      if (nuevos.length) {
        ctx2.fillStyle = '#57c96b';
        nuevos.forEach(([gx, gy]) => {
          ctx2.beginPath();
          ctx2.arc(gx, gy, W * 0.010, 0, Math.PI * 2);
          ctx2.fill();
        });
      }
      const pct = guia.length ? Math.round((tocados.size / guia.length) * 100) : 0;
      if (pct >= 62 && !terminado) {
        if (indice + 1 < glifos.length) {
          indice += 1;
          setTimeout(pintarGuia, 320);
          decir('¡Ese! Ahora el siguiente.');
        } else {
          acierto();
        }
      }
    }

    lienzo.addEventListener('pointerdown', (e) => {
      if (terminado) return;
      pintando = true;
      try { lienzo.setPointerCapture(e.pointerId); } catch (err) { /* sin captura */ }
      ultimo = pos(e);
      ctx2.strokeStyle = 'rgba(107,167,216,0.95)';
      ctx2.lineWidth = W * 0.035;
      ctx2.lineCap = 'round';
      ctx2.beginPath();
      ctx2.moveTo(ultimo[0], ultimo[1]);
      marcar(ultimo[0], ultimo[1]);
    });

    lienzo.addEventListener('pointermove', (e) => {
      if (!pintando || terminado) return;
      const p = pos(e);
      ctx2.lineTo(p[0], p[1]);
      ctx2.stroke();
      ctx2.beginPath();
      ctx2.moveTo(p[0], p[1]);
      marcar(p[0], p[1]);
      ultimo = p;
    });

    ['pointerup', 'pointercancel'].forEach(ev => lienzo.addEventListener(ev, () => {
      pintando = false;
      ultimo = null;
    }));

    pintarGuia();
  }

  // ------------------------------------------------------------- arranque ---
  // Entrada en cascada: cada hijo de la escena entra un poco después del
  // anterior (el orden lo fija --i). La primera vez espera dos frames para que
  // el navegador vea el estado inicial y la transición se dibuje.
  function escenaEntra() {
    [...escena.children].forEach((n, i) => n.style.setProperty('--i', String(i)));
    escena.classList.remove('dentro', 'sale');
    void escena.offsetWidth;
    requestAnimationFrame(() => requestAnimationFrame(() => escena.classList.add('dentro')));
  }

  function montar({ conSaludo = true } = {}) {
    esperando = false;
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
      versionImg: ds.versionImg || '', versionVoz: ds.versionVoz || '',
      paso: Number(ds.paso || 1),
      totalPasos: Number(ds.totalPasos || 6), final: ds.final === '1',
      companero: ds.companero || '', saludo: ds.saludo || '',
      despedida: ds.despedida || '',
      animo: ds.animo || '', emoji: ds.emoji || '',
    };
    limpiar();
    terminado = false;
    cerrado = false;
    pasoEnVuelo = false;
    fallos = 0;
    nombrados = new Set();
    dichoHace = 0;
    const carita = document.getElementById('carita');
    if (carita) {
      // El compañero es ilustración; el emoji queda solo como respaldo. Antes
      // esto metía el emoji como texto y borraba el dibujo en el primer saludo.
      if (!carita.querySelector('.carita-img')) {
        carita.innerHTML = '<img class="carita-img" alt=""><span class="carita-emoji"></span>';
      }
      const img = carita.querySelector('.carita-img');
      // El compañero se elige por su id, que es el campo que trae la escena.
      // Con d.id (que no existe) siempre salía el cohete: Rex y Piko perdían
      // la cara a mitad de sesión.
      const arte = { zum: 'r-cohete', rex: 'r-dino', piko: 'r-pelota' }[d.companero] || 'r-cohete';
      if (img && img.getAttribute('src') !== '/static/arte/' + arte + '.png') {
        img.onerror = () => img.classList.add('roto');
        img.src = '/static/arte/' + arte + '.png';
      }
      const emo = carita.querySelector('.carita-emoji');
      if (emo) emo.textContent = d.emoji || '';
      carita.classList.remove('salta', 'duda');
    }

    if (d.modo === 'patron') montarPatron();
    else if (d.mecanica === 'elegir') montarElegirGenerico();
    else if (d.mecanica === 'trazo') montarTrazo();
    else if (d.modo === 'repartir') montarRepartir();
    else if (d.mecanica === 'contar-y-elegir') montarElegir();
    else if (d.mecanica === 'contar-y-tocar') montarContar();
    else montarFiltrar();

    escena.classList.add('listo');
    escenaEntra();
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
    // Antes de montar no hay datos: el reloj no debe enseñar «NaN min».
    if (!d.presupuesto || !d.inicio) return;
    const transcurrido = (Date.now() - (d.inicio * 1000 || Date.now())) / 1000;
    const quedan = Math.max(0, Math.round((d.presupuesto - transcurrido) / 60));
    // Sin reloj en pantalla: se calcula para el corte del servidor, no se enseña.
    reloj.textContent = '';
    // El presupuesto se cumple aquí, no solo se pinta: si el plan es más largo
    // que los minutos, la sesión termina igual.
    if (d.presupuesto && d.inicio && transcurrido >= d.presupuesto && !terminado && !cerrado) {
      cerrar('tiempo');
    }
  }
  setInterval(tic, 1000);

  document.getElementById('repetir').addEventListener('click', () => decir(ultimoTexto || d.instruccion));
  document.getElementById('silencio').addEventListener('click', (e) => {
    mudo = !mudo;
    e.currentTarget.textContent = mudo ? '🔇' : '🔈';
    if (mudo) callar(); else decir(ultimoTexto || d.instruccion);
  });

  // En pantalla táctil el navegador cancela el `click` si el dedo se mueve un
  // par de píxeles (lo interpreta como scroll). El niño oye el número y la app
  // no avanza: parece que «se queda pillada». `pointerup` sí llega, así que si
  // en 150 ms no ha habido click, se sintetiza uno.
  let pendienteToque = null;
  document.addEventListener('click', () => { pendienteToque = null; }, true);
  document.addEventListener('pointerup', (e) => {
    if (e.pointerType === 'mouse') return;
    const el = e.target.closest('button, .ficha, .caja, .plato, [data-destino]');
    if (!el) return;
    const marca = setTimeout(() => {
      if (pendienteToque !== marca) return;
      pendienteToque = null;
      el.click();
    }, 150);
    pendienteToque = marca;
  }, true);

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
    // Toda la tarjeta arranca, no solo el altavoz: a los cuatro años el botón
    // pequeño se falla y el altavoz significa «repetir» en el resto de la app.
    pantallaInicio.addEventListener('click', () => {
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
