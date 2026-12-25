"""Names, towns and company numbers in one comparable form."""
import re
from functools import lru_cache

from anyascii import anyascii

# company forms, written the way they look after dots are removed. Used to split "core name" from "form".
FORMS = {}
for kind, words in {
    'ltd': 'gmbh ggmbh mbh gesmbh sro spolsro srl srls sarl sprl bvba bv ltd limited lda doo dooel ood eood uab sia ou oue kft spzoo sl slu slne'
           ' aps llc mchj epe ike eirl eurl unipessoal gesellschaftmitbeschrankterhaftung spolkazograniczonaodpowiedzialnoscia'
           ' sociedadlimitada sociedadlimitadaunipersonal societacooperativa shpk teo ug',
    'plc': 'ag sa spa nv ab oyj plc as asa dd ad ead zrt nyrt se sau sas sasu akciovaspolecnost aktiengesellschaft aktiebolag'
           ' spolkaakcyjna sociedadanonima societeanonyme ae aebe anonimietaireia inc corp a/s',
    'oy': 'oy', 'partner': 'kg ohg gbr kgaa ks kda vof snc sas scs spj spk cv partgmbb mbb partg partnerschaft oe ee spolkajawna'
                           ' spolkakomandytowa scp sc bt kkt partmbb cokg coohg',
    'other': 'ev eg egmbh scrl scop scarl coop cooperative vzw asbl sp stiftung fundacion aisbl'}.items():
    for w in words.split():
        FORMS.setdefault(w, kind)
LONG = [(re.compile(p), r) for p, r in [
    (r'\bspolka z ograniczona odpowiedzialnoscia\b', 'spzoo'), (r'\bspolka akcyjna\b', 'sa'), (r'\bspolka jawna\b', 'spj'),
    (r'\bspolka komandytowa\b', 'spk'), (r'\bsp(olka)? z ?o ?o\b', 'spzoo'), (r'\bsp(olka)? k(omandytowa)?\b', 'spk'), (r'\bsp(olka)? j\b', 'spj'),
    (r'\bsh ?p ?k\b', 'shpk'), (r'\bspol s ?r ?o\b', 'sro'), (r'\bs r o\b', 'sro'),
    (r'\bsociedad anonima unipersonal\b', 'sau'), (r'\bsociedad anonima\b', 'sa'), (r'\bsociedad limitada( unipersonal)?\b', 'sl'),
    (r'\bs a u\b', 'sau'), (r'\bs l u\b', 'slu'), (r'\bs a\b', 'sa'), (r'\bs l\b', 'sl'), (r'\ba s\b', 'as'), (r'\bd o o\b', 'doo'),
    (r'\bd d\b', 'dd'), (r'\bs p a\b', 'spa'), (r'\bs r l\b', 'srl'), (r'\bb v\b', 'bv'), (r'\bn v\b', 'nv'), (r'\bz s\b', 'zs'),
    (r'\bsocieta per azioni\b', 'spa'), (r'\bsocieta a responsabilita limitata\b', 'srl'), (r'\bsocieta cooperativa( sociale)?\b', 'coop'),
    (r'\bgesellschaft mit beschrankter haftung\b', 'gmbh'), (r'\bgesellschaft m ?b ?h\b', 'gmbh'), (r'\bges ?m ?b ?h\b', 'gmbh'),
    (r'\baktiengesellschaft\b', 'ag'), (r'\baktiebolag(et)?\b', 'ab'), (r'\bosakeyhtio\b', 'oy'), (r'\banonimi etaireia\b', 'ae'),
    (r'\bakciova spolecnost\b', 'as'), (r'\buzdaroji akcine bendrove\b', 'uab'), (r'\bsabiedriba ar ierobezotu atbildibu\b', 'sia'),
    (r'\bkorlatolt felelossegu tarsasag\b', 'kft'), (r'\bzartkoruen mukodo reszvenytarsasag\b', 'zrt'),
    (r'\bnyilvanosan mukodo reszvenytarsasag\b', 'nyrt'), (r'\bsocieta?te? a responsabilite limitee\b', 'sarl'),
    (r'\bsociete par actions simplifiee\b', 'sas'), (r'\bsociete anonyme\b', 'sa'), (r'\bco kg\b', 'cokg'), (r'\bdruzba z omejeno odgovornostjo\b', 'doo'),
    (r'\bdrustvo s ogranicenom odgovornoscu\b', 'doo'), (r'\ba e\b', 'ae'), (r'\bi m b h\b', 'imbh')]]
# "A, represented by B" means A bought it. "B on behalf of A" means A bought it too.
CUT_AFTER = re.compile(r'\b(vertreten d|vertr d|vert d|v d d|represented by|acting through|acting by|represente|rappresentat|reprezentow'
                       r'|reprezentat|zastoupen|zastupen|handelnd durch|dzialajac|a l attention|attn|z hd|z h|c o |contact |att )')
KEEP_AFTER = re.compile(r'\b(on behalf of|im auftrag|im namen|namens|pour le compte|au nom|w imieniu|na rzecz|i a|in nome e per conto)'
                        r'\b( (der|des|die|von|de|du|la|le|the|van|het|di|del|della))*')
PERSON = re.compile(r'\s*[:,(–—-]\s*(M\.|Mme|Mr\.?|Mrs\.?|Ms\.?|Monsieur|Madame|Herrn?|Frau|Dott\.?|Sig\.?|Pan[ií]?)\s+[^\W\d_].*$')
DOTS = re.compile(r'\b(?:[a-z]\.\s?){2,}')
SMALL = {'and', 'und', 'et', 'i', 'y', 'e', 'a', 'de', 'la', 'le', 'les', 'des', 'du', 'der', 'die', 'das', 'of', 'the', 'co', 'in', 'w', 'm'}


def flat(x):
    """Any script to plain lower-case Latin letters and digits."""
    x = anyascii((x or '').replace('ß', 'ss').replace('&', ' and ')).lower()
    x = DOTS.sub(lambda m: m.group().replace('.', '').replace(' ', '') + ' ', x)
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', x).split())


@lru_cache(1 << 16)
def split_name(name):
    """-> (core words, form kind or ''). The core keeps its order, without the company form and small words."""
    x = flat(PERSON.sub('', name))
    m = CUT_AFTER.search(x)
    if m and m.start() > 5:
        x = x[:m.start()]
    m = KEEP_AFTER.search(x)
    if m and len(x) - m.end() > 5:
        x = x[m.end():]
    for p, r in LONG:
        x = p.sub(r, x)
    words = x.split()
    form = next((FORMS[w] for w in reversed(words) if w in FORMS), '')
    core = [w for i, w in enumerate(words) if w not in SMALL and not (w in FORMS and i)]
    return ' '.join(core or words), form


@lru_cache(1 << 16)
def town(x):
    x = re.sub(r'\b(gr|obec|miasto|comune di|cedex|kommune|municipality of)\b|\d+', ' ', flat(x))
    return x.strip()[:40]


PREFIX = re.compile(r'^(?:VAT|NIP|REGON|KRS|ICO|CIF|NIF|CUI|SIRET|SIREN|AFM|UID|OIB|EIK|CVR|KVK|ORGNR)+')


def number(x, country):
    """Company number as bare characters, or '' when it cannot be one (words, zeros, too short or long)."""
    if not x:
        return ''
    x = PREFIX.sub('', re.sub(r'[^A-Z0-9]', '', anyascii(x).upper()) if country != 'BE' else
               re.sub(r'[^A-Z0-9]', '', anyascii(x.split('_')[0]).upper()))
    if country == 'ES':
        m = re.search(r'[A-Z]\d{7}[A-Z0-9]|\d{8}[A-Z]', x)
        return m.group() if m else ''
    d = re.sub(r'\D', '', x)
    letters = len(x) - len(d)
    if letters > 6 and len(d) < 8 or len(d) < 5 or len(d) > 14 or len(set(d)) < 3:
        return ''
    if country == 'FR' and len(d) == 14 or country == 'FR' and len(d) == 11 and x.startswith('FR'):
        d = d[:9] if len(d) == 14 else d[2:]  # SIRET and VAT number both contain the 9-digit SIREN
    if country == 'BE':
        d = d.lstrip('0')
    if country == 'CZ':
        d = d.zfill(8)
    return d
