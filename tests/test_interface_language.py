"""The "Interface language in Unigram" list and the language saved for it.

The language picks the phrases in data.py that UnigramPlus looks for in
Unigram's text. After 5.8.6 the list was rebuilt: Portuguese ("pt") became
Portuguese (Brazil) and Portuguese (Portugal), and Belarusian and Slovak were
dropped. The settings panel looked the saved language up in the list, so a
saved "pt", "be" or "sl" made it fail to open, and the new Portuguese entries
had no phrases.
"""

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CNF_PATH = ROOT / "addon" / "appModules" / "cnf.py"
DATA_PATH = ROOT / "addon" / "appModules" / "data.py"
SETTINGS_PATH = ROOT / "addon" / "GlobalPlugins" / "UnigramPlus" / "__init__.py"


def _cnf():
	"""listLanguages, _RENAMED_LANGUAGES and migrateLanguage, without NVDA or configobj."""
	module = ast.parse(CNF_PATH.read_text(encoding="utf-8-sig"))
	body = [
		node
		for node in module.body
		if (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("listLanguages", "_RENAMED_LANGUAGES"))
		or (isinstance(node, ast.FunctionDef) and node.name == "migrateLanguage")
	]
	namespace = {"_": lambda text: text}
	exec(compile(ast.Module(body=body, type_ignores=[]), str(CNF_PATH), "exec"), namespace)
	return namespace


def _keywords():
	namespace = {"_": lambda text: text}
	exec(compile(DATA_PATH.read_text(encoding="utf-8-sig"), str(DATA_PATH), "exec"), namespace)
	return namespace["keywordsInMessages"]


def test_languages_saved_by_older_versions_map_onto_the_list():
	cnf = _cnf()
	migrate, languages = cnf["migrateLanguage"], cnf["listLanguages"]

	# Portuguese keeps NVDA's own variant when NVDA is in Portuguese, else Brazil's.
	assert migrate("pt", "pt_PT") == "pt_PT"
	assert migrate("pt", "pt_BR") == "pt_BR"
	assert migrate("pt", "ru") == "pt_BR"
	# Slovak was stored under Slovenian's code.
	assert migrate("sl", "en") == "sk"
	assert migrate("zh", "en") == "zh_TW"
	# What the list has stays as it is.
	for key in languages:
		assert migrate(key, "en") == key
	# Anything else falls back to NVDA's default, or English.
	assert migrate("xx", "ru") == "ru"
	assert migrate("xx", "xx") == "en"
	assert migrate("", "en") == "en"


def test_every_saved_language_can_be_shown_by_the_settings_panel():
	cnf = _cnf()
	for saved in ("pt", "be", "sl", "sk", "zh", "pt_BR", "pt_PT", "ne", "xx"):
		assert cnf["migrateLanguage"](saved, "en") in cnf["listLanguages"], saved
	source = SETTINGS_PATH.read_text(encoding="utf-8-sig")
	assert 'listLanguages.get(conf.get("lang"), listLanguages["en"])' in source
	assert 'listLanguages[conf.get("lang")]' not in source


def test_cnf_migrates_the_saved_language_when_it_loads():
	source = CNF_PATH.read_text(encoding="utf-8-sig")
	assert 'self.conf["lang"] = migrateLanguage(self.conf.get("lang"), getDefaultLang())' in source


def test_every_phrase_table_can_be_chosen():
	languages = _cnf()["listLanguages"]
	keywords = _keywords()
	# "zh" and "pt" are the shared tables behind the Chinese and Portuguese entries.
	for key in keywords:
		assert key in languages or key in ("zh", "pt"), key
	assert "sl" not in keywords and "sk" in languages
	assert "be" in languages
	assert keywords["pt_BR"] is keywords["pt"]
	assert keywords["pt_PT"] is keywords["pt"]


def test_the_list_is_in_alphabetical_order_of_the_english_names():
	labels = list(_cnf()["listLanguages"].values())
	assert labels == sorted(labels)
