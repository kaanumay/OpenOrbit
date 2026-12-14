"""R-Zone standby (refraction_zone.py): the answers are byte for byte the real server's (record 20261025_152841_gercek: Queueing raw
"W7qUonbs"); cancel / confirm / leave go back to Registration; the login bundle carries the Registration state again (no longer "dead");
the menu item stays hidden as in every real record. Usage: python -I test_refraction_zone.py"""
import base64, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_events as T             # noqa: E402
import protocol as P                      # noqa: E402
import refraction_zone as RZ              # noqa: E402
import local_only                         # noqa: E402
import player_profile as PP               # noqa: E402


def main():
    pr = T.new_profile('rz', level=20, map_id=5)
    rz = RZ.RefractionZone(pr, None)
    q = rz.handle('RzoneSignUpRequest', {})
    # the record is 1.1.117's wire (W7qUonbs); 1.1.119 changed the ids: the same message with the same fields under the old table
    new = P.decode_message(P.encode_message(*q[0]))
    assert rz.queued and not new[4], new
    if not local_only.missing('server/data/protocols/1.1.117/protocol_read.json'):     # the old table is generated, git-ignored
        keep = P._SPEC
        P._SPEC = P.Spec(os.path.join(os.path.dirname(P.SPEC_PATH), 'protocols', '1.1.117', 'protocol_read.json'))
        try:
            old = P.decode_message(base64.b64decode('W7qUonbs'))
        finally:
            P._SPEC = keep
        assert new[1:3] == old[1:3] and not old[4], (new, old)
    for req in ('RzoneCancelSignUpRequest', 'RzoneCancelRequest', 'RzoneConfirmRequest', 'RzoneLeaveMapRequest'):
        r = rz.handle(req, {})
        assert r[0][1]['statusType']['_'] == 'RzoneRegistrationStatusModule' and not rz.queued, req
    batch = T.game.TEMPLATE.batch('entry', pr)
    assert any(n == 'RzoneStatusCommand' for n, f in batch), 'the login bundle lost the R-Zone state'
    assert 'rzone' in PP.HIDDEN_WINDOWS
    print('OK: R-Zone standby (the record bytes, back to Registration, the login state, hidden item)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
