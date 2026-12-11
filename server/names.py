"""The pilot name rule, the same everywhere: the in-game rename (game.rename), a new save in the panel (panel/saves.py), the profile
editor (panel/save_editor.py op_pilot) and the profile tool (panel/profile_tool.py new). Before, there were three rules: the panel allowed only
letters, digits, spaces and - _ . [ ] ( ), the game forbade spaces and "--". So a name made in one place was refused in the other (player
reports 2026-12-11: "-=[ ]=-" refused in the panel, "=---FRIGAM==--" refused in the game).

Allowed: 3-20 printable characters, without < > @ + ' " & % ; / \\ ? | (the client's change_pilotname_error_signs_illegal list;
| is also the old text protocol's separator, multiplayer.py)."""

MIN, MAX = 3, 20
ILLEGAL = set('<>@+\'"&%;/\\?|')
SHOWN = '< > @ + \' " & % ; / \\ ? |'       # for messages


def problem(name):
    """None if the name may be used, otherwise 'length' or 'illegal' (the name as given: strip it first)."""
    if not MIN <= len(name) <= MAX:
        return 'length'
    if set(name) & ILLEGAL or not name.isprintable():
        return 'illegal'
    return None
