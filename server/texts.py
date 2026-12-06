"""This build's own on-screen messages in the panel's eight languages (user request 2026-12-06: "проверь если все переведено на др языки с
русского"): the euro jackpot, the Hermes Gate (a gate the client has no texts for) and the Dreadfyre box. pick(table, lang) gives the
client's language (World.client_lang(): the chat login's language, cut to two letters), English when the table lacks it. The other new
messages keep their tables next to their code (combat_items.CPU_TEXT, dd_events.TEXT, data/reactors.json, world.TARGET_TEXT / VACUUM_TEXT,
buff_panel.TEXT), all in the same eight languages."""
LANGS = ('en', 'ru', 'tr', 'de', 'es', 'fr', 'pl', 'pt')


def code(lang):
    return str(lang or '')[:2].lower()


def pick(table, lang):
    return table.get(code(lang)) or table['en']


def say(table, lang, **kw):
    s = pick(table, lang)
    try:
        return s.format(**kw)
    except (KeyError, IndexError, ValueError):
        return table['en'].format(**kw)


def lang_of(world):
    """The client's language of a world (game.py sets World.client_lang); '' without one."""
    f = getattr(world, 'client_lang', None)
    try:
        return code(f() if f else '')
    except Exception:
        return ''


NO_EURO = {
    'en': 'Not enough euro: {have} of {cost}. Euro comes from bonus boxes.',
    'ru': 'Недостаточно евро: {have} из {cost}. Евро выпадает из бонус-боксов.',
    'tr': 'Yeterli euro yok: {have} / {cost}. Euro bonus kutularından gelir.',
    'de': 'Nicht genug Euro: {have} von {cost}. Euro gibt es aus Bonusboxen.',
    'es': 'No tienes suficientes euros: {have} de {cost}. Los euros salen de las cajas de bonificación.',
    'fr': 'Pas assez d’euros : {have} sur {cost}. Les euros viennent des boîtes bonus.',
    'pl': 'Za mało euro: {have} z {cost}. Euro wypada z bonusowych skrzynek.',
    'pt': 'Euros insuficientes: {have} de {cost}. O euro vem das caixas de bônus.',
}
GATE_DONE = {
    'en': '{name} completed!', 'ru': '{name}: врата пройдены!', 'tr': '{name} tamamlandı!', 'de': '{name} abgeschlossen!',
    'es': '¡{name} completada!', 'fr': '{name} terminé !', 'pl': '{name} ukończona!', 'pt': '{name} concluído!',
}
GATE_LIVES = {
    'en': '{name}: {n} lives left', 'ru': '{name}: осталось жизней — {n}', 'tr': '{name}: {n} can kaldı', 'de': '{name}: noch {n} Leben',
    'es': '{name}: quedan {n} vidas', 'fr': '{name} : {n} vies restantes', 'pl': '{name}: pozostało żyć: {n}', 'pt': '{name}: restam {n} vidas',
}
GATE_LOST = {
    'en': '{name}: the gate is lost', 'ru': '{name}: врата потеряны', 'tr': '{name}: kapı kaybedildi', 'de': '{name}: das Tor ist verloren',
    'es': '{name}: la puerta se ha perdido', 'fr': '{name} : le portail est perdu', 'pl': '{name}: brama przepadła', 'pt': '{name}: o portal foi perdido',
}
DREADFYRE = {
    'speed': {'en': 'Speed boost!', 'ru': 'Ускорение!', 'tr': 'Hız artışı!', 'de': 'Tempo-Schub!', 'es': '¡Aceleración!', 'fr': 'Accélération !',
              'pl': 'Przyspieszenie!', 'pt': 'Aceleração!'},
    'shield': {'en': 'Shield boost!', 'ru': 'Щит усилен!', 'tr': 'Kalkan güçlendi!', 'de': 'Schild verstärkt!', 'es': '¡Escudo reforzado!',
               'fr': 'Bouclier renforcé !', 'pl': 'Tarcza wzmocniona!', 'pt': 'Escudo reforçado!'},
    'hp': {'en': 'Hull boost!', 'ru': 'Корпус усилен!', 'tr': 'Gövde güçlendi!', 'de': 'Hülle verstärkt!', 'es': '¡Casco reforzado!',
           'fr': 'Coque renforcée !', 'pl': 'Kadłub wzmocniony!', 'pt': 'Casco reforçado!'},
    'repair': {'en': 'Repaired!', 'ru': 'Отремонтировано!', 'tr': 'Onarıldı!', 'de': 'Repariert!', 'es': '¡Reparado!', 'fr': 'Réparé !',
               'pl': 'Naprawiono!', 'pt': 'Reparado!'},
    'box': {'en': 'Dreadfyre Box: {text}', 'ru': 'Ящик Dreadfyre: {text}', 'tr': 'Dreadfyre Kutusu: {text}', 'de': 'Dreadfyre-Box: {text}',
            'es': 'Caja de Dreadfyre: {text}', 'fr': 'Boîte de Dreadfyre : {text}', 'pl': 'Skrzynia Dreadfyre: {text}', 'pt': 'Caixa de Dreadfyre: {text}'},
}
