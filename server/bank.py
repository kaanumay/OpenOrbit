"""Uridium Bank (roadmap stage 5; single-player adaptation, data/bank.json): every uridium earned in the game is mirrored into the bank
(up to the maximum; in the save UridiumBankInfoCommand.maxValue is 34,500, and currentValue goes 0 -> 2,150 -> 4,300 as you play). In the
real game the bank is opened with real money (UridiumBankClaimCommand payment link); here it is bought with the euro jackpot from bonus
boxes (pilot.jackpot, world.jackpot_drop; user request 2026-11-14): a full bank costs euro_price, a partial one its share, once at least
min_value uridium has accumulated. No payment link is sent.

  on login and when the accumulation changes   UridiumBankInfoCommand {maxValue, currentValue, price (credit amount), secondsLeft -1}
  UridiumBankClaimRequest                      if credits suffice the accumulation turns into uridium and the bank empties
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
B = json.load(open(os.path.join(HERE, 'data', 'bank.json'), encoding='utf8'))
SKIP = ('uridium_bank', 'sell')                 # earnings that do not count towards the bank (the bank itself, selling)


def value(p):
    return int(p.d.get('bank', 0))


def accrue(p, n, reason=None):
    """Earned uridium (profile.gain) -> the same amount into the bank (up to the maximum). The caller does not hold the lock."""
    if n <= 0 or (reason and str(reason).startswith(SKIP)):
        return
    with p.lock:
        p.d['bank'] = min(B['maximum'], value(p) + n)
        p.dirty = True


def price(p):
    """Euro (the bonus-box jackpot, pilot.jackpot; user request 2026-11-14): a full bank costs euro_price (10 €), a partial one its share,
    in whole cents."""
    return round(value(p) * B['euro_price'] / float(B['maximum']), 2)


def euro(x):
    return ('%d' % x if abs(x - round(x)) < 0.005 else '%.2f' % x) + ' €'


def jackpot(p):
    return round(float(p.d['pilot'].get('jackpot') or 0), 2)


def info_cmd(p):
    return ('UridiumBankInfoCommand', dict(maxValue=B['maximum'], textKey='', secondsLeft=-1,
                                           price=euro(price(p)) if value(p) >= B['min_value'] else '', imgKey='', currentValue=value(p)))


def claim(p, money_msgs=None, log=print, lang=''):
    v, cost = value(p), price(p)
    if v < B['min_value'] or jackpot(p) + 1e-9 < cost:
        log('   Uridium Bank: could not claim (accumulated %d, jackpot %.2f / %.2f EUR)' % (v, jackpot(p), cost))
        if v < B['min_value']:
            return [info_cmd(p)]
        import galaxy_gates as GG                # on-screen plain text (lazy: galaxy_gates imports the profile side)
        import texts as TX                       # in the client's language (2026-12-06)
        return [GG.screen(TX.say(TX.NO_EURO, lang, have=euro(jackpot(p)), cost=euro(cost))), info_cmd(p)]
    p.gain(uridium=v, reason='title_uridium_bank')
    with p.lock:
        p.d['pilot']['jackpot'] = round(jackpot(p) - cost, 2)
        p.d['bank'] = 0
        p.dirty = True
    p.save()                                     # the plugin re-reads pilot.jackpot from the file for the User window (JackpotRow)
    log('   Uridium Bank: %d U claimed (%.2f EUR, %.2f left)' % (v, cost, jackpot(p)))
    return (money_msgs() if money_msgs else []) + [info_cmd(p)]
