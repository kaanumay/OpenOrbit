"""tools/il2cpp/query.py on a tiny made-up client: names of nested classes, merged and missing methods, calls, strings (no client needed)."""
import contextlib
import importlib.util
import io
import os
import struct
import sys
import types
import unittest
from unittest import mock

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'il2cpp')
BASE, CODE, DATA = 0x10000000, 0x1000, 0x2000
CALLER, TARGET, EMPTY = BASE + CODE, BASE + CODE + 0x20, BASE + CODE + 0x40
STRING = BASE + DATA


def code():
    """Caller: push [string]; call Target; ret.  Target: xor eax, eax; ret.  Empty: ret."""
    b = bytearray(b'\xcc' * 0x60)
    b[0:12] = b'\xff\x35' + struct.pack('<I', STRING) + b'\xe8' + struct.pack('<i', TARGET - (CALLER + 11)) + b'\xc3'
    b[0x20:0x23] = b'\x31\xc0\xc3'
    b[0x40] = 0xC3
    return bytes(b)


def fake_client():
    image = bytearray(0x3000)
    image[CODE:CODE + 0x60] = code()
    image[DATA:DATA + 4] = struct.pack('<I', 5 << 29 | 0 << 1 | 1)
    pe = types.SimpleNamespace(base=BASE, b=bytes(image), va2off=lambda va: va - BASE if 0 <= va - BASE < len(image) else None, sections=[
        {'name': 'il2cpp', 'va': CODE, 'roff': CODE, 'rsize': 0x60}, {'name': '.data', 'va': DATA, 'roff': DATA, 'rsize': 0x10}])

    def cls(name, ns='', declaring=-1, byval=0, n=0):
        return {'name': name, 'ns': ns, 'declaring': declaring, 'byval': byval, 'parent': -1, 'image': 'Game.dll', 'nestedStart': 0, 'nested_count': n}

    def meth(name, ti):
        return {'name': name, 'type': ti, 'pstart': 0, 'pcount': 0, 'ret': 0, 'flags': 0x10}
    m = mock.Mock(string_literals=lambda: ['buy_label'], field_defaults={}, params=[], nested=[1],
                  # 'declaring' of the nested class is the type index (70) of Shop, not its class index (0)
                  types=[cls('Shop', 'Game', byval=70, n=1), cls('<>c', declaring=70, byval=71), cls('Mail', 'Game', byval=72)],
                  methods=[meth('Buy', 0), meth('Price', 0), meth('Close', 0), meth('<Buy>b__0', 1), meth('Close', 2), meth('Generic', 2)])
    m.type_methods = lambda ti: [i for i, x in enumerate(m.methods) if x['type'] == ti]
    m.type_fields = lambda ti: []
    addr = {0: CALLER, 1: TARGET, 2: EMPTY, 3: EMPTY, 4: EMPTY, 5: 0}
    client = types.SimpleNamespace(pe=pe, m=m, method_addr=addr, addr2name={CALLER: 'a', TARGET: 'b', EMPTY: 'c'})
    return types.SimpleNamespace(S=client, describe=lambda ti: [], type_name=lambda i: 'void', MR={'methodSpecsCount': 0})


class Query(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('il2cpp_query_under_test', os.path.join(TOOLS, 'query.py'))
        cls.q = importlib.util.module_from_spec(spec)
        path = sys.path[:]
        try:
            with mock.patch.dict(sys.modules, {'il2types': fake_client()}):
                spec.loader.exec_module(cls.q)
        finally:
            sys.path[:] = path

    def ask(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.q.main(list(args))
        return out.getvalue()

    def test_nested_classes_carry_the_name_of_the_outer_class(self):
        self.assertIn('Game.Shop.<>c.<Buy>b__0', self.ask('find', 'Buy'))

    def test_methods_with_the_same_code_are_reported_as_merged(self):
        self.assertIn('merged: 3', self.ask('type', 'Shop'))
        self.assertEqual(self.q.label(EMPTY), 'an empty method (merged: 3)')

    def test_callers_names_the_calling_method(self):
        self.assertIn('called by: Game.Shop.Buy', self.ask('callers', 'Shop.Price'))
        self.assertIn('nobody directly', self.ask('callers', 'Mail.Close'))

    def test_string_finds_its_user(self):
        self.assertIn("'buy_label': Game.Shop.Buy", self.ask('string', 'BUY'))

    def test_a_method_without_code_is_no_error(self):
        for command in ('callers', 'outline', 'asm'):
            self.assertIn('00000000', self.ask(command, 'Mail.Generic'))

    def test_an_address_is_given_as_va_or_rva_and_may_be_before_the_first_method(self):
        self.assertIn('Game.Shop.Price + 0x1', self.ask('at', '%x' % (TARGET + 1)))
        self.assertIn('Game.Shop.Price + 0x1', self.ask('at', 'GA+%x' % (CODE + 0x21)))
        self.assertIn('before the first method', self.ask('at', 'GA+10'))

    def test_several_questions_and_unknown_names(self):
        out = self.ask('type', 'Nothing', '+', 'uses', 'Nothing', '+', 'callers', 'Shop.Nothing')
        self.assertEqual(out.count('no such class'), 2)
        self.assertIn('no such method', out)
        with self.assertRaises(SystemExit):
            self.ask('explain', 'Shop')

    @unittest.skipUnless(importlib.util.find_spec('capstone'), 'needs capstone (pip package of tools/il2cpp)')
    def test_outline_lists_strings_and_calls_in_order(self):
        out = self.ask('outline', 'Shop.Buy')
        self.assertLess(out.index("string 'buy_label'"), out.index('call   Game.Shop.Price'))


if __name__ == '__main__':
    unittest.main()
