/* Motor de la actividad. Tres modos: contar, filtrar/repartir y patrón.
   Reglas de casa: nunca se dice «no», nunca se bloquea, siempre hay salida. */
(() => {
  const escena = document.querySelector('.escena');
  if (!escena) return;

  const d = escena.dataset;
  const modo = d.modo;
  const maximo = parseInt(d.maximo || '3', 10);
  const items = (d.items || '').split(',').filter(Boolean);
  const patron = (d.patron || '').split(',').filter(Boolean);
  const indice = parseInt(d.indice || '0', 10);
  const inicio = parseFloat(d.inicio || '0') * 1000;
  const presupuesto = parseInt(d.presupuesto || '720', 10) * 1000;

  const PRON = (() => { try { return JSON.parse(d.pronuncia || '[]'); } catch (e) { return []; } })();

  // El TTS dice «pokeballi»: se sustituye solo en el audio, no en pantalla.
  function paraVoz(texto) {
    let t = texto || '';
    PRON.forEach(r => { t = t.split(r.de).join(r.a); });
    return t;
  }

  let mudo = false;
  let ultimoTexto = d.instruccion || '';
  let empezado = Date.now();
  let terminado = false;

  // ------------------------------------------------------------------ voz --
  const voces = [];
  function cargarVoces() {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.getVoices().forEach(v => voces.push(v));
  }
  cargarVoces();
  if ('speechSynthesis' in window) speechSynthesis.onvoiceschanged = cargarVoces;

  function vozEspanola() {
    const esES = voces.filter(v => /es[-_]ES/i.test(v.lang));
    // En Android la de Google es la que mejor entona; si no, cualquiera de España.
    return esES.find(v => /google/i.test(v.name)) || esES[0] ||
           voces.find(v => /^es/i.test(v.lang)) || null;
  }

  // Un solo reproductor para toda la sesión: en Android, crear un Audio nuevo
  // por frase provoca que algunas no suenen y otras caigan al TTS del sistema
  // (que puede ser latinoamericano). Con un elemento desbloqueado, siempre suena
  // la voz del servidor.
  const reproductor = new Audio();
  reproductor.preload = 'auto';
  let audioListo = false;
  let vozServidor = true;          // si el servidor falla dos veces, se deja de intentar
  let fallos = 0;

  function desbloquearAudio() {
    if (audioListo) return;
    // Un WAV mudo de 1 muestra basta para tener permiso de reproducción.
    reproductor.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAABErAAABAAgAZGF0YQAAAAA=';
    reproductor.play().then(() => { audioListo = true; }).catch(() => {});
  }

  function decir(texto) {
    ultimoTexto = texto || ultimoTexto;
    if (mudo || !texto) return;
    if (vozServidor) {
      try {
        reproductor.pause();
        reproductor.src = '/api/voz?t=' + encodeURIComponent(texto);
        reproductor.currentTime = 0;
        const p = reproductor.play();
        if (p && p.catch) {
          p.then(() => { fallos = 0; }).catch((err) => {
            if (err && err.name === 'AbortError') return;   // la hemos cortado nosotros
            fallos++;
            if (fallos >= 2) vozServidor = false;           // servidor caído: navegador
            decirNavegador(texto);
          });
        }
        return;
      } catch (e) { /* sigue abajo */ }
    }
    decirNavegador(texto);
  }

  function decirNavegador(texto) {
    const v = vozEspanola();
    if (!('speechSynthesis' in window) || !v) return;   // sin castellano, silencio
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(texto);
    u.voice = v; u.lang = v.lang; u.rate = 0.9; u.pitch = 1.0;
    window.speechSynthesis.speak(u);
  }

  // --------------------------------------------------------------- efectos --
  function flash(clase) {
    const f = document.createElement('div');
    f.className = 'flash ' + clase;
    document.body.appendChild(f);
    requestAnimationFrame(() => f.classList.add('activo'));
    setTimeout(() => { f.remove(); }, 700);
  }
  function sube(texto) {
    const s = document.createElement('div');
    s.className = 'sube';
    s.textContent = texto;
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 1200);
  }

  // ------------------------------------------------------- control de tiempo --
  const reloj = document.getElementById('reloj');
  let avisado = false;
  setInterval(() => {
    const restante = presupuesto - (Date.now() - inicio);
    const min = Math.max(0, Math.ceil(restante / 60000));
    if (reloj) reloj.textContent = d.preview ? 'vista previa' : min + ' min';
    if (restante <= 120000 && !avisado && !terminado) {
      avisado = true;
      decir('Queda poquito. Una más y jugamos a otra cosa.');
    }
    if (restante <= 0 && !terminado) {
      terminado = true;
      location.href = '/fin';
    }
  }, 1000);

  // ---------------------------------------------------------------- envío --
  async function enviar(acierto, ayuda) {
    if (terminado) return;
    terminado = true;
    if (d.preview) {                    // vista previa del adulto: no se guarda
      setTimeout(() => { location.href = '/adulto'; }, 1400);
      return;
    }
    const ms = Date.now() - empezado;
    try {
      const r = await fetch('/api/intento', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ indice, acierto, ayuda, ms }),
      });
      const datos = await r.json();
      setTimeout(() => { location.href = datos.siguiente || '/fin'; }, acierto ? 2100 : 1700);
    } catch (e) {
      setTimeout(() => { location.href = '/j/' + (indice + 1); }, 1500);
    }
  }

  function acierto() {
    flash('bien');
    sube('¡Bien!');
    decir(d.refuerzo || '¡Muy bien!');
    enviar(true, ayudaUsada);
  }
  function ayuda() {
    flash('mal');
    decir(d.ayuda || 'Vamos a mirarlo juntos.');
    ayudaUsada = true;
  }

  let ayudaUsada = false;

  // ------------------------------------------------------ botones de la barra --
  document.getElementById('repetir').addEventListener('click', () => decir(ultimoTexto));
  const btnSilencio = document.getElementById('silencio');
  btnSilencio.addEventListener('click', () => {
    mudo = !mudo;
    btnSilencio.classList.toggle('apagado', mudo);
    btnSilencio.textContent = mudo ? '🔇' : '🔈';
    if (mudo && 'speechSynthesis' in window) speechSynthesis.cancel();
    else decir(ultimoTexto);
  });

  // ------------------------------------------------------------------ modos --
  if (modo === 'patron') {
    montarPatron();
  } else if (modo === 'repartir') {
    montarRepartir();
  } else if (d.mecanica === 'contar-y-elegir') {
    montarElegir();
  } else if (d.mecanica === 'contar-y-tocar') {
    montarContar();
  } else {
    montarFiltrar();
  }

  // A partir de aquí los objetos ya tienen sus manejadores: se pueden tocar.
  // Antes de este punto un toque no haría nada y el niño insistiría sin saber por qué.
  escena.classList.add('listo');

  document.addEventListener('pointerdown', desbloquearAudio, { once: true });

  window.addEventListener('pagehide', () => {
    try { reproductor.pause(); } catch (e) {}
    if ('speechSynthesis' in window) speechSynthesis.cancel();
  });

  const pantallaInicio = document.getElementById('inicio');
  // El botón sale solo la primera vez de la sesión: una vez desbloqueado el
  // audio, las siguientes actividades hablan solas.
  const desbloqueado = (() => { try { return sessionStorage.getItem('voz-ok') === '1'; } catch (e) { return false; } })();
  if (pantallaInicio && !desbloqueado) {
    pantallaInicio.querySelector('button').addEventListener('click', () => {
      desbloquearAudio();
      pantallaInicio.classList.add('fuera');
      setTimeout(() => pantallaInicio.remove(), 250);
      try { sessionStorage.setItem('voz-ok', '1'); } catch (e) {}
      decir(d.instruccion);
      empezado = Date.now();
    }, { once: true });
  } else {
    if (pantallaInicio) { pantallaInicio.remove(); }
    decir(d.instruccion);
  }

  // -------------------------------------------------- contar y elegir número --
  function montarElegir() {
    const fichas = [...document.querySelectorAll('.ficha.quieta')];
    const total = fichas.length;
    const contenedor = document.getElementById('numeros');

    // Tres opciones: la correcta y dos vecinas, sin repetir ni bajar de 1.
    const opciones = new Set([total]);
    let delta = 1;
    while (opciones.size < 3) {
      if (total - delta >= 1) opciones.add(total - delta);
      if (opciones.size < 3 && total + delta <= 10) opciones.add(total + delta);
      delta++;
      if (delta > 6) break;
    }
    const barajadas = [...opciones].sort(() => Math.random() - 0.5);

    barajadas.forEach(n => {
      const b = document.createElement('button');
      b.textContent = n;
      b.setAttribute('aria-label', n + ' elementos');
      b.addEventListener('click', () => {
        if (terminado) return;
        if (n === total) { acierto(); return; }
        b.classList.add('mal');
        setTimeout(() => b.classList.remove('mal'), 320);
        ayuda();
        // Le enseña a contar sin decirle que se ha equivocado.
        fichas.forEach((f, i) => setTimeout(() => {
          f.classList.add('destacada');
          decir(String(i + 1));
          setTimeout(() => f.classList.remove('destacada'), 550);
        }, 900 + i * 650));
      });
      contenedor.appendChild(b);
    });

    // Tocar un objeto lo resalta y dice su número: ayuda disponible, no obligatoria.
    fichas.forEach((f, i) => f.addEventListener('click', () => {
      f.classList.add('destacada');
      decir(String(i + 1));
      setTimeout(() => f.classList.remove('destacada'), 500);
    }));
  }

  // -------------------------------------------------------------- contar ----
  function montarContar() {
    const fichas = [...document.querySelectorAll('.ficha')];
    const cuenta = document.getElementById('cuenta');
    let contados = 0;
    let repetido = false;

    fichas.forEach((f, i) => {
      f.addEventListener('click', () => {
        if (terminado) return;
        if (f.classList.contains('contada')) {
          repetido = true;
          ayuda();
          return;
        }
        contados++;
        f.classList.add('contada');
        f.classList.add('toca');
        setTimeout(() => f.classList.remove('toca'), 140);
        cuenta.textContent = contados;
        decir(String(contados) + '.');
        if (contados === fichas.length) {
          setTimeout(() => {
            const bien = contados === maximo && !repetido;
            if (bien) acierto(); else ayuda();
          }, 900);
        }
      });
    });
  }

  // ------------------------------------------------------------- arrastrar ---
  function arrastrar(ficha, destinos, alSoltar) {
    let fantasma = null, origen = null;

    const mover = (e) => {
      if (!fantasma) return;
      fantasma.style.left = (e.clientX - 44) + 'px';
      fantasma.style.top = (e.clientY - 44) + 'px';
    };

    ficha.addEventListener('pointerdown', (e) => {
      origen = { x: e.clientX, y: e.clientY };
      ficha.setPointerCapture(e.pointerId);
    });

    ficha.addEventListener('pointermove', (e) => {
      if (!origen) return;
      if (!fantasma && Math.hypot(e.clientX - origen.x, e.clientY - origen.y) > 8) {
        // Copia flotante: la ficha original se queda en la rejilla para que el
        // tablero no se reordene mientras se arrastra.
        fantasma = ficha.cloneNode(true);
        fantasma.classList.add('fantasma');
        document.body.appendChild(fantasma);
        ficha.style.visibility = 'hidden';
      }
      mover(e);
    });

    ficha.addEventListener('pointerup', (e) => {
      if (!origen) return;
      origen = null;
      const había = !!fantasma;
      if (fantasma) { fantasma.remove(); fantasma = null; }
      ficha.style.visibility = '';
      if (!había) return;                       // ha sido un toque, no un arrastre
      const el = document.elementFromPoint(e.clientX, e.clientY);
      const destino = el && el.closest('[data-destino]');
      if (destino) alSoltar(destino, ficha);
    });

    // Toque sin arrastre: se selecciona y luego se toca el destino.
    ficha.addEventListener('click', () => {
      document.querySelectorAll('.ficha.sel').forEach(o => {
        if (o !== ficha) { o.classList.remove('sel'); o.style.outline = ''; }
      });
      const sel = ficha.classList.toggle('sel');
      ficha.style.outline = sel ? '4px solid var(--azul)' : '';
      document.addEventListener('pointerdown', desbloquearAudio, { once: true });

  window.addEventListener('pagehide', () => {
    try { reproductor.pause(); } catch (e) {}
    if ('speechSynthesis' in window) speechSynthesis.cancel();
  });

  const pantallaInicio = document.getElementById('inicio');
  // El botón sale solo la primera vez de la sesión: una vez desbloqueado el
  // audio, las siguientes actividades hablan solas.
  const desbloqueado = (() => { try { return sessionStorage.getItem('voz-ok') === '1'; } catch (e) { return false; } })();
  if (pantallaInicio && !desbloqueado) {
    pantallaInicio.querySelector('button').addEventListener('click', () => {
      desbloquearAudio();
      pantallaInicio.classList.add('fuera');
      setTimeout(() => pantallaInicio.remove(), 250);
      try { sessionStorage.setItem('voz-ok', '1'); } catch (e) {}
      decir(d.instruccion);
      empezado = Date.now();
    }, { once: true });
  } else {
    if (pantallaInicio) { pantallaInicio.remove(); }
    decir(d.instruccion);
  }
    });
  }

  function montarFiltrar() {
    const caja = document.getElementById('caja');
    const fichas = [...document.querySelectorAll('.ficha')];
    let dentro = 0;
    const objetivo = fichas.filter(f => f.dataset.ok === '1').length;

    caja.addEventListener('click', () => {
      const sel = document.querySelector('.ficha.sel');
      if (sel) colocar(sel, caja);
    });

    function colocar(ficha, destino) {
      const vale = ficha.dataset.ok === '1';
      if (!destino.querySelector('.dentro')) {
        const capa = document.createElement('div');
        capa.className = 'dentro';
        destino.appendChild(capa);
      }
      const quitarSeleccion = () => {
        ficha.classList.remove('sel');
        ficha.style.outline = '';
      };
      if (vale) {
        // Se copia solo la imagen: un clon de la ficha arrastraría sus clases
        // (incluida `.sel`) dentro de la caja y la siguiente pulsación movería
        // la copia en lugar del objeto real.
        const img = document.createElement('img');
        img.src = ficha.querySelector('img').getAttribute('src');
        img.alt = '';
        destino.querySelector('.dentro').appendChild(img);
        quitarSeleccion();
        ficha.remove();
        dentro++;
        decir('¡Dentro!');
        if (dentro === objetivo) acierto();
      } else {
        ayuda();
        quitarSeleccion();
      }
    }
    fichas.forEach(f => arrastrar(f, [caja], (destino) => colocar(f, destino)));
  }

  function montarRepartir() {
    const platos = [...document.querySelectorAll('.plato')];
    const fichas = [...document.querySelectorAll('.ficha.arrastrable')];
    let colocadas = 0;

    platos.forEach(p => p.addEventListener('click', () => {
      const sel = document.querySelector('.ficha.sel');
      if (sel) colocar(sel, p);
    }));

    function colocar(ficha, plato) {
      if (!plato.querySelector('.dentro')) {
        const capa = document.createElement('div');
        capa.className = 'dentro';
        plato.appendChild(capa);
      }
      const img = document.createElement('img');
      img.src = ficha.querySelector('img').getAttribute('src');
      img.alt = '';
      plato.querySelector('.dentro').appendChild(img);
      ficha.classList.remove('sel');
      ficha.style.outline = '';
      ficha.remove();
      colocadas++;
      decir(String(colocadas));
      if (colocadas === fichas.length) preguntar();
    }

    fichas.forEach(f => arrastrar(f, platos, (destino) => colocar(f, destino)));

    function preguntar() {
      setTimeout(() => {
        decir('Ahora toca el plato con más galletas.');
        platos.forEach(p => p.classList.add('elegida'));
        const cuenta = p => p.querySelectorAll('.dentro img').length;
        platos.forEach(p => p.addEventListener('click', () => {
          const a = cuenta(platos[0]), b = cuenta(platos[1]);
          const mas = a === b ? null : (a > b ? platos[0] : platos[1]);
          if (mas === null || p === mas) acierto(); else ayuda();
        }, { once: true }));
      }, 1200);
    }
  }

  function montarPatron() {
    const serie = document.getElementById('serie');
    const opciones = document.getElementById('opciones');
    const visibles = 4;
    const secuencia = [];
    for (let i = 0; i < visibles; i++) secuencia.push(patron[i % patron.length]);

    secuencia.forEach(id => {
      const img = document.createElement('img');
      img.src = '/img/' + id + '.svg';
      serie.appendChild(img);
    });
    const hueco = document.createElement('div');
    hueco.className = 'hueco';
    serie.appendChild(hueco);

    const correcta = patron[visibles % patron.length];
    const mezcla = [...new Set([correcta, ...patron])].sort(() => Math.random() - 0.5);

    mezcla.forEach(id => {
      const b = document.createElement('button');
      b.innerHTML = '<img src="/img/' + id + '.svg" alt="">';
      b.addEventListener('click', () => {
        if (terminado) return;
        if (id === correcta) acierto();
        else ayuda();
      });
      opciones.appendChild(b);
    });
  }
})();
