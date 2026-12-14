import json, sqlite3, sys, time
sys.path.insert(0, '/app/web')
import app as A

acts = A.cargar_actividades()
elig = sys.argv[1] if len(sys.argv) > 1 else 'act-de3-casa-galletas'
niveles = [int(x) for x in (sys.argv[2].split(',') if len(sys.argv) > 2 else ['1'])]
act = next(a for a in acts if a['id'] == elig)
plan = []
for i, n in enumerate(niveles):
    paso = dict(act)
    paso['_nivel'] = n
    paso['_paso'] = i + 1
    paso['_final'] = i == len(niveles) - 1
    paso['_habilidad_foco'] = act['habilidad']
    paso['_bloque'] = 'practica'
    paso['_plan'] = A.PLAN_VERSION
    plan.append(paso)
comp = {'id': 'zum', 'nombre': 'Zum', 'emoji': '🚀', 'saludo': 'Hola', 'animo': 'Casi', 'despedida': '¡Hasta mañana!'}
with A.bd() as c:
    cur = c.execute('INSERT INTO sesiones(inicio, plan, mision, companero, prorroga) VALUES(?,?,?,?,?)',
                    (time.time(), json.dumps(plan, ensure_ascii=False), plan[-1].get('mision', ''),
                     json.dumps(comp, ensure_ascii=False), 45 * 60))
    sid = cur.lastrowid
print(json.dumps({'sid': sid, 'cookie': f'{sid}.{A._firma(str(sid))}'}))
