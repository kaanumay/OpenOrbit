"""The panel's LLM box reads s.supported (bots.js btLlmBox): the state must carry it under that name (after the English switch it was
still 'destekli', every computer saw "There is no ready-made language model server"). Usage: python -I test_llm_setup_state.py
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'panel'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import llm_setup as LLMS     # noqa: E402


def main():
    s = LLMS.LlmSetup(log=lambda *a: None).state()
    assert s['supported'] is bool(LLMS.platform_key()), s
    assert 'destekli' not in s
    print('OK: LLM state carries supported=%s (platform %s)' % (s['supported'], s['platform']))


if __name__ == '__main__':
    main()
