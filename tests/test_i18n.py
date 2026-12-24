"""Language helpers: text choice, Traditional Chinese conversion, number formatting."""

import unittest

from btcpuzzle import i18n


class I18nTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_language(i18n.DEFAULT)

    def test_pick(self):
        for code, want in (("en", "Stop"), ("zh_CN", "停止"), ("fr", "Arrêter"), ("xx", "Stop")):
            i18n.set_language(code)
            self.assertEqual(i18n.pick("停止", "Stop", "Arrêter"), want)

    @unittest.skipUnless(i18n.traditional("软件") != "软件", "opencc not installed")
    def test_traditional_wording(self):
        cases = {"自检通过": "自檢通過",                 # "passed", not 透過
                 "三项全部通过。": "三項全部通過。",
                 "作者会通过你留的 Email 回复你": "作者會透過你留的 Email 回覆你",   # "via"
                 "进程数": "行程數",                      # OS process
                 "最快的参数": "最快的參數",              # parameter, not 引數
                 "关掉程序": "關掉程式"}
        for simplified, want in cases.items():
            self.assertEqual(i18n.traditional(simplified), want)
        i18n.set_language("zh_TW")
        self.assertEqual(i18n.pick("软件", "software", "logiciel"), "軟體")

    def test_numbers(self):
        i18n.set_language("en")
        self.assertEqual(i18n.integer(1234567), "1,234,567")
        i18n.set_language("zh_CN")
        self.assertIn("亿", i18n.num(3.2e8))
        i18n.set_language("zh_TW")
        self.assertIn("億", i18n.num(3.2e8))


if __name__ == "__main__":
    unittest.main()
