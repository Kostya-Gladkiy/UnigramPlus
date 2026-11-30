"""The message field says where its message goes, as LINE MR does for LINE.

LINE MR names LINE's message box "Message to <chat>". Unigram 13.3 names its
own after the placeholder only ("Message", "Broadcast", "Message in <topic>":
ChatView.GetPlaceholder), and its native editor gives that as help text, not
as a name. The chat's name is the "Title" text of ChatView's header, the
"Profile" button, which in a forum topic is the topic's name
(ChatView.UpdateChatTitle). The header and the message field are children of
the same container; the stories window has a "TextField" reply box too.
"""

import ast
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).parents[1]
SOURCE_PATH = ROOT / "addon" / "appModules" / "unigram.py"
CONFIG = ROOT / "addon" / "appModules" / "cnf.py"
SETTINGS_PANEL = ROOT / "addon" / "GlobalPlugins" / "UnigramPlus" / "__init__.py"
LOCK = ""


def _module():
	return ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))


def _exec(nodes, namespace):
	for node in nodes:
		if isinstance(node, ast.FunctionDef):
			node.decorator_list = []
	exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
	return namespace


def _constant(name):
	return next(
		node for node in _module().body
		if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == name for target in node.targets)
	)


def _helpers(namespace=None):
	namespace = namespace if namespace is not None else {}
	namespace.setdefault("_", lambda text: text)
	namespace["re"] = __import__("re")
	nodes = [_constant("_PRIVATE_USE_GLYPHS_RE")]
	nodes += [
		node for node in _module().body
		if isinstance(node, ast.FunctionDef)
		and node.name in ("_relative", "_is_on_screen", "_chat_title_text", "_message_field_name")
	]
	return _exec(nodes, namespace)


def _app_methods(names):
	app = next(node for node in _module().body if isinstance(node, ast.ClassDef) and node.name == "AppModule")
	return [node for node in app.body if isinstance(node, ast.FunctionDef) and node.name in names]


class _UIA:
	"""Stands in for NVDAObjects.UIA.UIA."""


class Element(_UIA):
	def __init__(self, role="", automation_id="", name="", children=(), description="", on_screen=True):
		self.role = role
		self.UIAAutomationId = automation_id
		self.name = name
		self.description = description
		self.location = SimpleNamespace(width=100 if on_screen else 0)
		self.parent = None
		self.previous = None
		self.next = None
		self.children = []
		self.childCount = 0
		self.firstChild = None
		self.reads = []
		self.set_children(children)

	def set_children(self, children):
		self.children = list(children)
		self.childCount = len(self.children)
		self.firstChild = self.children[0] if self.children else None
		for index, child in enumerate(self.children):
			child.parent = self
			child.previous = self.children[index - 1] if index else None
			child.next = self.children[index + 1] if index + 1 < len(self.children) else None


def _header(title):
	return Element("button", "Profile", title + ", 3 members", children=[
		Element("text", "Title", title),
		Element("text", "Subtitle", "3 members"),
	])


def _chat(title="Alice", field_name="", description="Message", extra=()):
	"""A chat's container: the header, the messages, the composer and the field."""
	field = Element("editableText", "TextField", field_name, description=description)
	header = _header(title) if title is not None else Element("button", "Other")
	container = Element("pane", children=[header, Element("list", "Messages"), *extra, field])
	return container, header, field


def _app(saved=None):
	namespace = _helpers({"Role": SimpleNamespace(BUTTON="button")})
	_exec(_app_methods(["_get_message_field_chat", "_find_descendant"]), namespace)
	saved = {} if saved is None else saved
	app = SimpleNamespace(
		saved_items=SimpleNamespace(get=lambda key: saved.get(key, False), save=saved.__setitem__),
	)
	app._find_descendant = lambda *args, **kwargs: namespace["_find_descendant"](app, *args, **kwargs)
	return app, namespace["_get_message_field_chat"], saved


def test_the_name_says_the_chat_and_a_reply_names_it_too():
	helpers = _helpers()
	name = helpers["_message_field_name"]

	assert name("Alice") == "Message to Alice"
	# zh_TW: "回覆 小明" rather than "回覆, 傳訊息給 小明".
	assert name("Alice", "reply") == "Reply to Alice"
	assert name("Alice", "edit") == "Editing, Message to Alice"
	# Without a chat, the composer state alone, as since 5.5.5.
	assert name("", "reply") == "Reply"
	assert name("", "edit") == "Editing"
	assert name("") == ""


def test_a_secret_chat_title_loses_its_lock_glyph():
	title = _helpers()["_chat_title_text"]

	assert title(LOCK + " Alice") == "Alice"
	assert title("  Team 🚀 ") == "Team 🚀"
	assert title(None) == ""


def test_the_chat_comes_from_the_header_beside_the_field():
	_container, header, field = _chat("Alice")
	app, get_chat, saved = _app()

	assert get_chat(app, field) == "Alice"
	# Found once, then kept, as Alt+T and Alt+Shift+P keep it.
	assert saved["profile name"] is header


def test_a_forum_topic_is_named_by_the_header_as_unigram_shows_it():
	"""In a topic, ChatView's title is the topic and its subtitle "In <group>"."""
	_container, _header_button, field = _chat("Announcements")

	app, get_chat, _saved = _app()

	assert get_chat(app, field) == "Announcements"


def test_a_saved_header_of_another_container_is_not_used():
	"""The stories window's reply box is a "TextField" with no chat header."""
	_container, old_header, _field = _chat("Alice")
	story_field = Element("editableText", "TextField", "Reply privately")
	Element("pane", children=[Element("button", "Close"), story_field])
	app, get_chat, saved = _app({"profile name": old_header})

	assert get_chat(app, story_field) == ""
	assert saved["profile name"] is old_header


def test_a_saved_header_that_left_the_screen_is_looked_up_again():
	_old_container, old_header, _old_field = _chat("Alice")
	old_header.location = SimpleNamespace(width=0)
	_container, header, field = _chat("Bob")
	app, get_chat, saved = _app({"profile name": old_header})

	assert get_chat(app, field) == "Bob"
	assert saved["profile name"] is header


def test_no_header_or_title_leaves_the_field_alone():
	_container, _header_button, field = _chat(None)
	app, get_chat, _saved = _app()
	assert get_chat(app, field) == ""

	_container, header, field = _chat("Alice")
	header.set_children([Element("text", "Subtitle", "online")])
	app, get_chat, _saved = _app()
	assert get_chat(app, field) == ""

	app, get_chat, _saved = _app()
	assert get_chat(app, Element("editableText", "TextField")) == ""


def _focus(field, settings, chat="Alice"):
	"""Run the real focus handler on the message field and return it."""
	namespace = _helpers({
		"UIA": _UIA,
		"Role": SimpleNamespace(
			LISTITEM="listItem", EDITABLETEXT="editableText", LINK="link", BUTTON="button",
			TOGGLEBUTTON="toggleButton",
		),
		"conf": SimpleNamespace(get=lambda key: settings.get(key, False)),
		"is_recording_button": lambda obj: False,
		"File_transfer_progress_tracking": SimpleNamespace(active=True),
		"labels_in_buttons": {},
		"labels_for_buttons": {},
	})
	_exec(_app_methods(["event_gainFocus"]), namespace)
	looked_up = []
	app = SimpleNamespace(
		isUnigramWindow=True,
		_restore_focus_after_record_button=lambda obj: False,
		_mute_record_mode_switch=lambda obj, event: False,
		_remember_messages_button=lambda obj: None,
		_classify_window_surface=lambda obj: None,
		isSkipName=0,
		isOpenProfile=False,
		execute_context_menu_option=False,
		isRecord=False,
		isDelete=False,
		_get_message_field_chat=lambda obj: looked_up.append(obj) or chat,
	)
	handled = []
	namespace["event_gainFocus"](app, field, lambda: handled.append(True))
	assert handled == [True]
	return field, looked_up


def _composer(glyph=None, field_name="", description="Message"):
	extra = []
	if glyph:
		extra = [Element("text", "", glyph), Element("button", "ComposerHeaderCancel")]
	return _chat("Alice", field_name, description, extra)[2]


def test_the_focused_field_is_named_after_the_chat():
	field, looked_up = _focus(_composer(), {"announceMessageFieldChat": True})

	assert field.name == "Message to Alice"
	# Unigram 13.3's own editor gives its prompt as the description, which stays.
	assert field.description == "Message"
	assert looked_up == [field]


def test_the_old_editors_prompt_is_kept_as_the_description():
	"""Before 13.3, and with the native editor off, the prompt was the field's name."""
	field, _looked_up = _focus(_composer(field_name="Broadcast", description=""), {"announceMessageFieldChat": True})

	assert field.name == "Message to Alice"
	assert field.description == "Broadcast"


def test_a_reply_names_the_chat_and_editing_comes_before_it():
	settings = {"announceMessageFieldChat": True, "announceComposerState": True}

	field, _looked_up = _focus(_composer(""), settings)
	assert field.name == "Reply to Alice"

	field, _looked_up = _focus(_composer(""), settings)
	assert field.name == "Editing, Message to Alice"

	# Without the composer state setting a reply is not told apart.
	field, _looked_up = _focus(_composer(""), {"announceMessageFieldChat": True})
	assert field.name == "Message to Alice"


def test_turned_off_the_field_is_left_as_before():
	field, looked_up = _focus(_composer(field_name="Message", description=""), {})
	assert field.name == "Message"
	assert field.description == ""
	assert looked_up == []

	field, looked_up = _focus(_composer(""), {"announceComposerState": True})
	assert field.name == "Reply"
	assert looked_up == []


def test_without_a_chat_the_field_keeps_unigrams_name():
	field, _looked_up = _focus(_composer(field_name="Reply privately", description=""), {"announceMessageFieldChat": True}, chat="")

	assert field.name == "Reply privately"
	assert field.description == ""


def test_the_setting_is_on_by_default_and_in_the_settings_panel():
	assert '"announceMessageFieldChat = boolean(default=True)"' in CONFIG.read_text(encoding="utf-8")
	panel = SETTINGS_PANEL.read_text(encoding="utf-8-sig")
	assert 'conf.get("announceMessageFieldChat")' in panel
	assert 'conf.set("announceMessageFieldChat"' in panel
