"""The quest texts this build wrote in Russian (Dark Dominion's 86 quests from level 20: "Задание для пилотов от N уровня." and a line per
condition; Dark Age's 18 clean-up quests "Зачистка: <map>") in the panel's other languages (user request 2026-12-06: "проверь если все
переведено на др языки с русского"). Every line is matched against the patterns below and rebuilt in en, tr, de, es, fr, pl, pt with its
numbers and names kept; a text with a line no pattern knows gets no translation (the plugin then shows it as written). The panel writes the
translations into quest_texts.json ("i18n"), the plugin's QuestTexts.cs picks the client's language."""
import re

LANGS = ('en', 'tr', 'de', 'es', 'fr', 'pl', 'pt')

# ores and resources as the game names them in each language (the Russian names the converter wrote)
ORE = {
    'Прометий': dict(en='Prometium', tr='Prometium', de='Prometium', es='Prometio', fr='Prométium', pl='Prometium', pt='Prométio'),
    'Эндуриум': dict(en='Endurium', tr='Endurium', de='Endurium', es='Endurio', fr='Endurium', pl='Endurium', pt='Endúrio'),
    'Тербий': dict(en='Terbium', tr='Terbium', de='Terbium', es='Terbio', fr='Terbium', pl='Terb', pt='Térbio'),
    'Прометид': dict(en='Prometid', tr='Prometid', de='Prometid', es='Prometid', fr='Prométide', pl='Prometid', pt='Prometid'),
    'Дураниум': dict(en='Duranium', tr='Duranium', de='Duranium', es='Duranio', fr='Duranium', pl='Duranium', pt='Durânio'),
    'Промериум': dict(en='Promerium', tr='Promerium', de='Promerium', es='Promerio', fr='Promérium', pl='Promerium', pt='Promério'),
    'Ксеномит': dict(en='Xenomit', tr='Xenomit', de='Xenomit', es='Xenomit', fr='Xénomit', pl='Xenomit', pt='Xenomit'),
    'Сепром': dict(en='Seprom', tr='Seprom', de='Seprom', es='Seprom', fr='Seprom', pl='Seprom', pt='Seprom'),
    'Палладий': dict(en='Palladium', tr='Palladium', de='Palladium', es='Paladio', fr='Palladium', pl='Pallad', pt='Paládio'),
    'Осмий': dict(en='Osmium', tr='Osmiyum', de='Osmium', es='Osmio', fr='Osmium', pl='Osm', pt='Ósmio'),
}


def T(**k):
    return k


# (Russian line, the line in each language: {0} {1} … are the pattern's groups; 'ore' marks the group holding a resource name)
LINES = [
    (r'Задание для пилотов от (\d+) ?уровня\.', T(
        en='Quest for pilots from level {0}.', tr='{0}. seviyeden itibaren pilotlar için görev.', de='Auftrag für Piloten ab Stufe {0}.',
        es='Misión para pilotos desde el nivel {0}.', fr='Mission pour les pilotes dès le niveau {0}.', pl='Zadanie dla pilotów od poziomu {0}.',
        pt='Missão para pilotos a partir do nível {0}.'), ()),
    (r'• Собрать бонусные ящики: (.+)', T(
        en='• Collect bonus boxes: {0}', tr='• Bonus kutusu topla: {0}', de='• Bonusboxen sammeln: {0}', es='• Recoger cajas de bonificación: {0}',
        fr='• Ramasser des boîtes bonus : {0}', pl='• Zbierz bonusowe skrzynki: {0}', pt='• Coletar caixas de bônus: {0}'), ()),
    (r'• Собрать грузовые ящики: (.+)', T(
        en='• Collect cargo boxes: {0}', tr='• Kargo kutusu topla: {0}', de='• Frachtkisten sammeln: {0}', es='• Recoger cajas de carga: {0}',
        fr='• Ramasser des cargaisons : {0}', pl='• Zbierz skrzynie z ładunkiem: {0}', pt='• Coletar caixas de carga: {0}'), ()),
    (r'• Собрать (.+) из грузовых ящиков: (.+)', T(
        en='• Collect {0} from cargo boxes: {1}', tr='• Kargo kutularından {0} topla: {1}', de='• {0} aus Frachtkisten sammeln: {1}',
        es='• Recoger {0} de cajas de carga: {1}', fr='• Récupérer du {0} dans les cargaisons : {1}', pl='• Zbierz {0} ze skrzyń z ładunkiem: {1}',
        pt='• Coletar {0} de caixas de carga: {1}'), (0,)),
    (r'• Собрать (.+): (.+)', T(
        en='• Collect {0}: {1}', tr='• {0} topla: {1}', de='• {0} sammeln: {1}', es='• Recoger {0}: {1}', fr='• Récolter du {0} : {1}',
        pl='• Zbierz {0}: {1}', pt='• Coletar {0}: {1}'), (0,)),
    (r'• Продать (.+): (.+)', T(
        en='• Sell {0}: {1}', tr='• {0} sat: {1}', de='• {0} verkaufen: {1}', es='• Vender {0}: {1}', fr='• Vendre du {0} : {1}', pl='• Sprzedaj {0}: {1}',
        pt='• Vender {0}: {1}'), (0,)),
    (r'• Пролететь в зоне радиации: (.+)', T(
        en='• Fly in the radiation zone: {0}', tr='• Radyasyon bölgesinde uç: {0}', de='• In der Strahlungszone fliegen: {0}',
        es='• Volar en la zona de radiación: {0}', fr='• Voler dans la zone de radiation : {0}', pl='• Leć w strefie promieniowania: {0}',
        pt='• Voar na zona de radiação: {0}'), ()),
    (r'• Не погибнуть', T(
        en='• Do not die', tr='• Ölme', de='• Nicht sterben', es='• No morir', fr='• Ne pas mourir', pl='• Nie zgiń', pt='• Não morrer'), ()),
    (r'• Не использовать ракеты', T(
        en='• Do not use rockets', tr='• Roket kullanma', de='• Keine Raketen benutzen', es='• No usar cohetes', fr='• Ne pas utiliser de roquettes',
        pl='• Nie używaj rakiet', pt='• Não usar foguetes'), ()),
    (r'• Выстрелить (.+): (.+)', T(
        en='• Fire {0}: {1}', tr='• {0} ateşle: {1}', de='• {0} abfeuern: {1}', es='• Disparar {0}: {1}', fr='• Tirer des {0} : {1}', pl='• Wystrzel {0}: {1}',
        pt='• Disparar {0}: {1}'), ()),
    (r'• Пройти (.+): (.+)', T(
        en='• Complete {0}: {1}', tr='• {0} tamamla: {1}', de='• {0} abschließen: {1}', es='• Completar {0}: {1}', fr='• Terminer {0} : {1}',
        pl='• Ukończ {0}: {1}', pt='• Concluir {0}: {1}'), ()),
    (r'• Посетить карту (\S+?) ?в точке (.+)', T(
        en='• Visit map {0} at {1}', tr='• {0} haritasında {1} noktasını ziyaret et', de='• Karte {0} bei {1} besuchen', es='• Visitar el mapa {0} en {1}',
        fr='• Visiter la carte {0} au point {1}', pl='• Odwiedź mapę {0} w punkcie {1}', pt='• Visitar o mapa {0} no ponto {1}'), ()),
    (r'• Нанести урон пришельцам: (.+)', T(
        en='• Deal damage to aliens: {0}', tr='• Uzaylılara hasar ver: {0}', de='• Aliens Schaden zufügen: {0}', es='• Hacer daño a alienígenas: {0}',
        fr='• Infliger des dégâts aux aliens : {0}', pl='• Zadaj obrażenia obcym: {0}', pt='• Causar dano a alienígenas: {0}'), ()),
    (r'• Нанести урон (.+): (.+)', T(
        en='• Deal damage to {0}: {1}', tr='• {0} hedefine hasar ver: {1}', de='• {0} Schaden zufügen: {1}', es='• Hacer daño a {0}: {1}',
        fr='• Infliger des dégâts à {0} : {1}', pl='• Zadaj obrażenia: {0}: {1}', pt='• Causar dano a {0}: {1}'), ()),
    (r'• Уничтожить (.+): (.+)', T(
        en='• Destroy {0}: {1}', tr='• {0} yok et: {1}', de='• {0} zerstören: {1}', es='• Destruir {0}: {1}', fr='• Détruire {0} : {1}', pl='• Zniszcz {0}: {1}',
        pt='• Destruir {0}: {1}'), ()),
    (r'• Выполнить за (\d+) ?мин', T(
        en='• Complete within {0} min', tr='• {0} dk içinde tamamla', de='• Innerhalb von {0} Min abschließen', es='• Completar en {0} min',
        fr='• Terminer en {0} min', pl='• Ukończ w {0} min', pt='• Concluir em {0} min'), ()),
    (r'Зачистка: (.+)', T(
        en='Clean-up: {0}', tr='Temizlik: {0}', de='Säuberung: {0}', es='Limpieza: {0}', fr='Nettoyage : {0}', pl='Oczyszczanie: {0}', pt='Limpeza: {0}'), ()),
]
LINES = [(re.compile('^' + ru + '$'), t, ores) for ru, t, ores in LINES]
CYR = re.compile('[А-Яа-яЁё]')
ON_MAP = re.compile(r'^(.*?) ?\((своя )?карта (.+)\)$')         # any condition "… (карта 1-7)" / "(своя карта X-1)": on that map only
MAP = dict(en='map', tr='harita', de='Karte', es='mapa', fr='carte', pl='mapa', pt='mapa')
MAP_OWN = dict(en="your company's map", tr='şirketinin haritası', de='Karte deiner Firma', es='mapa de tu empresa', fr='carte de ton entreprise',
               pl='mapa twojej firmy', pt='mapa da sua empresa')


def line(text, lang):
    """One line in the language -> the line, or None when no pattern knows it."""
    if not CYR.search(text):
        return text                                # numbers, names, an English line: as it is
    s = text.strip()
    m = ON_MAP.match(s)
    if m:
        head = line(m.group(1), lang)
        return None if head is None else '%s (%s %s)' % (head, (MAP_OWN if m.group(2) else MAP)[lang], m.group(3))
    for rx, t, ores in LINES:
        m = rx.match(s)
        if m:
            g = list(m.groups())
            for i in ores:
                g[i] = (ORE.get(g[i].strip()) or {}).get(lang) or g[i]
            return t[lang].format(*g)
    return None


def translate(text, lang):
    """A whole title or description in the language, or None when one of its lines is unknown (or it has no Russian at all)."""
    if not text or not CYR.search(text):
        return None
    out = []
    for l in str(text).split('\n'):
        t = line(l, lang)
        if t is None:
            return None
        out.append(t)
    return '\n'.join(out)


def i18n(title, description):
    """{lang: {title?, description?}} for the languages a quest's Russian texts translate into; {} when nothing to translate."""
    out = {}
    for lang in LANGS:
        m = {}
        for k, v in (('title', title), ('description', description)):
            t = translate(v, lang)
            if t is not None:
                m[k] = t
        if m:
            out[lang] = m
    return out
