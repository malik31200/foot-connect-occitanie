"""Diagramme de cas d'utilisation (V2) : génère un fichier HTML contenant le SVG.
Usage : python3 cas-utilisation.py sortie.html
"""
import html
import sys

W, H = 1760, 1520
C = {'compte': '#FFE8EC', 'sport': '#E5F4E4', 'social': '#E7F1FB', 'admin': '#FFF6D6'}
S = {'compte': '#E4002B', 'sport': '#22A05A', 'social': '#3B6EA8', 'admin': '#C9A100'}
L, R = 640, 1110          # centres des colonnes de cas d'utilisation

visiteur = [("S'inscrire (CGU ; 15 ans ou accord parental : V1)", 'compte', 120),
            ('Se connecter', 'compte', 186),
            ('Réinitialiser son mot de passe oublié', 'compte', 252)]
utilisateur = [('Vérifier son email (V1)', 'compte', 350),
               ('Changer son mot de passe (V1)', 'compte', 410),
               ('Recevoir des notifications (V1)', 'social', 470),
               ('Se déconnecter', 'compte', 530),
               ('Modifier son profil', 'compte', 590),
               ('Supprimer son compte (médias sur R2 : V1)', 'compte', 650),
               ('Consulter les matchs à venir et terminés', 'sport', 710),
               ('Consulter le classement et le calendrier', 'sport', 770),
               ("Publier des photos ou une vidéo d'un match", 'social', 830),
               ('Liker, commenter, partager', 'social', 960),
               ('Suivre un utilisateur', 'social', 1020),
               ('Envoyer un message privé', 'social', 1080),
               ('Rechercher', 'social', 1140),
               ('Signaler (droit à l\'image : V1) et bloquer', 'social', 1200)]
inclus = ('Indiquer le match (liste ou saisie manuelle)', 'social', 895)
admin = [('Se connecter au back-office', 'admin', 870),
         ('Gérer clubs, équipes et matchs', 'admin', 925),
         ('Importer les calendriers FFF', 'admin', 980),
         ('Saisir ou corriger un score', 'admin', 1035),
         ('Modérer (priorité aux mineurs : V1)', 'admin', 1150),
         ('Bannir ou supprimer un compte', 'admin', 1205),
         ('Consulter les statistiques', 'admin', 1260)]
recalcul = ('Recalculer le classement', 'admin', 1095)

out = []


def t(x, y, s, size=15, anchor='middle', w='normal', fill='#1A1614'):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{w}" '
               f'fill="{fill}" font-family="Arial, sans-serif">{html.escape(s)}</text>')


def line(x1, y1, x2, y2, dash=False, col='#5C564F', arrow=False):
    d = ' stroke-dasharray="6,5"' if dash else ''
    m = ' marker-end="url(#arr)"' if arrow else ''
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="1.4"{d}{m}/>')


def actor(x, y, name):
    out.append(f'<circle cx="{x}" cy="{y-48}" r="14" fill="#fff" stroke="#1A1614" stroke-width="2"/>')
    for a in [(x, y-34, x, y), (x-24, y-22, x+24, y-22), (x, y, x-18, y+30), (x, y, x+18, y+30)]:
        out.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{a[2]}" y2="{a[3]}" stroke="#1A1614" stroke-width="2"/>')
    for i, part in enumerate(name.split('\n')):
        t(x, y + 52 + i * 18, part, 15, 'middle', 'bold')


def ell(cx, cy, label, cat):
    out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="200" ry="25" fill="{C[cat]}" stroke="{S[cat]}" stroke-width="1.5"/>')
    t(cx, cy + 5, label, 14)


out.append(f'<rect x="390" y="60" width="980" height="1250" rx="10" fill="#FAFAF8" stroke="#5C564F" stroke-width="2"/>')
t(880, 92, 'Système : Foot Connect Occitanie (application mobile et back-office)', 18, 'middle', 'bold')

VIS, USR, ADM = (170, 230), (170, 790), (1600, 1090)
actor(*VIS, 'Visiteur\n(sans compte)')
actor(*USR, 'Utilisateur connecté\n(parent, joueur, coach,\nsupporter…)')
actor(*ADM, 'Administrateur')

for _, _, y in visiteur:
    line(VIS[0] + 30, VIS[1] - 22, L - 200, y)
for _, _, y in utilisateur:
    line(USR[0] + 30, USR[1] - 22, L - 200, y)
for _, _, y in admin:
    line(ADM[0] - 30, ADM[1] - 22, R + 200, y)

# «include»
line(L, 855, L, 870, True, '#3B6EA8', True)
t(L + 62, 866, '«include» (obligatoire en V1)', 12, 'start', 'normal', '#3B6EA8')
line(R, 1060, R, 1070, True, '#C9A100', True)
t(R + 62, 1068, '«include»', 12, 'start', 'normal', '#8A6D00')

# systèmes externes
EXT = [('Resend', '(emails)', 1600, 200), ('Cloudflare R2', '(photos, vidéos)', 1600, 700), ('Expo Push (V1)', '(notifications)', 1600, 440)]
for n, sub, x, y in EXT:
    out.append(f'<rect x="{x-95}" y="{y-30}" width="190" height="60" rx="4" fill="#E7F1FB" stroke="#3B6EA8" stroke-width="1.5"/>')
    t(x, y - 10, '«système externe»', 11, 'middle', 'normal', '#3B6EA8')
    t(x, y + 7, n, 14, 'middle', 'bold')
    t(x, y + 23, sub, 12)
line(L + 200, 252, 1505, 205, True, '#3B6EA8')
line(L + 200, 350, 1505, 195, True, '#3B6EA8')
line(L + 200, 830, 1505, 710, True, '#3B6EA8')
line(L + 200, 650, 1505, 695, True, '#3B6EA8')
line(L + 200, 470, 1505, 440, True, '#3B6EA8')

for lab, cat, y in visiteur + utilisateur + [inclus]:
    ell(L, y, lab, cat)
for lab, cat, y in admin + [recalcul]:
    ell(R, y, lab, cat)

lx, ly = 410, 1360
for i, (k, n) in enumerate([('compte', 'Compte'), ('sport', 'Suivi sportif'), ('social', 'Réseau social'), ('admin', 'Administration')]):
    x = lx + i * 230
    out.append(f'<ellipse cx="{x+20}" cy="{ly}" rx="18" ry="9" fill="{C[k]}" stroke="{S[k]}"/>')
    t(x + 46, ly + 5, n, 13, 'start')
t(410, ly + 36, '(V1) = prévu pendant la période Portfolio. Le rôle sportif (coach, joueur…) ne donne aucun droit supplémentaire.', 13, 'start', 'normal', '#5C564F')
t(410, ly + 60, 'Traits pleins : acteur ↔ cas d\'utilisation. Pointillés bleus : cas d\'utilisation ↔ système externe. «include» : étape toujours incluse.', 13, 'start', 'normal', '#5C564F')

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
       '<path d="M0,0 L10,5 L0,10 z" fill="#5C564F"/></marker></defs>'
       f'<rect width="100%" height="100%" fill="#fff"/>{"".join(out)}</svg>')
open(sys.argv[1], 'w').write(f'<!doctype html><html><body style="margin:0">{svg}</body></html>')
