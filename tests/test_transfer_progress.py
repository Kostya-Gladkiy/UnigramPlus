"""How far a file transfer is, said first when a message gets the focus.

Unigram shows a download or upload under the file's title as "5.0 / 50.0 MB"
(FileSizeConverter.Convert(done, total) + " / " + Convert(total), invariant
numbers, units never translated). Up to Unigram 12.x that Subtitle was a child
of the message, and the add-on put it in front of the message. Unigram 13.0
made the content of a file, song, photo, video or GIF message its FileButton
(named "Button" again in 13.0.1), so the Subtitle moved inside that button,
and for a video inside its "Overlay" FileButton, and the add-on stopped seeing
it. A photo, and a video that streams, show no sizes, only the FileButton's
Value (its transfer progress, at least 5% while a transfer runs).

Space downloads a file without moving the focus off the message, so the
tracker also follows that one button from the message instead of only a
focused transfer button. It still never searches a message's tree.
"""

import ast
import re
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "addon" / "appModules" / "unigram.py"

HELPERS = [
	"_relative",
	"_is_message_file_button",
	"_subtitle_progress",
	"_transfer_percentage",
	"_file_button_progress",
	"_drop_transfer_total",
	"_put_transfer_progress_first",
]
CONSTANTS = [
	"_TRANSFER_PROGRESS_RE",
	"_PLAYBACK_POSITION_RE",
	"_MESSAGE_FILE_BUTTON_IDS",
	"_INNER_FILE_BUTTON_IDS",
]
ROLE = SimpleNamespace(
	LINK="link", BUTTON="button", TOGGLEBUTTON="toggleButton", PROGRESSBAR="progressBar", LISTITEM="listItem"
)


def _module():
	return ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))


def _exec(nodes, namespace):
	for node in nodes:
		if hasattr(node, "decorator_list"):
			node.decorator_list = []
	exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
	return namespace


def _value_tracker():
	"""The two value readers the helpers borrow from File_transfer_progress_tracking."""

	def parse(value):
		match = re.search(r"\d+", str(value or ""))
		return int(match.group(0)) if match else None

	return SimpleNamespace(
		_read_fresh_value=lambda obj: getattr(obj, "value", ""),
		_parse_percentage=parse,
	)


def _helpers(namespace=None):
	namespace = dict(namespace or {})
	namespace.setdefault("re", re)
	namespace.setdefault("Role", ROLE)
	namespace.setdefault("_", lambda text: text)
	namespace.setdefault("File_transfer_progress_tracking", _value_tracker())
	module = _module()
	constants = [
		node
		for node in module.body
		if isinstance(node, ast.Assign)
		and any(isinstance(target, ast.Name) and target.id in CONSTANTS for target in node.targets)
	]
	functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in HELPERS]
	return _exec(constants + functions, namespace)


def _node(automation_id="", role="text", name="", value=None, children=()):
	node = SimpleNamespace(UIAAutomationId=automation_id, role=role, name=name, children=list(children))
	if value is not None:
		node.value = value
	return node


def _message(name, *children):
	obj = SimpleNamespace(
		name=name,
		keywords=("seen", "not seen", "sent", "received"),
		children=list(children),
		childCount=len(children),
		firstChild=children[0] if children else None,
		# Message_list_item.initOverlayClass: where "Sent at"/"Received at" begins.
		index_last_part_in_message=max(name.find(", Received at "), 0),
		states=set(),
	)
	for index, child in enumerate(children):
		child.next = children[index + 1] if index + 1 < len(children) else None
	return obj


def _focus_message(obj, settings=None):
	# The add-on says when a message was sent unless that is turned off.
	settings = {"announce_endthe_message": True, **(settings or {})}
	namespace = _helpers({
		"State": SimpleNamespace(SELECTED="selected"),
		"conf": SimpleNamespace(get=lambda key: settings.get(key, False)),
		"phrase_administrator_in_message": {"en": ("administrator", "owner")},
		"move_message_header_after_content": lambda name, anchor: name,
		"extract_message_text": lambda obj: "",
	})
	cls = next(node for node in _module().body if isinstance(node, ast.ClassDef) and node.name == "AppModule")
	method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "action_message_focus")
	_exec([method], namespace)
	instance = SimpleNamespace(
		sender_message="",
		end_text="",
		saved_items=SimpleNamespace(get=lambda key: False),
	)
	return namespace["action_message_focus"](instance, obj)


def _document(subtitle, value):
	"""A file message's content since Unigram 13.0: the FileButton holds its Title and Subtitle."""
	return _node(
		"Button",
		role="button",
		name="Cancel download",
		value=value,
		children=[_node("Title", name="report.pdf"), _node("Subtitle", name=subtitle)],
	)


def test_subtitle_progress_reads_what_unigram_writes_while_transferring():
	subtitle_progress = _helpers()["_subtitle_progress"]

	assert subtitle_progress("5.0 / 50.0 MB") == ("5.0 / 50.0 MB", "50.0 MB")
	# The done part of a KB transfer is padded with a space.
	assert subtitle_progress("5.0  / 500.0 KB") == ("5.0 / 500.0 KB", "500.0 KB")
	assert subtitle_progress("512 / 900 B") == ("512 / 900 B", "900 B")
	assert subtitle_progress("1.2 / 2.0 GB") == ("1.2 / 2.0 GB", "2.0 GB")
	# A video puts its duration on a line of its own first.
	assert subtitle_progress("0:30\n5.0 / 50.0 MB") == ("5.0 / 50.0 MB", "50.0 MB")
	# A song shows where it is playing the same way, as before 13.0.
	assert subtitle_progress("1:23 / 3:45") == ("1:23 / 3:45", "3:45")
	assert subtitle_progress("1:02:03 / 1:10:00") == ("1:02:03 / 1:10:00", "1:10:00")


def test_subtitle_progress_ignores_what_a_finished_or_untouched_file_shows():
	subtitle_progress = _helpers()["_subtitle_progress"]

	for text in ("50.0 MB", "3:45 - 50.0 MB", "0:30\n50.0 MB", "0:03 ●", "GIF, 2.0 MB", "1 / 3", "", None):
		assert subtitle_progress(text) is None, text


def test_progress_goes_first_after_the_senders_name():
	put_first = _helpers()["_put_transfer_progress_first"]

	name = "report.pdf, Received at 13:45"
	once = put_first(name, "5.0 / 50.0 MB")
	assert once == "5.0 / 50.0 MB, report.pdf, Received at 13:45"
	# Calling it again changes nothing.
	assert put_first(once, "5.0 / 50.0 MB") == once
	# The sender the add-on adds stays first, as before 13.0.
	sender = "Ann." + chr(10)
	assert put_first(sender + name, "5.0 / 50.0 MB", sender) == (
		sender + "5.0 / 50.0 MB, report.pdf, Received at 13:45"
	)
	assert put_first("Photo, Sent at 13:45", "37 percent") == "37 percent, Photo, Sent at 13:45"


def _drop(name, total, marker=", Received at "):
	"""Drop the total as action_message_focus does, with the index it finds."""
	end = max(name.find(marker), 0)
	dropped, removed = _helpers()["_drop_transfer_total"](name, total, end)
	if end:
		# The time it was sent starts where it did, less what went.
		assert dropped[end - removed:].startswith(marker), dropped
	return dropped


def test_only_unigrams_own_total_field_goes():
	assert _drop("report.pdf, 50.0 MB, Received at 13:45", "50.0 MB") == "report.pdf, Received at 13:45"
	# A total that is not its own field stays: 150.0 MB, 13:45 are not 50.0 MB, 3:45.
	assert _drop("report.pdf, 150.0 MB, Received at 13:45", "50.0 MB") == "report.pdf, 150.0 MB, Received at 13:45"
	assert _drop("Music, Song, 3:45, Sent at 13:45", "3:45", ", Sent at ") == "Music, Song, Sent at 13:45"
	# The same text in a file name, a title or a caption stays: Unigram puts its
	# size after them, as the last field before the time it was sent.
	assert _drop("report 50.0 MB.zip, 50.0 MB, Received at 13:45", "50.0 MB") == (
		"report 50.0 MB.zip, Received at 13:45"
	)
	assert _drop("Q3, 50.0 MB, final.zip, 50.0 MB, Received at 13:45", "50.0 MB") == (
		"Q3, 50.0 MB, final.zip, Received at 13:45"
	)
	assert _drop("report.pdf, under 50.0 MB, 50.0 MB, Received at 13:45", "50.0 MB") == (
		"report.pdf, under 50.0 MB, Received at 13:45"
	)
	assert _drop("Music, Live, 3:45, 3:45, 50.0 MB, Sent at 13:45", "3:45", ", Sent at ") == (
		"Music, Live, 3:45, 50.0 MB, Sent at 13:45"
	)
	# Nothing after the time it was sent is touched.
	assert _drop("report.pdf, Received at 13:45, 50.0 MB", "50.0 MB") == "report.pdf, Received at 13:45, 50.0 MB"
	# Without a time, the last field in the whole name goes.
	assert _drop("report 50.0 MB.zip, 50.0 MB", "50.0 MB", ", Sent at ") == "report 50.0 MB.zip"
	assert _drop("report 50.0 MB.zip", "50.0 MB", ", Sent at ") == "report 50.0 MB.zip"


def test_message_focus_drops_the_size_field_not_the_file_name():
	button = _document("5.0 / 50.0 MB", "10%")
	obj = _message("Q3, 50.0 MB, final.zip, 50.0 MB, Received at 13:45", button)

	assert _focus_message(obj) == "5.0 / 50.0 MB, Q3, 50.0 MB, final.zip, Received at 13:45"


def test_message_focus_keeps_the_sent_time_cut_where_it_was():
	"""With the time a message was sent turned off, the cut moves with the name."""
	button = _document("5.0 / 50.0 MB", "10%")
	obj = _message("report.pdf, 50.0 MB, Received at 13:45", button)

	assert _focus_message(obj, {"announce_endthe_message": False}) == "5.0 / 50.0 MB, report.pdf"


def test_message_focus_says_a_unigram_13_downloads_progress_first():
	button = _document("5.0 / 50.0 MB", "10%")
	obj = _message("report.pdf, 50.0 MB, Received at 13:45", button)

	assert _focus_message(obj) == "5.0 / 50.0 MB, report.pdf, Received at 13:45"
	assert obj.transfer_button is button


def test_message_focus_finds_a_videos_progress_inside_its_overlay():
	overlay = _node(
		"Overlay", role="button", name="Cancel download", value="10%",
		children=[_node("Subtitle", name="0:30\n5.0 / 50.0 MB")],
	)
	video = _node("Button", role="button", name="Play", value="0%", children=[overlay])
	obj = _message("Video, 0:30, 50.0 MB, Received at 13:45", video)

	assert _focus_message(obj) == "5.0 / 50.0 MB, Video, 0:30, Received at 13:45"
	assert obj.transfer_button is overlay, "the overlay carries the download, not the play button"


def test_message_focus_says_a_percentage_where_unigram_shows_no_sizes():
	photo = _node("Button", role="button", name="Cancel download", value="37%")
	obj = _message("Photo, Received at 13:45", photo)

	assert _focus_message(obj) == "37 percent, Photo, Received at 13:45"
	assert obj.transfer_button is photo


def test_message_focus_keeps_unigram_12_subtitle_beside_the_button():
	button = _node("Button", role="button", name="Cancel download", value="10%")
	obj = _message(
		"report.pdf, 50.0 MB, Received at 13:45",
		button,
		_node("Title", name="report.pdf"),
		_node("Subtitle", name="5.0 / 50.0 MB"),
	)

	assert _focus_message(obj) == "5.0 / 50.0 MB, report.pdf, Received at 13:45"
	assert obj.transfer_button is button


def test_message_focus_leaves_a_downloaded_or_untouched_file_alone():
	for subtitle, value in (("50.0 MB", "100%"), ("50.0 MB", "0%")):
		obj = _message("report.pdf, 50.0 MB, Received at 13:45", _document(subtitle, value))
		assert _focus_message(obj) == "report.pdf, 50.0 MB, Received at 13:45"
		assert obj.transfer_button is None


def test_message_focus_does_not_open_buttons_that_are_not_the_content():
	def forbidden():
		raise AssertionError("only the content's FileButton is opened")

	class Guarded(SimpleNamespace):
		@property
		def children(self):
			forbidden()

	toggle = Guarded(UIAAutomationId="Button", role="toggleButton", name="Open transcription")
	reply = Guarded(UIAAutomationId="Reply", role="link", name="Reply")
	obj = _message("Voice message, 0:03, Received at 13:45", reply, toggle)

	assert _focus_message(obj) == "Voice message, 0:03, Received at 13:45"


def _load_tracker(settings, spoken, focus):
	namespace = {
		"_BackgroundPoller": SimpleNamespace(schedule=lambda *args: None, cancel=lambda key: None),
		"Role": ROLE,
		"api": SimpleNamespace(getFocusObject=lambda: focus["object"]),
		"conf": SimpleNamespace(get=lambda key: settings[key]),
		"log": SimpleNamespace(info=lambda *args: None, debug=lambda *args: None),
		"queueHandler": SimpleNamespace(eventQueue=object(), queueFunction=lambda queue, func, text: spoken.append(text)),
		"speech": SimpleNamespace(speakMessage=lambda text: None),
		"re": re,
		"_": lambda text: text,
	}
	cls = next(
		node for node in _module().body if isinstance(node, ast.ClassDef) and node.name == "File_transfer_progress_tracking"
	)
	tracker = _exec([cls], namespace)["File_transfer_progress_tracking"]
	tracker._is_unigram_object = classmethod(lambda cls, obj: True)
	tracker._is_in_foreground = classmethod(lambda cls, obj: True)
	tracker._is_visible = classmethod(lambda cls, obj: True)
	tracker._is_transfer_button = classmethod(lambda cls, obj: getattr(obj, "transfer", False))
	tracker._read_fresh_value = classmethod(lambda cls, obj: obj.value)
	tracker._get_key = classmethod(lambda cls, obj: obj.key)
	return tracker


def test_tracker_follows_a_watched_button_while_its_message_keeps_the_focus():
	settings = {"voicingPerformanceIndicators": "upload_download", "fileTransferProgressInterval": 10}
	spoken = []
	message = SimpleNamespace(key="message", transfer=False)
	# NVDA builds a new object when the same message gets the focus again.
	focus = {"object": SimpleNamespace(key="message", transfer=False)}
	button = SimpleNamespace(key="button", transfer=True, value="0%")
	tracker = _load_tracker(settings, spoken, focus)

	tracker.watch(button, message)
	assert tracker.active
	tracker.tick()
	assert spoken == [], "the first reading is quiet"
	button.value = "5%"
	tracker.tick()
	assert spoken == ["5 percent"], "the download has started"
	button.value = "9%"
	tracker.tick()
	button.value = "15%"
	tracker.tick()
	assert spoken == ["5 percent", "15 percent"]
	button.value = "100%"
	tracker.tick()
	assert spoken[-1] == "100 percent"
	assert not tracker.active
	assert tracker._watched is None


def test_tracker_stops_watching_once_the_focus_moves_and_never_says_0_percent():
	settings = {"voicingPerformanceIndicators": "upload_download", "fileTransferProgressInterval": 1}
	spoken = []
	message = SimpleNamespace(key="message", transfer=False)
	focus = {"object": message}
	button = SimpleNamespace(key="button", transfer=True, value="40%")
	tracker = _load_tracker(settings, spoken, focus)

	tracker.watch(button, message)
	tracker.tick()
	button.value = "0%"
	tracker.tick()
	assert spoken == [], "a canceled download is not announced as 0 percent"
	focus["object"] = SimpleNamespace(key="other message", transfer=False)
	tracker.tick()
	assert tracker._watched is None
	button.value = "60%"
	tracker.tick()
	assert spoken == []


def test_tracker_checks_a_watched_buttons_ancestry_once_not_on_every_tick():
	"""_is_transfer_button walks UIA parents each call; the poll must not repeat it."""
	settings = {"voicingPerformanceIndicators": "upload_download", "fileTransferProgressInterval": 10}
	spoken = []
	message = SimpleNamespace(key="message", transfer=False)
	focus = {"object": message}
	button = SimpleNamespace(key="button", transfer=True, value="20%")
	tracker = _load_tracker(settings, spoken, focus)
	checked = []
	tracker._is_transfer_button = classmethod(lambda cls, obj: checked.append(obj) or getattr(obj, "transfer", False))

	tracker.watch(button, message)
	assert checked == [button]
	for value in ("25%", "30%", "45%"):
		button.value = value
		tracker.tick()
	# The focus (the message) is checked by the tick as before; the button never again.
	assert checked.count(button) == 1
	# 25% is the quiet first reading, 30% is less than a step past it.
	assert spoken == ["45 percent"]

	# Something that is not a transfer button inside the messages is not watched.
	tracker.stop()
	tracker.watch(SimpleNamespace(key="other", transfer=False), message)
	assert tracker._watched is None


def test_tracker_does_not_watch_when_progress_announcements_are_off():
	settings = {"voicingPerformanceIndicators": "none", "fileTransferProgressInterval": 1}
	tracker = _load_tracker(settings, [], {"object": None})

	tracker.watch(SimpleNamespace(key="button"), SimpleNamespace(key="message"))

	assert tracker._watched is None
	assert not tracker.active


def test_focus_on_a_transferring_message_watches_its_button():
	cls = next(node for node in _module().body if isinstance(node, ast.ClassDef) and node.name == "AppModule")
	gain_focus = ast.unparse(next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "event_gainFocus"))
	assert "File_transfer_progress_tracking.watch(transfer_button, obj)" in gain_focus


def test_tracker_tick_reads_only_the_watched_button():
	cls = next(
		node for node in _module().body if isinstance(node, ast.ClassDef) and node.name == "File_transfer_progress_tracking"
	)
	poll = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_poll_watched")
	attributes = {node.attr for node in ast.walk(poll) if isinstance(node, ast.Attribute)}
	assert not attributes & {"children", "firstChild", "next", "parent", "lastChild"}
