"""Wave 84 — hook-bait gate calibration (both directions).

Root cause of the Wave 82 residual: the good moneyprinter script
"Why do 9 out of 10 budgets fail in the first month?" hard-failed
because framing words (fail/first/month) counted as topic words and
the body delivers "budgets" in synonyms (spent/money/numbers) with
zero literal overlap. Calibration: framing words are not topic,
stem variants meet (savings/save, spent/spending), and a topic
synonym cluster delivered by >=2 body words counts as overlap.

The bait side must not escape: NASA/Moon hook over a soap body and
an undelivered list promise (digit or spelled out) still hard-fail,
a single incidental synonym is not delivery, and generic overlap
words (cada/chak/secret) no longer save a bait hook.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from backend.content_qa import check_hook_bait
from backend.orchestrator.judge import score_draft

GOOD_HOOK = "Why do 9 out of 10 budgets fail in the first month?"
GOOD_BODY = (
    "Most people track what they spent after the money is gone. "
    "Flip the order and the numbers finally add up for you.")
SOAP_BODY = (
    "Our soap removes grease in 30 seconds. Order 2 bars today "
    "and save 40 percent at checkout this week.")


class GoodScriptsPassTests(unittest.TestCase):
    def test_moneyprinter_good_script_passes(self):
        result = check_hook_bait(GOOD_HOOK, GOOD_BODY)
        self.assertTrue(result["passed"], result)
        # Framing words are not topic; delivery is via the money
        # synonym cluster (spent + money), not literal overlap.
        self.assertEqual(result["hook_content_words"], ["budgets"])
        self.assertEqual(result["overlap"], [])
        self.assertGreaterEqual(len(result["cluster_overlap"]), 2)
        draft = score_draft(GOOD_HOOK + "\n" + GOOD_BODY,
                            topic="budgets")
        self.assertTrue(draft["passed"], draft)
        self.assertGreaterEqual(draft["score"], 60)

    def test_cluster_alone_carries_three_topic_words(self):
        # >=3 real topic words, none repeated literally: only the
        # synonym cluster can pass this, so it cannot pass by the
        # content set merely shrinking below the threshold.
        result = check_hook_bait(
            "Why budgets, savings and wealth plans collapse quietly",
            GOOD_BODY)
        self.assertGreaterEqual(len(result["hook_content_words"]), 3)
        self.assertEqual(result["overlap"], [])
        self.assertTrue(result["passed"], result)

    def test_es_ht_synonym_delivery_passes(self):
        es = check_hook_bait(
            "¿Por qué tu dinero desaparece cada mes sin avisar?",
            "Los gastos pequeños de 5 dólares suman 150 al mes. "
            "Anota cada compra durante 7 días y revisa el total "
            "el domingo.")
        self.assertTrue(es["passed"], es)
        self.assertGreaterEqual(len(es["cluster_overlap"]), 2)
        ht = check_hook_bait(
            "Poukisa lajan ou disparèt chak mwa san avèti ou?",
            "Ti depans 5 dola yo fè 150 dola chak mwa. Ekri chak "
            "acha pandan 7 jou epi tcheke total la dimanch.")
        self.assertTrue(ht["passed"], ht)
        self.assertGreaterEqual(len(ht["cluster_overlap"]), 2)

    def test_stem_variants_meet(self):
        # savings/save and spending/spent share no surface stem.
        result = check_hook_bait(
            "Your savings shrink while spending climbs every payday",
            "Save a little before you spent anything at all, then "
            "watch the balance hold steady through the whole month "
            "without any panic.")
        self.assertTrue(result["passed"], result)
        self.assertIn("savings", result["overlap"])
        self.assertIn("spending", result["overlap"])

    def test_delivered_list_promises_pass(self):
        numbered = check_hook_bait(
            "3 ways to save money on groceries",
            "1. Buy rice in bulk and save money weekly.\n"
            "2. Plan groceries around one market list.\n"
            "3. Freeze leftovers so groceries last longer.")
        self.assertTrue(numbered["passed"], numbered)
        # Spelled-out promise delivered in prose ordinals.
        prose = check_hook_bait(
            "Three ways to save money on groceries",
            "First, buy rice in bulk at the market. Second, plan "
            "every meal around one list. Third, freeze leftovers "
            "so nothing gets thrown away this week.")
        self.assertTrue(prose["passed"], prose)
        inline = check_hook_bait(
            "3 steps to calmer mornings at home",
            "For calmer mornings at home try this order: 1) lay "
            "out clothes tonight, 2) set the coffee timer, 3) "
            "leave phones charging outside the bedroom door.")
        self.assertTrue(inline["passed"], inline)

    def test_abstract_motivation_hook_delivered_by_story(self):
        # Canned motivation-style template script: abstract hook,
        # story body, zero literal overlap — same false-positive
        # class as the moneyprinter script.
        result = check_hook_bait(
            "What if waiting is the only thing standing between "
            "you and the life you want?",
            "Maria started with $20 and 10 minutes a day in "
            "January 2026. Twelve months later she had saved "
            "$2,400 and finished the course.")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(len(result["cluster_overlap"]), 2)

    def test_finance_authority_canned_script_passes(self):
        # Canned finance-authority-style script: "expensive empire"
        # delivered as bought/debt/banks/paid, zero literal overlap.
        result = check_hook_bait(
            "How did one man buy the world's most expensive empire "
            "for $1?",
            "He bought the debt, not the company, and the banks "
            "paid him to take it in 1984. The deal worked because "
            "the debt was worth less than the brands it controlled.")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(len(result["cluster_overlap"]), 2)

    def test_story_style_canned_script_passes(self):
        # Canned story-style script: detective/tape hook delivered
        # as suspect/pause/silence, zero literal overlap.
        result = check_hook_bait(
            "What did Detective Ruiz notice in the first three "
            "minutes of the tape?",
            "The suspect answered every question except one, and "
            "the pause lasted 11 seconds. That silence told the "
            "room more than any answer ever could.")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(len(result["cluster_overlap"]), 2)

    def test_spanish_de_is_not_a_two_item_promise(self):
        result = check_hook_bait(
            "Formas de maneras simples para ahorrar dinero en casa",
            "Ahorrar dinero empieza con una compra pequeña cada "
            "semana y un pago automático el día que llega el "
            "ingreso mensual.")
        self.assertTrue(result["passed"], result)


class BaitStillFailsTests(unittest.TestCase):
    def assert_bait(self, hook, body):
        result = check_hook_bait(hook, body)
        self.assertFalse(result["passed"], result)
        self.assertTrue(
            any("hook-bait" in r.lower() for r in result["reasons"]),
            result)
        return result

    def test_nasa_moon_over_soap_hard_fails(self):
        self.assert_bait("What did NASA hide about the Moon in 1969?",
                         SOAP_BODY)
        draft = score_draft(
            "What did NASA hide about the Moon in 1969?\n" + SOAP_BODY,
            topic="Moon")
        self.assertFalse(draft["passed"], draft)

    def test_generic_overlap_words_do_not_save_bait(self):
        # "secret" is hook furniture, not topic delivery.
        self.assert_bait(
            "NASA hid Moon secrets from every astronaut crew",
            "Our secret soap formula removes grease in 30 seconds. "
            "Order 2 bars today and save 40 percent at checkout.")
        # "cada" is framing in Spanish, not topic delivery.
        self.assert_bait(
            "¿Por qué cada planeta del sistema solar gira distinto?",
            "Cada jabón limpia la grasa de los platos en segundos. "
            "Pide dos barras hoy y ahorra en la compra de la semana.")

    def test_single_incidental_synonym_is_not_delivery(self):
        # One cluster word ("money") in an unrelated body must not
        # carry a finance hook; cluster delivery needs >=2.
        result = self.assert_bait(
            "How budgets build wealth for busy families",
            "Our soap gives great value for your money today. "
            "Order 2 bars now and enjoy a cleaner kitchen sink "
            "all week long.")
        self.assertEqual(result["cluster_overlap"], [])

    def test_cross_topic_cluster_does_not_pass(self):
        self.assert_bait(
            "Why the Moon drifts away from Earth every year",
            "Track what you spent after the money is gone. Flip "
            "the order and your savings finally add up for you.")
        self.assert_bait(
            "How budgets build wealth for busy families",
            "Laser reflectors measure the Moon from Houston while "
            "tides steal spin and push it outward every single "
            "year.")

    def test_undelivered_list_promise_hard_fails(self):
        body = ("Buy rice in bulk at the market. That is the whole "
                "list, plus one coupon trick from 2024.")
        # Digit promise: on-topic cluster overlap exists, the list
        # signal is independent and must still fire alone.
        digit = self.assert_bait(
            "7 ways to save money on groceries this week", body)
        self.assertEqual(len(digit["reasons"]), 1, digit)
        self.assertIn("promises 7", digit["reasons"][0])
        # Spelled-out promises, EN/ES/HT.
        self.assert_bait(
            "Seven ways to save money on groceries this week", body)
        self.assert_bait(
            "Siete consejos para ahorrar dinero en comida",
            "Compra arroz al por mayor en el mercado. Esa es toda "
            "la lista, más un cupón de descuento de 2024.")
        self.assert_bait(
            "De fason pou ekonomize lajan sou manje",
            "Achte diri an gwo nan mache a. Se tout lis la, plis "
            "yon koupon rabè depi ane pase a pou ou.")

    def test_repeated_ordinal_does_not_game_markers(self):
        self.assert_bait(
            "5 ways to save money on groceries this week",
            "First buy rice. First buy beans. First buy oats. "
            "That is the whole list for this week at the market.")


if __name__ == "__main__":
    unittest.main()
