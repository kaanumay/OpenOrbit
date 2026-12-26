"""Bots open every booty box of the player's table (bot/loot.open_box): also rows with an amount range [min, max] (silver, Laurel and Lucent
boxes), which stopped the bot's tick with a TypeError. The amount is drawn in the range, the box's value counts its middle.
No real save (temporary folder). Usage: python -I test_bot_boxes.py
"""
import os, random, sys, tempfile

os.environ.setdefault('OO_SAVE_DIR', tempfile.mkdtemp())
os.environ.setdefault('OO_LOG_DIR', tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import loot as LOOT                        # noqa: E402
from bot import loot as LT                 # noqa: E402
from bot import personality as PS          # noqa: E402
from bot.state import Bot                  # noqa: E402


def main():
    ranges = 0
    for kind, box in LOOT.BOXES.items():
        assert LT.box_value(kind) >= 0, kind
        limits = {}
        for loot, n, _ in box.get('reward') or []:
            if loot != LOOT.PACKAGE and isinstance(n, list):
                limits.setdefault(loot, []).append(n)
        for i in range(60):
            b = Bot(dict(no=1, name='box', company=1, personality=PS.generate_personality(random.Random(4), 'grinder')))
            LT.stock(b)[LT.key_item(kind)] = 1
            for loot, n in LT.open_box(b, kind, random.Random(i)):
                assert not isinstance(n, list), (kind, loot, n)
                if loot in limits:
                    ranges += 1
                    assert any(lo <= n <= hi for lo, hi in limits[loot]) or any(r[0] == loot and r[1] == n for r in box['reward']), (kind, loot, n)
    assert ranges > 20, ranges
    print('OK: bot boxes (%d kinds, %d amounts from a range)' % (len(LOOT.BOXES), ranges))


if __name__ == '__main__':
    main()
