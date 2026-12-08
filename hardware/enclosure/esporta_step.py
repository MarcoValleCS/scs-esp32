#!/usr/bin/env python3
"""
esporta_step.py - la scatola DIN come modello FreeCAD modificabile (Part Design) e in STEP.

Crea in FreeCAD due corpi Part Design, "Base" e "Coperchio", fatti di operazioni con nome e misure
modificabili: schizzi estrusi (pareti, ganci, molla, bordino), scatole e cilindri additivi
(torrette, appoggi, battute, culla della XIAO) e sottrattivi (fori, finestra USB-C, asole, svasature).
Le quote vengono da gen_enclosure.py (parametri e profili 2D), quindi STL, STEP e modello FreeCAD
nascono dalle stesse misure. Alla fine lo script confronta i due corpi con la geometria di
gen_enclosure.py ricostruita in FreeCAD e si ferma se differiscono.

Uso, con FreeCAD 1.x installato:
  - dentro FreeCAD: Macro -> Macro... -> scegli questo file -> Esegui (il modello resta aperto,
    con i colori);
  - da riga di comando, dalla cartella hardware/enclosure:
        "C:\\Program Files\\FreeCAD 1.1\\bin\\python.exe" esporta_step.py

Scrive:
  scatola.FCStd            modello FreeCAD: corpi Base e Coperchio + gruppo "Ingombri" (PCB, XIAO...)
  scatola_base.step        base, in posizione di montaggio
  scatola_coperchio.step   coperchio, in posizione di montaggio
  scatola.step             i due pezzi insieme
Assi del modello montato: X = profondita' (0 = dorso sulla guida, 56 = frontale), Z = altezza
(0 = fondo), Y = larghezza (base da 0 a -15,8, coperchio fino a -17,8). Unita': mm.
Dentro i corpi (schizzi e operazioni) gli assi sono quelli di gen_enclosure.py: x = profondita',
y = altezza, z = larghezza; il corpo e' poi ruotato di 90 gradi per stare in piedi.

Licenza: CERN-OHL-P-2.0 (come il resto dell'hardware).
"""
import math
import os
import sys
import types

import FreeCAD as App
import Part

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:                                  # alcune versioni non danno __file__ alle macro
    HERE = os.getcwd()
V = App.Vector
GUI = bool(getattr(App, 'GuiUp', 0))

# ----------------------------------------------------------------------------
#  sostituto di manifold3d: solo le operazioni usate da gen_enclosure.py
# ----------------------------------------------------------------------------
def _clean(shape):
    try:
        return shape.removeSplitter()          # unisce le facce complanari lasciate dalle unioni
    except Exception:
        return shape


def _flat(shape):
    """profilo 2D come faccia singola o compound di facce (le unioni restituiscono shell)"""
    f = _clean(shape).Faces
    return f[0] if len(f) == 1 else Part.makeCompound(f)


class _Enum:
    def __getattr__(self, name):
        return name


class CrossSection:
    """profilo 2D nel piano XY (z = 0)"""

    def __init__(self, contours=None, fill_rule=None, _shape=None):
        if _shape is not None:
            self.s = _shape
            return
        faces = [Part.Face(Part.makePolygon([V(p[0], p[1], 0) for p in c] + [V(c[0][0], c[0][1], 0)]))
                 for c in contours]
        self.s = faces[0] if len(faces) == 1 else _flat(faces[0].fuse(faces[1:]))

    @staticmethod
    def square(size):
        return CrossSection(_shape=Part.makePlane(size[0], size[1]))

    @staticmethod
    def circle(r, seg=None):
        return CrossSection(_shape=Part.Face(Part.Wire(Part.makeCircle(r))))

    def translate(self, v):
        s = self.s.copy()
        s.translate(V(v[0], v[1], 0))
        return CrossSection(_shape=s)

    def __add__(self, o):
        return CrossSection(_shape=_flat(self.s.fuse(o.s)))

    def __sub__(self, o):
        return CrossSection(_shape=_flat(self.s.cut(o.s)))

    def offset(self, d, join_type=None, miter_limit=None, seg=None):
        join = 0 if join_type == 'Round' else 2          # 0 = raccordo, 2 = spigolo vivo (miter)
        return CrossSection(_shape=_flat(self.s.makeOffset2D(d, join)))


class Manifold:
    def __init__(self, shape):
        self.s = shape

    @staticmethod
    def extrude(cs, h):
        return Manifold(cs.s.extrude(V(0, 0, h)))

    @staticmethod
    def cube(size):
        return Manifold(Part.makeBox(size[0], size[1], size[2]))

    @staticmethod
    def cylinder(h, r1, r2=None, seg=None):
        if r2 is None or abs(r1 - r2) < 1e-9:
            return Manifold(Part.makeCylinder(r1, h))
        return Manifold(Part.makeCone(r1, r2, h))

    @staticmethod
    def batch_boolean(items, op=None):
        items = list(items)
        return Manifold(_clean(items[0].s.fuse([m.s for m in items[1:]])))

    def translate(self, v):
        s = self.s.copy()
        s.translate(V(*v))
        return Manifold(s)

    def rotate(self, angles):
        s = self.s.copy()
        for axis, a in zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), angles):
            if a:
                s.rotate(V(0, 0, 0), axis, a)
        return Manifold(s)

    def __add__(self, o):
        return Manifold(_clean(self.s.fuse(o.s)))

    def __sub__(self, o):
        return Manifold(_clean(self.s.cut(o.s)))

    def __xor__(self, o):                         # in manifold3d ^ e' l'intersezione
        return Manifold(_clean(self.s.common(o.s)))


fake = types.ModuleType('manifold3d')
fake.Manifold, fake.CrossSection = Manifold, CrossSection
fake.FillRule = fake.JoinType = fake.OpType = _Enum()
sys.modules['manifold3d'] = fake
sys.path.insert(0, HERE)
import gen_enclosure as G  # noqa: E402


# ----------------------------------------------------------------------------
#  modello Part Design
# ----------------------------------------------------------------------------
def _edge_to_sketch(e):
    """spigolo di un profilo (piano z = 0) -> geometria dello schizzo"""
    c = e.Curve
    if isinstance(c, Part.Circle):
        ctr, r = c.Center, c.Radius
        if e.isClosed():
            return Part.Circle(V(ctr.x, ctr.y, 0), V(0, 0, 1), r)
        ang = lambda p: math.atan2(p.y - ctr.y, p.x - ctr.x)   # noqa: E731
        ccw = lambda a, b: (b - a) % (2 * math.pi)             # noqa: E731
        a0, a1 = ang(e.Vertexes[0].Point), ang(e.Vertexes[-1].Point)
        am = ang(e.valueAt((e.FirstParameter + e.LastParameter) / 2))
        s, t = (a0, a0 + ccw(a0, a1)) if ccw(a0, am) < ccw(a0, a1) else (a1, a1 + ccw(a1, a0))
        return Part.ArcOfCircle(Part.Circle(V(ctr.x, ctr.y, 0), V(0, 0, 1), r), s, t)
    a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
    if 'Line' not in type(c).__name__:
        raise SystemExit('ERRORE: spigolo di tipo %s non previsto nei profili' % type(c).__name__)
    return Part.LineSegment(V(a.x, a.y, 0), V(b.x, b.y, 0))


class Corpo:
    """un corpo Part Design costruito con operazioni con nome"""

    def __init__(self, doc, name):
        self.body = doc.addObject('PartDesign::Body', name)
        self.xy = [o for o in self.body.Origin.OriginFeatures
                   if getattr(o, 'Role', '') == 'XY_Plane' or o.Name.startswith('XY_Plane')][0]

    def _new(self, kind, label):
        o = self.body.newObject(kind, kind.split('::')[1])
        o.Label = label
        return o

    def _place(self, o, base, rot=None):
        if hasattr(o, 'MapMode'):
            o.MapMode = 'Deactivated'
        o.Placement = App.Placement(base, rot or App.Rotation())

    def estrusione(self, cs, x0, x1, label):
        """profilo 2D (z = 0) disegnato in uno schizzo alla quota x0 ed estruso fino a x1"""
        sk = self._new('Sketcher::SketchObject', 'Schizzo ' + label)
        if hasattr(sk, 'AttachmentSupport'):
            sk.AttachmentSupport = [(self.xy, '')]
        else:
            sk.Support = (self.xy, [''])
        sk.MapMode = 'FlatFace'
        sk.AttachmentOffset = App.Placement(V(0, 0, x0), App.Rotation())
        for e in cs.s.Edges:
            sk.addGeometry(_edge_to_sketch(e), False)
        pad = self._new('PartDesign::Pad', label)
        pad.Profile = sk
        pad.Length = x1 - x0
        sk.Visibility = False
        return pad

    def scatola(self, z0, z1, y0, y1, x0, x1, label, togli=False):
        o = self._new('PartDesign::SubtractiveBox' if togli else 'PartDesign::AdditiveBox', label)
        o.Length, o.Width, o.Height = z1 - z0, y1 - y0, x1 - x0
        self._place(o, V(z0, y0, x0))
        return o

    def cilindro(self, z, y, r, x0, x1, label, togli=False, r2=None):
        if r2 is None:
            o = self._new('PartDesign::SubtractiveCylinder' if togli else 'PartDesign::AdditiveCylinder', label)
            o.Radius = r
        else:
            o = self._new('PartDesign::SubtractiveCone' if togli else 'PartDesign::AdditiveCone', label)
            o.Radius1, o.Radius2 = r, r2
        o.Height = x1 - x0
        self._place(o, V(z, y, x0))
        return o

    def cilindro_y(self, z, x, r, y0, y1, label, togli=False):
        o = self._new('PartDesign::SubtractiveCylinder' if togli else 'PartDesign::AdditiveCylinder', label)
        o.Radius, o.Height = r, y1 - y0
        self._place(o, V(z, y0, x), App.Rotation(V(1, 0, 0), -90))
        return o


def corpo_base(doc):
    b = Corpo(doc, 'Base')
    b.estrusione(G.body2d, 0, G.SIDE, 'Fianco')
    b.estrusione(G.walls2d, G.SIDE - 0.01, G.XB, 'Pareti')
    b.estrusione(G.HOOK2D, 0, G.XB, 'Gancio fisso DIN')
    for i, (z, y) in enumerate(G.BOSSES, 1):
        circ = G.CI(z, y, G.BOSS_R)
        if abs(circ.s.common(G.outer.s).Area - circ.s.Area) < 1e-6:
            b.cilindro(z, y, G.BOSS_R, G.SIDE - 0.01, G.XB, 'Torretta vite %d' % i)
        else:                                     # torretta tagliata dal contorno esterno
            b.estrusione(circ - (circ - G.outer), G.SIDE - 0.01, G.XB, 'Torretta vite %d' % i)
    for i, (px, py) in enumerate(G.PCB_SUPPORTS, 1):
        z, y = G.pcb2box(px, py)
        b.cilindro(z, y, 1.6, G.SIDE - 0.01, G.PX0, 'Appoggio PCB %d' % i)
    FX = G.PX1 + 1.0
    zb, zf = G.PCB_Z0, G.PCB_Z0 + G.PCB_W
    yb, yt = G.PCB_YTOP - G.PCB_L, G.PCB_YTOP
    fences = [
        (zb - 1.4, zb - 0.25, 40.0, 44.0), (zb - 1.4, zb - 0.25, 70.0, 74.0),
        (zf + 0.25, zf + 1.6, 50.0, 54.0), (zf + 0.25, G.ZS - G.WALL + 0.01, 74.0, 78.0),
        (12.0, 16.0, 29.8 - 0.01, yb - 0.25), (30.0, 34.0, yb - 1.4, yb - 0.25),
        (11.0, 14.0, yt + 0.25, G.H - G.WALL + 0.01), (33.0, 36.0, yt + 0.25, G.H - G.WALL + 0.01),
    ]
    for i, (z0, z1, y0, y1) in enumerate(fences, 1):
        b.scatola(z0, z1, y0, y1, G.SIDE - 0.01, FX, 'Battuta PCB %d' % i)
    b.scatola(G.X_ZC - 5.2, G.X_ZC + 5.2, G.XIAO_Y0, G.XIAO_Y1 - 1.0, G.SIDE - 0.01, G.XIAO_XB,
              'Ripiano XIAO')
    b.scatola(G.X_ZC - 5.0, G.X_ZC + 5.0, G.XIAO_Y1 + 0.4, G.XIAO_Y1 + 2.9, G.SIDE - 0.01,
              G.XIAO_XB + G.XIAO_T + 0.5, 'Battuta XIAO')
    for i, (z, y) in enumerate(G.BOSSES, 1):
        b.cilindro(z, y, G.PILOT_R, 3.0, G.XB + 0.1, 'Foro pilota vite %d' % i, togli=True)
    zj, _ = G.pcb2box(5.0, 16.25)
    b.cilindro_y(zj, G.PX1 + 3.5, 2.7, G.H - G.WALL - 0.5, G.H + 0.5, 'Foro cavo bus', togli=True)
    b.scatola(G.X_ZC - 5.5, G.X_ZC + 5.5, -0.1, G.WALL + 0.1, G.XIAO_XB, G.XB + 0.1,
              'Finestra USB-C', togli=True)
    b.scatola(G.X_ZC - 6.4, G.X_ZC + 6.4, -0.1, 1.0, 5.0, G.XB + 0.1, 'Svaso spina USB-C', togli=True)
    b.scatola(42.3, G.ZS + 0.1, G.XIAO_Y0 - 0.1, G.XIAO_Y1 + 0.1,
              G.XIAO_XB - 0.05, G.XIAO_XB + G.XIAO_T + 0.15, 'Asola stagno XIAO davanti', togli=True)
    b.scatola(22.3, 24.1, G.XIAO_Y0 - 0.1, G.XIAO_Y1 + 0.1,
              G.XIAO_XB - 0.05, G.XIAO_XB + G.XIAO_T + 0.15, 'Asola stagno XIAO dietro', togli=True)
    b.estrusione(G.LATCH2D, 0, G.XB - 0.4, 'Molla di aggancio DIN')
    return b.body


def corpo_coperchio(doc):
    c = Corpo(doc, 'Coperchio')
    c.estrusione(G.outer, G.XB, G.W, 'Piastra')
    lip2d = G.interior.offset(-0.25, 'Miter') - G.interior.offset(-1.35, 'Miter')
    for (z, y) in G.BOSSES:
        lip2d = lip2d - G.CI(z, y, G.BOSS_R + 0.35)
    zj, yj = G.pcb2box(4.3, 16.25)
    lip2d = lip2d - G.R(zj - 5.0, zj + 5.0, yj - 9.0, G.H)
    c.estrusione(lip2d, G.XB - 1.5, G.XB + 0.01, 'Bordino di centraggio')
    for i, (px, py) in enumerate(G.PCB_SUPPORTS, 1):
        z, y = G.pcb2box(px, py)
        c.cilindro(z, y, 1.5, G.PX1 + 0.1, G.XB + 0.01, 'Pressore PCB %d' % i)
    usb_top = G.XIAO_XB + G.XIAO_H
    c.scatola(G.X_ZC - 5.45, G.X_ZC + 5.45, G.WALL - 0.6, G.WALL + 1.0, usb_top + 0.3, G.XB + 0.01,
              'Lingua sopra la USB-C')
    c.scatola(G.X_ZC - 5.45, G.X_ZC + 5.45, 0.0, G.WALL - 0.6, 13.0, G.XB + 0.01,
              'Lingua sopra la USB-C (bordo)')
    c.cilindro(G.X_ZC, G.XIAO_Y1 - 5.6, 1.5, usb_top, G.XB + 0.01, 'Dito ferma XIAO')
    for i, (z, y) in enumerate(G.BOSSES, 1):
        c.cilindro(z, y, 1.15, G.XB - 2.0, G.W + 0.1, 'Foro passante vite %d' % i, togli=True)
        c.cilindro(z, y, 1.15, G.W - 1.05, G.W + 0.001, 'Svasatura vite %d' % i, togli=True, r2=2.2)
    return c.body


# ----------------------------------------------------------------------------
#  controlli, aspetto, esportazione
# ----------------------------------------------------------------------------
MONTATO = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))   # in piedi, altezza = Z


def confronta(body, ref, name):
    """il corpo Part Design deve coincidere con la geometria di gen_enclosure.py"""
    s = body.Shape
    if len(s.Solids) != 1 or not s.isValid():
        raise SystemExit('ERRORE: il corpo %s non e\' un solido unico valido' % name)
    diff = s.cut(ref).Volume + ref.cut(s).Volume
    print('%-10s volume %.1f cm3, differenza da gen_enclosure.py %.4f mm3 %s'
          % (name, s.Volume / 1000, diff, '(ok)' if diff < 0.01 else '** ERRORE **'))
    return diff < 0.01


def colore(obj, rgb, trasparenza=0):
    if not GUI:
        return
    vo = obj.ViewObject
    try:
        vo.ShapeColor = rgb
    except Exception:
        pass
    try:
        vo.Transparency = trasparenza
    except Exception:
        pass


def main():
    doc = App.newDocument('scatola')
    base = corpo_base(doc)
    lid = corpo_coperchio(doc)
    doc.recompute()
    ok = confronta(base, G.make_base().s, 'base') & confronta(lid, G.make_lid().s, 'coperchio')
    common = base.Shape.common(lid.Shape).Volume
    print('base e coperchio in comune: %.3f mm3 %s' % (common, '(ok)' if common < 0.01 else '** ERRORE **'))
    ok &= common < 0.01

    for body in (base, lid):
        body.Placement = MONTATO
    # gli ingombri usati dal controllo di gen_enclosure.py, per vedere i giochi mentre si modifica
    pcb, comps, xiao = G.make_parts()
    grp = doc.addObject('App::DocumentObjectGroup', 'Ingombri')
    grp.Label = 'Ingombri (non stampare)'
    ingombri = []
    for label, m in [('PCB SCS-FE1 v3', pcb)] + list(comps.items()) + list(xiao.items()):
        o = doc.addObject('Part::Feature', 'Ingombro')
        o.Label = label
        s = m.s.copy()
        s.Placement = MONTATO.multiply(s.Placement)   # la posizione dell'ingombro sta nel Placement
        o.Shape = s
        grp.addObject(o)
        ingombri.append(o)
    doc.recompute()
    for o in ingombri:
        for body in (base, lid):
            v = o.Shape.common(body.Shape).Volume
            if v > 0.01:
                print('ERRORE: %s tocca %s (%.2f mm3)' % (o.Label, body.Label, v))
                ok = False

    # visibilita' (serve anche senza interfaccia grafica) e colori (solo con l'interfaccia)
    for body in (base, lid):
        body.Visibility = True
        for f in body.Group:
            if hasattr(f, 'Visibility'):
                f.Visibility = (f == body.Tip)
        for f in [body.Origin] + list(body.Origin.OriginFeatures):   # assi e piani: nascosti
            f.Visibility = False
            if GUI and f.ViewObject:
                f.ViewObject.Visibility = False
    grp.Visibility = True
    for o in ingombri:
        o.Visibility = True
    colore(base, (0.80, 0.80, 0.78))
    colore(lid, (0.55, 0.70, 0.95), 40)
    for o in ingombri:
        rgb = ((0.2, 0.6, 0.3) if o.Label.startswith('PCB') else
               (0.9, 0.4, 0.3) if 'XIAO' in o.Label or 'USB' in o.Label else (0.25, 0.25, 0.3))
        colore(o, rgb, 60)

    doc.saveAs(os.path.join(HERE, 'scatola.FCStd'))

    # STEP con i nomi dei pezzi
    exp = App.newDocument('scatola_step')
    parts = []
    for name, body in (('Base', base), ('Coperchio', lid)):
        f = exp.addObject('Part::Feature', name)
        f.Shape = body.Shape
        parts.append(f)
    exp.recompute()
    try:
        import Import
        Import.export([parts[0]], os.path.join(HERE, 'scatola_base.step'))
        Import.export([parts[1]], os.path.join(HERE, 'scatola_coperchio.step'))
        Import.export(parts, os.path.join(HERE, 'scatola.step'))
    except Exception:
        parts[0].Shape.exportStep(os.path.join(HERE, 'scatola_base.step'))
        parts[1].Shape.exportStep(os.path.join(HERE, 'scatola_coperchio.step'))
        Part.makeCompound([p.Shape for p in parts]).exportStep(os.path.join(HERE, 'scatola.step'))
    App.closeDocument(exp.Name)
    print('scritti scatola.FCStd, scatola_base.step, scatola_coperchio.step, scatola.step')

    if GUI:
        import FreeCADGui as Gui
        App.setActiveDocument(doc.Name)
        view = Gui.getDocument(doc.Name).activeView()
        view.viewIsometric()
        view.fitAll()
        if os.environ.get('SCS_CHIUDI_FREECAD'):          # usato solo per i test automatici
            Gui.getMainWindow().close()
    else:
        App.closeDocument(doc.Name)
    if not ok:
        print('** CI SONO ERRORI: controlla i messaggi sopra **')
    return 0 if ok else 1


# dentro FreeCAD (macro o file aperto da riga di comando) __name__ non e' sempre '__main__'
if __name__ == '__main__' or GUI:
    rc = main()
    if not GUI:
        sys.exit(rc)
