# -*- coding:utf-8 -*-
from NVDAObjects.UIA import ListItem
import winUser
import mouseHandler
from keyboardHandler import KeyboardInputGesture
import appModuleHandler
from ui import message, browseableMessage
import api
from controlTypes import Role, State
import scriptHandler
from scriptHandler import script
from NVDAObjects.UIA import UIA
import languageHandler
import addonHandler
import textInfos
import editableText
addonHandler.initTranslation()
import speech
import core
import threading
import time
import winsound
from nvwave import playWaveFile
import os
from logHandler import log
import queueHandler
import sys
import re
import traceback
import UIAHandler
sys.path.insert(0, ".")
from .data import *
from .text_window import *
from .cnf import conf, lang

baseDir = os.path.join(os.path.dirname(__file__), "media\\")


# UIA constants; fallback values are taken from UIAutomationClient.h
_UIA_AutomationIdPropertyId = getattr(UIAHandler, "UIA_AutomationIdPropertyId", 30011)
_UIA_NamePropertyId = getattr(UIAHandler, "UIA_NamePropertyId", 30005)
_TreeScope_Descendants = getattr(UIAHandler, "TreeScope_Descendants", 4)
_TreeScope_Subtree = getattr(UIAHandler, "TreeScope_Subtree", 7)


def _version_tuple(version):
    """'11.2.13.0' -> (11, 2, 13, 0), so that versions are compared as numbers, not as strings
    (as strings "11.10" < "11.2"). Returns None if the version is unknown."""
    numbers = re.findall(r"\d+", version or "")
    return tuple(int(number) for number in numbers) if numbers else None


def _get_ui_root():
    """Returns the Unigram CoreWindow (foreground.lastChild.previous), the root of the app's UIA tree."""
    try: return api.getForegroundObject().lastChild.previous
    except Exception: return None


def _uia_find_first(root, automation_id, scope=_TreeScope_Subtree, non_empty_name=False):
    """Native UIA search for the first element with the given automation id under root.
    Much faster than walking the tree with NVDA objects: UIA traverses the tree itself
    and no NVDA object is created for the intermediate nodes.
    Returns a raw IUIAutomationElement or None."""
    element = getattr(root, "UIAElement", None)
    if element is None: return None
    try:
        client = UIAHandler.handler.clientObject
        condition = client.CreatePropertyCondition(_UIA_AutomationIdPropertyId, automation_id)
        if non_empty_name:
            empty_name = client.CreatePropertyCondition(_UIA_NamePropertyId, "")
            condition = client.CreateAndCondition(condition, client.CreateNotCondition(empty_name))
        found = element.FindFirstBuildCache(scope, condition, UIAHandler.handler.baseCacheRequest)
    except Exception:
        log.debugWarning("UIA search for %r failed" % automation_id, exc_info=True)
        return None
    return found or None


def find_descendant_by_automation_id(root, automation_id, **kwargs):
    """The same as _uia_find_first, but returns an NVDA object."""
    found = _uia_find_first(root, automation_id, **kwargs)
    if not found: return None
    try: return UIA(UIAElement=found)
    except Exception:
        log.debugWarning("Could not create NVDA object for %r" % automation_id, exc_info=True)
        return None


def find_all_descendants_by_automation_id(root, automation_id):
    """All elements with the given automation id under root (native UIA search), as NVDA objects."""
    element = getattr(root, "UIAElement", None)
    if element is None: return []
    try:
        client = UIAHandler.handler.clientObject
        condition = client.CreatePropertyCondition(_UIA_AutomationIdPropertyId, automation_id)
        found = element.FindAllBuildCache(_TreeScope_Subtree, condition, UIAHandler.handler.baseCacheRequest)
        elements = [found.GetElement(i) for i in range(found.Length)] if found else []
    except Exception:
        log.debugWarning("UIA search for all %r failed" % automation_id, exc_info=True)
        return []
    result = []
    for item in elements:
        try: result.append(UIA(UIAElement=item))
        except Exception: pass
    return result


# Modifier keys that the user may still hold when a script sends a bare key
_MODIFIER_KEYS = ("VK_CONTROL", "VK_MENU", "VK_SHIFT", "VK_LWIN", "VK_RWIN")
# winUser.KEYEVENTF_KEYUP is deprecated in current NVDA, so the value from WinUser.h is used
_KEYEVENTF_KEYUP = 0x0002


def send_key_without_held_modifiers(key_name, press_back=True):
    """Sends a bare key while the user still holds the shortcut's modifiers (from PR #20 / #18).

    NVDA's gesture send() presses only the modifiers the gesture itself names; the ones
    the user is physically holding stay down. Unigram's Seek slider therefore received
    Ctrl+Alt+Left instead of Left and ignored it. The held modifiers are lifted around
    the key and pressed back afterwards, so the shortcut keeps repeating while held."""
    held = []
    for name in _MODIFIER_KEYS:
        code = getattr(winUser, name, None)
        if code is None: continue
        try:
            # The asynchronous state is the physical one. getKeyState answers from this
            # thread's message queue, which never received these keystrokes: they went to Unigram.
            if winUser.getAsyncKeyState(code) & 32768: held.append(code)
        except Exception: pass
    for code in held:
        try: winUser.keybd_event(code, 0, _KEYEVENTF_KEYUP, 0)
        except Exception: pass
    try:
        KeyboardInputGesture.fromName(key_name).send()
    finally:
        # Press back exactly what was lifted, otherwise the next arrow arrives without
        # the modifiers and the shortcut stops repeating until the user presses it again.
        for code in (held if press_back else ()):
            try: winUser.keybd_event(code, 0, 0, 0)
            except Exception: pass


def _get_elements_container():
    """Returns the root container of the Unigram UI."""
    container = _get_ui_root()
    # Newer Unigram versions wrap the UI in an extra unnamed container; descend through it.
    for _i in range(3):
        try:
            if not container or container.childCount != 1: break
            inner = container.firstChild
        except Exception: break
        if not inner: break
        container = inner
    return container


def _is_wrapper(obj):
    """Unnamed container without automation id that newer Unigram versions wrap UI parts in."""
    try:
        return obj.role == Role.UNKNOWN and not obj.UIAAutomationId and not obj.name and obj.childCount > 0
    except Exception:
        return False


def _flatten_wrappers(items, depth=0):
    """Adds the content of wrapper containers to the list (the wrapper itself is kept)."""
    result = []
    for item in items:
        result.append(item)
        if depth < 3 and _is_wrapper(item):
            try: inner = item.children
            except Exception: continue
            result.extend(_flatten_wrappers(inner, depth + 1))
    return result


def _relative(obj, *steps):
    """Follows a chain of relations ("firstChild", "next", "parent", ...), None at the first missing link.
    Since Unigram 13.3 the first control of every page has no previous sibling, and Unigram
    rebuilds templates constantly, so obj.previous.X style chains raise inside scripts."""
    for step in steps:
        if obj is None:
            return None
        try:
            obj = getattr(obj, step)
        except Exception:
            return None
    return obj


def _is_on_screen(obj):
    try:
        location = obj.location if obj is not None else None
        return bool(location and location.width)
    except Exception:
        return False


def _is_selected(obj):
    """Whether UIA reports obj as selected; None when unreadable."""
    try:
        return State.SELECTED in obj.states
    except Exception:
        return None


def _uia_class_name(obj):
    """The UIA class name of obj, "" when unknown. Read from the cache NVDA builds with every object,
    and live only when the cache has none."""
    element = getattr(obj, "UIAElement", None)
    if element is None: return ""
    try:
        return element.cachedClassName or element.CurrentClassName or ""
    except Exception:
        return ""


def _holding_list_automation_id(obj, parent):
    """The automation id of the list that holds obj: its parent, or, when obj is inside a list item
    (Unigram 13 puts each message into a ListViewItem), the list that holds that item.
    None when it cannot be read."""
    try:
        if parent.role != Role.LISTITEM:
            return parent.UIAAutomationId
        element = UIAHandler.handler.baseTreeWalker.GetParentElement(parent.UIAElement)
        return element.CurrentAutomationId if element else None
    except Exception:
        return None


def _is_message_row(obj, parent, list_id=None):
    """Unigram 13: each message is a ToggleButton list item (MessageSelector) directly inside
    a ListViewItem of the Messages list. Other lists, such as the stories list, are built the same
    way, so the list itself must be Messages.
    Unlike the name and the position, this is already there when Unigram creates a message
    outside the screen and names it only a moment later (based on PR #18).
    list_id is the result of _holding_list_automation_id when the caller already has it."""
    return (
        _uia_class_name(obj) == "ToggleButton"
        and getattr(parent, "role", None) == Role.LISTITEM
        and _uia_class_name(parent) == "ListViewItem"
        and (list_id or _holding_list_automation_id(obj, parent)) == "Messages"
    )


_UIA_ListControlTypeId = getattr(UIAHandler, "UIA_ListControlTypeId", 50008)


def _inside_messages(obj, max_depth=8):
    """Whether obj lies in a chat's Messages list. Raw UIA parent walk, no NVDA objects are created
    (usable while NVDA is still building obj).
    None when it cannot be told: the tree could not be read, or no list holds obj at all. Unigram 13.3
    reports some messages on the screen right under its window, without their list item and list
    (diagnostic reports from users, UnigramPlus 6.1.2)."""
    element = getattr(obj, "UIAElement", None)
    if element is None:
        return None
    in_a_list = False
    try:
        walker = UIAHandler.handler.baseTreeWalker
        for _i in range(max_depth + 1):
            if (element.CurrentAutomationId or "") == "Messages":
                return True
            if element.CurrentControlType == _UIA_ListControlTypeId:
                in_a_list = True
            element = walker.GetParentElement(element)
            if not element:
                break
    except Exception:
        return None
    return False if in_a_list else None


def _list_item_kind(obj, steps):
    """What a list item is, for chooseNVDAObjectOverlayClasses and the diagnostic report (NVDA+Shift+F1):
    None when the add-on leaves it alone (not focusable, or nameless and not a message), the automation id
    of its list for chat folders, tabs, chats and topics, "message", or "not a message".
    steps gets every check made, in order, as (what was checked, result)."""
    def step(label, value):
        steps.append((label, value))
        return value
    if not step("focusable", obj.isFocusable):
        return None
    parent = obj.parent
    # A message can still be nameless when NVDA meets it, so a nameless one is checked by its structure
    if not step("has a name", bool(obj.name)) and not step("message row", _is_message_row(obj, parent)):
        return None
    parent_id = step("parent automation id", parent.UIAAutomationId)
    if parent_id in ("ChatFolders", "Navigation", "ChatsList", "TopicList"):
        return parent_id
    if step("forum topic", (obj.name or "").startswith("forumTopic {")):
        # A forum topic cell (Unigram 12.x topic list) is not a message (from PR #18)
        return "not a message"
    list_id = step("holding list", _holding_list_automation_id(obj, parent))
    if list_id == "ScrollingHost":
        # The forum topic list, the settings and the stories look like the messages list,
        # but only the Messages list holds messages
        return "not a message"
    # The words that end the name of a sent or received message, in the add-on's language
    keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
    name = (obj.name or "")[-200:]
    if not (
        step("sent/received words", keywords[3] in name or keywords[2] in name)
        or step("message row", _is_message_row(obj, parent, list_id))
        # Older Unigram versions; a message outside the screen has no width here
        or step("wide list item parent", parent.role == Role.LISTITEM and _is_on_screen(parent) and parent.location.width > 800)
    ):
        return "not a message"
    # Unigram 12.10.1+: Saved Messages topic rows also contain "Sent at"; only rows inside
    # a chat's "Messages" list are messages (from PR #18). None (cannot be told) keeps the old behavior.
    if step("inside Messages", _inside_messages(obj)) is False:
        return "not a message"
    return "message"


# The diagnostic report (NVDA+Shift+F1), which users send to the developer when the add-on
# does not recognize something, such as a message

def _report_exception():
    """The exception being handled, as "file:line function" lines and the error. Without the folders,
    which hold the user's Windows name."""
    error_type, error, tb = sys.exc_info()
    lines = ["%s:%d %s" % (os.path.basename(frame.filename), frame.lineno, frame.name) for frame in traceback.extract_tb(tb)]
    lines.append("%s: %s" % (error_type.__name__, error))
    return "\n".join(lines)


def _report_read(read):
    """read(), or the name of the error it raised: the report shows what it can and never fails on one value."""
    try:
        return read()
    except Exception as e:
        return "<%s>" % type(e).__name__


def _report_clip(text, limit=60, from_end=False):
    """text cut to limit characters, with the number of the cut-off ones. A message's own text is not
    copied whole into the report. repr shows invisible characters, such as direction marks, which can
    keep a keyword from matching."""
    if not isinstance(text, str):
        return repr(text)
    if len(text) <= limit:
        return repr(text)
    if from_end:
        return "[%d characters left out]...%r" % (len(text) - limit, text[-limit:])
    return "%r...[%d characters left out]" % (text[:limit], len(text) - limit)


def _report_control_type(control_type):
    """UIA control type id -> its name, such as 50007 -> "ListItem"."""
    names = getattr(_report_control_type, "names", None)
    if names is None:
        names = {}
        for attr in dir(UIAHandler):
            if attr.startswith("UIA_") and attr.endswith("ControlTypeId"):
                names[getattr(UIAHandler, attr)] = attr[4:-len("ControlTypeId")]
        _report_control_type.names = names
    return names.get(control_type, str(control_type))


def _report_uia_element(element):
    rect = _report_read(lambda: element.CurrentBoundingRectangle)
    return "%s, class %r, id %r, name %s, rectangle %s, focusable %s, offscreen %s" % (
        _report_control_type(_report_read(lambda: element.CurrentControlType)),
        _report_read(lambda: element.CurrentClassName),
        _report_read(lambda: element.CurrentAutomationId),
        _report_clip(_report_read(lambda: element.CurrentName)),
        _report_read(lambda: (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)),
        _report_read(lambda: bool(element.CurrentIsKeyboardFocusable)),
        _report_read(lambda: bool(element.CurrentIsOffscreen)),
    )


def _report_checks(steps):
    lines = []
    for label, value in steps:
        if label == "error":
            lines.extend("    " + line for line in str(value).rstrip().splitlines())
        else:
            lines.append("    %s: %r" % (label, value))
    return lines


def _diagnostic_report(app, obj):
    """A text report about obj (the focus): what UnigramPlus decided about it and why, its UIA ancestors
    and its children."""
    lines = []
    add = lines.append
    add("UnigramPlus diagnostic report")
    windows = _report_read(lambda: "%d.%d.%d" % tuple(sys.getwindowsversion()[:3]))
    add("UnigramPlus %s, NVDA %s, Unigram %s, Windows %s" % (
        _report_read(lambda: addonHandler.getCodeAddon().version),
        _report_read(lambda: __import__("buildVersion").version),
        _report_read(lambda: app.productVersion), windows))
    lang = conf.get("lang")
    keywords = keywordsInMessages.get(lang, keywordsInMessages["en"])
    add("Language: UnigramPlus %r, NVDA %r. Words of a sent and of a received message: %r, %r" % (
        lang, _report_read(languageHandler.getLanguage), keywords[2], keywords[3]))
    add("")
    add("Focused element")
    add("  UnigramPlus treats it as a message: %s" % ("yes" if isinstance(obj, Message_list_item) else "no"))
    add("  NVDA classes: %s" % ", ".join(cls.__name__ for cls in type(obj).__mro__[:10]))
    role = _report_read(lambda: obj.role)
    add("  role %s, states %s" % (getattr(role, "name", role), _report_read(
        lambda: ", ".join(sorted(getattr(state, "name", str(state)) for state in obj.states)))))
    add("  UIA class %r, automation id %r, location %s" % (
        _uia_class_name(obj), _report_read(lambda: obj.UIAAutomationId), _report_read(lambda: tuple(obj.location or ()))))
    name = _report_read(lambda: obj.name or "")
    add("  name: %s" % _report_clip(name, 120, from_end=True))
    if isinstance(name, str):
        end = name[-200:]
        languages = [code for code, words in sorted(keywordsInMessages.items()) if words[2] in end or words[3] in end]
        add("  languages whose sent/received words the name has: %s" % (", ".join(languages) or "none"))
    checks = getattr(obj, "_unigramplus_list_item_checks", None)
    if checks is not None:
        add("  checks when NVDA created it:")
        lines.extend(_report_checks(checks))
    if role == Role.LISTITEM:
        steps = []
        try:
            steps.append(("result", _list_item_kind(obj, steps)))
        except Exception:
            steps.append(("error", _report_exception()))
        add("  the same checks now:")
        lines.extend(_report_checks(steps))
    parent = _report_read(lambda: obj.parent)
    if parent is not None and not isinstance(parent, str):
        parent_role = _report_read(lambda: parent.role)
        add("  parent: role %s, UIA class %r, automation id %r, location %s" % (
            getattr(parent_role, "name", parent_role), _uia_class_name(parent),
            _report_read(lambda: parent.UIAAutomationId), _report_read(lambda: tuple(parent.location or ()))))
    add("")
    add("UIA ancestors, nearest first")
    element = getattr(obj, "UIAElement", None)
    walker = _report_read(lambda: UIAHandler.handler.baseTreeWalker)
    for depth in range(1, 21):
        element = _report_read(lambda: walker.GetParentElement(element)) if element is not None else None
        if not element or isinstance(element, str):
            if isinstance(element, str): add("  %s" % element)
            break
        add("  %d. %s" % (depth, _report_uia_element(element)))
    add("")
    add("Children")
    children = _report_read(lambda: obj.children or [])
    if isinstance(children, str):
        add("  %s" % children)
        children = []
    for child in children[:25]:
        child_role = _report_read(lambda: child.role)
        add("  %s, UIA class %r, automation id %r, name %s" % (
            getattr(child_role, "name", child_role), _uia_class_name(child),
            _report_read(lambda: child.UIAAutomationId), _report_clip(_report_read(lambda: child.name), 40)))
    if len(children) > 25:
        add("  and %d more" % (len(children) - 25))
    return "\n".join(lines)


# Running a context menu command (Enter = Reply, Backspace = Edit, Alt+F, ...), from PR #18
_CONTEXT_MENU_STEP_DELAY_MS = 20
_CONTEXT_MENU_NAVIGATION_DELAY_MS = 250
_CONTEXT_MENU_NAVIGATION_LIMIT = 10
_CONTEXT_MENU_OPEN_TIMEOUT_MS = 10000
_CONTEXT_MENU_ACTIVITY_TIMEOUT_MS = 3000


def _walk_bounded_descendants(root, max_nodes=20):
    try: pending = list(root.children or ())
    except Exception: pending = []
    visited = 0
    while pending and visited < max_nodes:
        node = pending.pop(0)
        visited += 1
        yield node
        try: pending.extend(node.children or ())
        except Exception: pass


def _menu_item_has_icon(item, icons):
    """icons is a tuple of glyphs; the glyph can be the item's first child or nested deeper."""
    for node in (item, *_walk_bounded_descendants(item)):
        try: name = str(node.name or "")
        except Exception: continue
        if name and any(icon and icon in name for icon in icons):
            return True
    return False


def _find_context_menu_command(obj, icons):
    """Returns (command item or None, siblings of the focused item)."""
    try:
        parent = obj.parent
        siblings = list(parent.children or ()) if parent is not None else []
    except Exception:
        return None, []
    for item in siblings:  # the 5.4 rule: the glyph is the item's first child
        first_child = _relative(item, "firstChild")
        if first_child is not None and getattr(first_child, "name", None) in icons:
            return item, siblings
    for item in siblings:  # current templates can nest the glyph deeper
        if _menu_item_has_icon(item, icons):
            return item, siblings
    return None, siblings


# The "3 / 10" counter next to the chat's message search field (from PR #18)
_SEARCH_RESULT_COUNTER_RE = re.compile(r"^\s*(\d+)\s*/\s*(\d+)\s*$")
_SEARCH_RESULT_COUNTER_SIBLING_LIMIT = 6


def _parse_search_result_counter(obj):
    """Returns (current, total) for Unigram's search counter UIA object."""
    try:
        text = obj.name or obj.value or ""
    except Exception:
        return None
    match = _SEARCH_RESULT_COUNTER_RE.fullmatch(str(text))
    if not match:
        return None
    return tuple(map(int, match.groups()))


# Selection mode of messages (from PR #18)
_MESSAGE_SELECTION_BAR_AUTOMATION_IDS = ("ButtonForward", "ButtonReport")
_SELECTION_POLL_DELAY_MS = 50
_SELECTION_POLL_LIMIT = 10
# TreeScope_Children from UIAutomationClient.h
_TreeScope_Children = getattr(UIAHandler, "TreeScope_Children", 2)


def _is_message_selection_bar_shown(messages):
    """The chat's selection bar (Forward / Report buttons next to the message list) exists only in
    selection mode: Unigram collapses it otherwise, and a collapsed element has no UIA element."""
    try:
        handler = UIAHandler.handler
        client = handler.clientObject
        parent = handler.baseTreeWalker.GetParentElement(messages.UIAElement)
        if not parent:
            return False
        condition = None
        for automation_id in _MESSAGE_SELECTION_BAR_AUTOMATION_IDS:
            button = client.CreatePropertyCondition(_UIA_AutomationIdPropertyId, automation_id)
            condition = button if condition is None else client.CreateOrCondition(condition, button)
        return bool(parent.FindFirst(_TreeScope_Children, condition))
    except Exception:
        return False


def _album_item_has_title(item):
    """A song or a file in an album has a "Title" (since Unigram 13.0 inside the item's "Button");
    a photo or a video has none."""
    first_child = _relative(item, "firstChild")
    nodes = (item, first_child) if getattr(first_child, "UIAAutomationId", "") == "Button" else (item,)
    for node in nodes:
        try:
            if any(getattr(child, "UIAAutomationId", "") == "Title" for child in node.children or ()):
                return True
        except Exception:
            pass
    return False


def _is_inside(obj, ancestor, max_depth=4):
    """Whether obj is ancestor or lies in it. Raw UIA parent walk."""
    element = getattr(obj, "UIAElement", None)
    target = getattr(ancestor, "UIAElement", None)
    if element is None or target is None:
        return False
    try:
        client = UIAHandler.handler.clientObject
        walker = UIAHandler.handler.baseTreeWalker
        for _i in range(max_depth + 1):
            if client.CompareElements(element, target):
                return True
            element = walker.GetParentElement(element)
            if not element:
                return False
    except Exception:
        pass
    return False


# Parts of a message that hold its text. Unigram 12.7 renamed the poll question "Question" to "QuestionText";
# "RecognizedText" is a voice message converted to text.
_MESSAGE_TEXT_AUTOMATION_IDS = ("TextBlock", "Message", "Question", "QuestionText", "RecognizedText")


def _message_text(obj):
    """All text parts of a message joined (from PR #18), or "" when the message has no text."""
    texts = []
    try: children = obj.children
    except Exception: children = []
    for item in children:
        try:
            if item.UIAAutomationId not in _MESSAGE_TEXT_AUTOMATION_IDS: continue
            text = (item.name or "").strip().replace("\u200d", "")
        except Exception:
            continue
        if text and text not in texts:
            texts.append(text)
    return "\n\n".join(texts)


class Audio_and_video_button:
    def script_enter(self, gesture):
        gesture.send()
        if self.UIAAutomationId == "Audio": new_name = self.next.name if self.next else self.name
        elif self.UIAAutomationId == "Video": 
            # TRANSLATORS: Status message when camera is turned on
            glyph = getattr(_relative(self, "firstChild"), "name", "")
            new_name = _("Camera on") if glyph == "\ue964" else _("Camera off") if glyph == "\ue963" else self.name
        def spechState(): message(new_name)
        core.callLater(100, spechState)
    
    def initOverlayClass(self):
        self.bindGesture("kb:Enter", "enter")


class Message_list_item(ListItem):
    selected_media = -1
    media = None
    list_media = []
    UIAAutomationId = "Message_item"
    scriptCategory = "UnigramPlus"
    last_part_in_message = None
    index_last_part_in_message = 0

    @script(
        # TRANSLATORS: Input help message for announcing the original message that was replied to
        description=_("Announce the original message, the message that was replied to"),
        gesture="kb:leftArrow"
    )
    def script_voice_answer(self, gesture):
        if self.selected_media > 0:
            self.script_next_media(gesture, True)
            return
        answer = next((item for item in self.children if item.UIAAutomationId == "Reply"), None)
        if answer and answer.name == "":
            answer = answer.firstChild
        if scriptHandler.getLastScriptRepeatCount() == 0 and answer: message(answer.name)
        elif scriptHandler.getLastScriptRepeatCount() == 1 and answer: answer.doAction()

    @script(
        # TRANSLATORS: Input help message for showing message text in a popup window
        description=_("Show message text in popup window"),
        gesture="kb:ALT+C"
    )
    def script_show_text_message(self, gesture):
        text = _message_text(self)
        if not text:
            # TRANSLATORS: Message spoken when a message doesn't contain text
            message(_("This message does not contain text"))
            return
        # TRANSLATORS: Title for popup window showing message text
        TextWindow(text, _("message text"), readOnly=False)

    @script(
        # TRANSLATORS: Input help message for opening comments
        description=_("Open comments"),
        gesture="kb:control+ALT+C"
    )
    def script_openComentars(self, gesture):
        targetButton = next((item for item in reversed(self.children) if item.role == Role.LINK and item.UIAAutomationId == "Thread"), False)
        if targetButton:
            # Save the current message to return focus later
            self.appModule.last_message_before_comments = self
            self.appModule.comments_message_index = self.positionInfo["indexInGroup"] if hasattr(self, "positionInfo") and "indexInGroup" in self.positionInfo else None
            self.appModule.comments_message_text = self.name.split('\n')[0][:100] if self.name else None
            self.appModule.comments_message_caret_position = self.appModule.get_caret_position() if hasattr(self.appModule, 'get_caret_position') else None
            targetButton.doAction()
        else: 
            # TRANSLATORS: Message spoken when button to open comments is not found
            message(_("Button to open comments not found"))

    @script(
        # TRANSLATORS: Input help message for editing a message
        description=_("Edit message"),
        gesture="kb:backspace"
    )
    def script_edit_message(self, gesture):
        if self.appModule._is_message_selection_mode(self):
            # In selection mode the menu has no Edit command
            gesture.send()
            return
        self.appModule.activate_option_for_menu((icons_from_context_menu["edit"]), "Messages")
    
    @script(
        # TRANSLATORS: Input help message for replying to a message
        description=_("Reply to message"),
        gesture="kb:enter"
    )
    def script_reply_to_message(self, gesture):
        if self.appModule._is_message_selection_mode(self):
            # In selection mode Enter selects or unselects the message, as Space does in Unigram
            self.appModule._toggle_selection(self)
            return
        self.appModule.activate_option_for_menu((icons_from_context_menu["reply"]), "Messages")

    def event_stateChange(self):
        pending = self.appModule._selection_toggle
        if pending and pending["object"] == self:
            # The new state is announced by _report_selection
            return
        super().event_stateChange()

    def script_next_message(self, gesture):
        parent = self.parent
        # Only the last message's list item has no next one. A message that Unigram reports right under
        # its window (see _inside_messages) has no list item, and Down stays Unigram's own there.
        if parent is None or parent.role != Role.LISTITEM or parent.next: gesture.send()
        else: self.appModule.script_moveFocusToTextMessage(gesture)

    @staticmethod
    def _album_item_name(obj):
        """Photo, video, or a file's/song's title (from PR #18). Since Unigram 13.0 the item's only
        child is its "Button"; a video holds an "Overlay" download button inside it, a file or song a "Title"."""
        first_child = _relative(obj, "firstChild")
        first_child_id = getattr(first_child, "UIAAutomationId", "")
        # TRANSLATORS: Label for photo media type
        if first_child_id == "Subtitle": return _("Photo")
        # TRANSLATORS: Label for video media type
        if first_child_id == "Texture": return _("Video")
        parts = []
        for node in ((obj, first_child) if first_child_id == "Button" else (obj,)):
            try: parts.extend(node.children or ())
            except Exception: pass
        for item in parts:
            try:
                if item.UIAAutomationId == "Title" and item.name: return item.name
            except Exception: pass
        if first_child_id == "Button":
            ids = {getattr(item, "UIAAutomationId", "") for item in parts}
            return _("Video") if "Overlay" in ids else _("Photo")
        # TRANSLATORS: Generic label for media without specific type
        return _("Media")

    def script_next_media(self, gesture, revers=False):
        self.list_media = self.list_media or [item for item in self.children if item.role == Role.LISTITEM]
        obj = None
        if revers:
            self.selected_media -= 1
            obj = self.list_media[self.selected_media]
        elif self.selected_media < len(self.list_media)-1:
            self.selected_media += 1
            obj = self.list_media[self.selected_media]
        if not obj: return
        self.media = obj
        name = self._album_item_name(obj)
        message(name)
        navigator = _relative(obj, "simpleFirstChild")
        if navigator: api.setNavigatorObject(navigator)

    @script(
        # TRANSLATORS: Input help message for announcing message time and reactions
        description=_("Announces the time a message was sent or received, as well as a list of reactions. Double-clicking toggles the announcement mode for this information."),
        gesture="kb:ALT+W"
    )
    def script_toggle_sounding_message_information(self, gesture):
        if scriptHandler.getLastScriptRepeatCount() == 0:
            message(self.last_part_in_message)
        elif scriptHandler.getLastScriptRepeatCount() == 1:
            conf.set("announce_endthe_message", not conf.get("announce_endthe_message"))
            if conf.get("announce_endthe_message"): 
                # TRANSLATORS: Message spoken when announcement of message time and reactions is enabled
                message(_("Announcement of message time and reactions is enabled."))
            else: 
                # TRANSLATORS: Message spoken when announcement of message time and reactions is disabled
                message(_("Announcement of message time and reactions is disabled."))

    def parse_name(self):
        """Reads from the name the parts the add-on works with: who sent the message and where its
        time and read state begin. Read again on focus when the message had no name yet when NVDA met it."""
        keywords = self.keywords
        name = self.name or ""
        index = name.find(keywords[2])
        index = index if index != -1 else name.find(keywords[3])
        # Without the time marker find() gives -1, which used to cut the last character off the message
        if index < 0: index = 0
        self.index_last_part_in_message = index
        self.last_part_in_message = name[index:] if index else ""
        end_text = name[-200:]
        self.sender_message = "received" if keywords[3] in end_text else "send" if keywords[2] in end_text else ""
        self.end_text = end_text

    def initOverlayClass(self):
        try:
            self.positionInfo = self.parent.positionInfo
        except Exception:
            # A recycled container can briefly have no parent; an exception here would lose the object
            pass
        self.states.discard(State.SELECTABLE)
        self.keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
        self.parse_name()

        if conf.get("action_when_pressing_up_arrow_in_text_field") == "to_messages":
            self.bindGesture("kb:downArrow", "next_message")

    __gestures = {
        "kb:ALT+C": "show_text_message",
        "kb:rightArrow": "next_media",
        "kb:leftArrow": "voice_answer",
        "kb:backspace": "edit_message",
        "kb:enter": "reply_to_message",
    }


class Saved_items:
    # store frequently used window elements in cache for faster access
    _items = {}

    @staticmethod
    def _get_current_window_handle():
        """Return the active window handle when focus represents a normal window.
        On a secure desktop (e.g. a UAC prompt) the focus has no usable window handle,
        which used to raise in the background checks."""
        try:
            window_handle = getattr(api.getFocusObject(), "windowHandle", None)
        except Exception:
            return None
        if isinstance(window_handle, bool) or not isinstance(window_handle, int) or window_handle <= 0:
            return None
        return window_handle

    def get(self, key):
        window_handle = self._get_current_window_handle()
        if window_handle is None:
            return False
        try: return self._items[window_handle][key]
        except: return False
    def save(self, key, obj):
        window_handle = self._get_current_window_handle()
        if window_handle is None:
            return
        if window_handle not in self._items: self._items[window_handle] = {}
        self._items[window_handle][key] = obj


class _BackgroundPoller:
    """Runs the add-on's recurring UIA sampling off NVDA's main loop (taken from PR #18).

    NVDA's main loop also drives speech, braille and keyboard handling, so a UIA
    read issued from core.callLater blocks all of them until Unigram answers.
    Sampling therefore happens on one shared daemon thread, while every
    announcement is handed back to the main thread through queueHandler.

    One shared worker replaces the old "a fresh threading.Timer per sample"
    approach, so a 0.3 second poll no longer creates three threads a second.
    """
    _lock = threading.RLock()
    _wakeup = threading.Event()
    _thread = None
    _jobs = {}  # key -> [due monotonic time, callback]

    @classmethod
    def schedule(cls, key, delay, callback):
        """Runs callback on the poller thread after delay seconds.
        A job with the same key that has not run yet is replaced."""
        with cls._lock:
            cls._jobs[key] = [time.monotonic() + max(0.0, delay), callback]
            if cls._thread is None or not cls._thread.is_alive():
                cls._thread = threading.Thread(
                    target=cls._run,
                    name="UnigramPlusPoller",
                    daemon=True,
                )
                cls._thread.start()
        cls._wakeup.set()

    @classmethod
    def cancel(cls, key):
        with cls._lock:
            cls._jobs.pop(key, None)
        cls._wakeup.set()

    @classmethod
    def _run(cls):
        while True:
            # Clear before reading the queue: a job added from now on always
            # either shows up below or sets the event again before the wait.
            cls._wakeup.clear()
            with cls._lock:
                if not cls._jobs:
                    cls._thread = None
                    return
                now = time.monotonic()
                due = [
                    (key, job[1])
                    for key, job in cls._jobs.items()
                    if job[0] <= now
                ]
                for key, _callback in due:
                    cls._jobs.pop(key, None)
                if due:
                    timeout = 0
                else:
                    timeout = max(0.01, min(job[0] for job in cls._jobs.values()) - now)
            for key, callback in due:
                try:
                    callback()
                except Exception:
                    try: log.debugWarning("UnigramPlus background poll %r failed" % (key,), exc_info=True)
                    except Exception: pass
            if not due:
                cls._wakeup.wait(timeout)


class Periodic_check:
    """Base for periodic checks of Unigram's state.
    tick() runs on the shared background thread (_BackgroundPoller), so a slow answer
    from Unigram does not hold up NVDA's main loop. Anything spoken from tick() must be
    handed to the main thread with queueHandler.queueFunction.
    Each start cancels the previous chain of checks, so two chains never run in parallel."""
    active = False
    pouse = False
    interval = .5
    _generation = 0

    @classmethod
    def tick(cls):
        """Performs one check. Returns True to schedule the next check."""
        raise NotImplementedError

    @classmethod
    def start_ticking(cls):
        cls.stop_ticking()
        cls._schedule(cls._generation)

    @classmethod
    def stop_ticking(cls):
        _BackgroundPoller.cancel(cls._job_key(cls._generation))
        cls._generation += 1

    @classmethod
    def _job_key(cls, generation):
        # Each chain has its own key, so a check of an old chain that is still running
        # cannot replace the scheduled job of a new chain
        return "%s:%d" % (cls.__name__, generation)

    @classmethod
    def _schedule(cls, generation):
        _BackgroundPoller.schedule(cls._job_key(generation), cls.interval, lambda: cls._run_tick(generation))

    @classmethod
    def _run_tick(cls, generation):
        if generation != cls._generation or not cls.active or cls.pouse: return
        try:
            keep_going = cls.tick()
        except Exception:
            log.debugWarning("Error in %s.tick, pausing until the next focus change" % cls.__name__, exc_info=True)
            # event_gainFocus resumes the check when the focus moves in the Unigram window
            cls.pouse = True
            return
        if keep_going and generation == cls._generation: cls._schedule(generation)


class Title_change_tracking(Periodic_check):
    interval = .5
    saved_items = False
    @classmethod
    def tick(cls):
        title = cls.saved_items.get("profile name")
        if not title or not title.isInForeground:
            cls.pouse = True
            return False
        last_profile_name = cls.saved_items.get("last profile name") or ("",)
        if title.childCount > 1 and title.lastChild.name != last_profile_name[-1]:
            if title.firstChild.name == last_profile_name[0]:
                # Announce changes only if these changes are not related to switching to another chat
                text = title.lastChild.name
                queueHandler.queueFunction(queueHandler.eventQueue, message, text)
            new_title = [item.name for item in title.children]
            cls.saved_items.save("last profile name", new_title)
        return True
    @classmethod
    def toggle(cls, saved_items=False):
        if not conf.get("automatically announce activity in chats") or not saved_items:
            cls.saved_items = saved_items
            cls.active = True
            cls.pouse = False
            conf.set("automatically announce activity in chats", True)
            cls.start_ticking()
            return True
        else:
            cls.active = False
            cls.stop_ticking()
            conf.set("automatically announce activity in chats", False)
            return False
    @classmethod
    def restore(cls, saved_items=False):
        cls.pouse = False
        cls.active = True
        cls.saved_items = saved_items
        cls.saved_items.save("last profile name", None)
        cls.start_ticking()


class Chat_update(Periodic_check):
    interval = .3
    app = False
    @classmethod
    def tick(cls):
        try : last_message = cls.app.getMessagesElement().lastChild
        except: last_message = False
        if not last_message or not last_message.isInForeground:
            cls.pouse = True
            return False
        # The first item is the name of the chat in which the last message was recorded
        # The second item is the message index
        last_saved_message = cls.app.saved_items.get("last message") or ("", "")
        # If there is a problem getting the message index, skip this check and wait for the next one.
        # positionInfo is a live UIA read, so it is sampled once per check instead of five times.
        try:
            position_info = last_message.positionInfo
            index_in_group = position_info["indexInGroup"]
            similar_items_in_group = position_info["similarItemsInGroup"]
        except:
            return True
        if index_in_group != last_saved_message[1] and index_in_group == similar_items_in_group:
            try:
                title = cls.app.saved_items.get("profile name").firstChild.name
            except:
                title = False
            keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
            if ((title == last_saved_message[0]) or not title) and keywords[3] in last_message.name[-60:]:
                text = cls.app.action_message_focus(last_message.firstChild)
                queueHandler.queueFunction(queueHandler.eventQueue, message, text)
            try:
                cls.app.saved_items.save("last message", (title, index_in_group))
            except: pass
        return True
    @classmethod
    def toggle(cls, app=False):
        if not conf.get("automatically announce new messages") or not app:
            cls.active = True
            cls.pouse = False
            conf.set("automatically announce new messages", True)
            cls.app = app
            cls.start_ticking()
            return True
        else:
            cls.active = False
            cls.stop_ticking()
            conf.set("automatically announce new messages", False)
            return False
    @classmethod
    def restore(cls, app=False):
        cls.pouse = False
        cls.active = True
        cls.app = app
        cls.app.saved_items.save("last message", None)
        cls.start_ticking()


class Typing_sound_tracking(Periodic_check):
    """Plays Typing.wav in a loop while the other side is typing, recording or sending something
    in the open chat (taken from PR #18). Unigram shows this in the status line under the chat name.
    The sound stops when the status line changes back, when Unigram leaves the foreground
    and when the setting is turned off."""
    interval = .3
    app = False
    is_playing = False
    # The chat title is looked up again at most this often while it is not on screen,
    # for example while no chat is open
    _TITLE_SEARCH_INTERVAL = 2.0
    _last_title_search = 0.0

    @classmethod
    def _is_typing(cls, status_text):
        text = (status_text or "").lower()
        return any(keyword in text for keyword in typing_keywords)

    @classmethod
    def start_sound(cls):
        # active is checked because stop() may run on the main thread while a check is running
        if cls.is_playing or not cls.active: return
        cls.is_playing = True
        try: winsound.PlaySound(baseDir + "Typing.wav", winsound.SND_ASYNC | winsound.SND_LOOP)
        except Exception: cls.is_playing = False

    @classmethod
    def stop_sound(cls):
        if not cls.is_playing: return
        cls.is_playing = False
        try: winsound.PlaySound(None, 0)
        except Exception: pass

    @classmethod
    def _chat_title(cls):
        title = cls.app.saved_items.get("profile name")
        if _is_on_screen(title): return title
        # The title is cached when NVDA meets it, which does not happen when the chat is
        # opened from the chat list with Enter, so it is also searched for here
        now = time.monotonic()
        if now - cls._last_title_search < cls._TITLE_SEARCH_INTERVAL: return None
        cls._last_title_search = now
        return cls.app.find_chat_title()

    @classmethod
    def tick(cls):
        try:
            if getattr(api.getFocusObject(), "appModule", None) is not cls.app:
                # Unigram is no longer in the foreground; event_gainFocus resumes the check
                cls.stop_sound()
                cls.pouse = True
                return False
            title = cls._chat_title()
            status_text = title.lastChild.name if title and title.childCount > 1 else ""
            if cls._is_typing(status_text): cls.start_sound()
            else: cls.stop_sound()
        except Exception:
            # _run_tick pauses the check, so the sound must not keep looping
            cls.stop_sound()
            raise
        return True

    @classmethod
    def restore(cls, app):
        """Starts the check, or resumes it after a pause."""
        cls.pouse = False
        cls.active = True
        cls.app = app
        cls.start_ticking()

    @classmethod
    def stop(cls):
        cls.active = False
        cls.stop_ticking()
        cls.stop_sound()


class EditableText(editableText.EditableText):

    def script_caret_moveByLine(self, gesture):
        if gesture.mainKeyName != "upArrow":
            return super().script_caret_moveByLine(gesture)
        info = None
        try:
            info = self.makeTextInfo(textInfos.POSITION_ALL)
        except Exception:
            pass
        if info and info.text == "":
            if conf.get("action_when_pressing_up_arrow_in_text_field") == "to_messages":
                self.appModule.script_toLastMessage(None)
            else: message("")
            return
        return super().script_caret_moveByLine(gesture)


class AppModule(appModuleHandler.AppModule):
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.saved_items = Saved_items()
        if conf.get("automatically announce new messages") and not Chat_update.active: Chat_update.restore(self)
        if conf.get("automatically announce activity in chats") and not Title_change_tracking.active: Title_change_tracking.restore(self.saved_items)
        if conf.get("play_typing_sound"): Typing_sound_tracking.restore(self)
        self.app_version = self.productVersion
        # assign hotkeys for the function of reading messages by numbering
        for i in range(10): self.bindGesture("kb:NVDA+control+%d" % i, "reviewRecentMessage")
        self.last_message_before_comments = None
        self.comments_message_index = None
        self.comments_message_text = None
        self.comments_message_caret_position = None
        self.last_chat_title = None
        self.comments_closed = False
        # Posljednji izgovoreni naslov razgovora
        self.last_spoken_chat_title = None
        # Flag za preskakanje izgovora prilikom premotavanja
        self.skip_slider_announcement = False

    def terminate(self):
        # Unigram was closed or NVDA is exiting: the typing sound must not keep looping
        if Typing_sound_tracking.app is self: Typing_sound_tracking.stop()
        super().terminate()

    scriptCategory = "UnigramPlus"
    profile_panel_element = False
    isDelete = False
    isOpenProfile = False
    isSkipName = 0
    isRecord = False
    execute_context_menu_option = False
    is_exit_from_media = False
    keys = {
        "upArrow": KeyboardInputGesture.fromName("upArrow"),
        "downArrow": KeyboardInputGesture.fromName("downArrow"),
        "fixed_downArrow": KeyboardInputGesture.fromName("shift+downArrow"),
        "Applications": KeyboardInputGesture.fromName("Applications"),
        "escape": KeyboardInputGesture.fromName("escape"),
        "space": KeyboardInputGesture.fromName("space"),
        "delete": KeyboardInputGesture.fromName("delete"),
    }


    def getMessagesElement(self):
        obj = self.saved_items.get("messages")
        if not obj or not obj.location or not obj.location.width:
            obj = next((item for item in self.getElements() if item.UIAAutomationId == "Messages"), None)
            if obj: self.saved_items.save("messages", obj)
        return obj

    def getChatsListElement(self):
        targetList = self.saved_items.get("chats")
        if targetList and targetList.location and targetList.location.width: return targetList
        version = _version_tuple(self.productVersion)
        # An unknown version is treated as a new one
        if version is None or version >= (11, 2, 13, 0):
            targetList = next((item for item in self.getElements() if item.role == Role.LIST and item.UIAAutomationId == "ChatsList"), False)
        else:
            targetList = next((item for item in reversed(self.getElements()) if item.role == Role.TABCONTROL and item.UIAAutomationId == "rpMasterTitlebar"), False)
            if not targetList: return False
            targetList = next((item for item in targetList.firstChild.children if item.role == Role.LIST and item.UIAAutomationId == "ChatsList"), False)
        if targetList: self.saved_items.save("chats", targetList)
        return targetList

    def getElements(self):
        container = _get_elements_container()
        if not container: return []
        try: return _flatten_wrappers(container.children)
        except Exception: return []

    def find_chat_title(self):
        """Returns the title of the open chat (the chat name and its status line) or None, and caches it."""
        title = next((item for item in self.getElements() if item.role == Role.BUTTON and item.UIAAutomationId == "Profile"), None)
        if title: self.saved_items.save("profile name", title)
        return title


    def get_settings_panel(self):
        settings_panel = next((item for item in self.getElements() if item.role in (Role.PANE, Role.LIST) and item.UIAAutomationId in ("ScrollingHost", "List", "") and (_relative(item, "previous", "UIAAutomationId") == "DetailHeaderPresenter" or (_is_on_screen(item) and item.location.width > 320))), None)
        if not settings_panel: return False
        return next(( item for item in settings_panel.children if State.FOCUSABLE in item.states), settings_panel.firstChild)

    def get_contacts_list(self):
        try:
            dialog = next((item for item in self.getElements() if item.role == Role.DIALOG and item.firstChild.next.UIAAutomationId == "SearchField" and item.firstChild.next.next.role == Role.LIST and item.firstChild.next.next.UIAAutomationId == "ScrollingHost"), None)
            first_item = next((item for item in dialog.children if item.role == Role.LISTITEM), None)
            return first_item
        except Exception as e:
            return False

    def find_element_by_automation_id(self, automation_id, root=None):
        if root is None:
            root = _get_ui_root()
        return find_descendant_by_automation_id(root, automation_id)

    def _get_settings_page(self):
        """The settings page: the ScrollingHost pane that starts with the profile header (photo, Title, Identity)."""
        for item in self.getElements():
            try:
                if item.role != Role.PANE or item.UIAAutomationId != "ScrollingHost":
                    continue
            except Exception:
                continue
            if (_relative(item, "firstChild", "next", "UIAAutomationId") == "Title"
                    and _relative(item, "firstChild", "next", "next", "UIAAutomationId") == "Identity"):
                return item
        return None

    def get_settings_list(self):
        """Alt+1 in settings: the button inside the open category, or the first one (from PR #18).
        Unigram 13.0 focuses that button; the row itself cannot take the focus. "Navigation" is not
        searched from the window root: since 13.1 the Chats/Settings bar has the same id."""
        settings_page = self._get_settings_page()
        if not settings_page:
            return False
        try:
            categories = next((item for item in settings_page.children if item.UIAAutomationId == "Navigation"), None)
            if categories is None:
                categories = find_descendant_by_automation_id(settings_page, "Navigation")
            items = list(categories.children) if categories else []
            category = next((item for item in items if State.SELECTED in item.states), items[0] if items else None)
        except Exception:
            return False  # Unigram can rebuild the list while it is read
        return _relative(category, "firstChild") or False


    def is_message_object(self, obj):
        try:
            if obj.UIAAutomationId == "Message_item": return True
            else: return False
        except: return False

    @script(
        # TRANSLATORS: Input help message for changing voice message playback speed
        description=_("Increase/decrease the playback speed of voice messages"),
        gesture="kb:ALT+S"
    )
    def script_voiceMessageAcceleration(self, gesture):
        # Find the speed button
        elements = self.getElements()
        targetButton = next((item for item in elements if item.role == Role.BUTTON and item.UIAAutomationId == "SpeedButton"), False)
        if not targetButton and elements and elements[0].role == Role.WINDOW:
            targetButton = next((item for item in elements[0].children if item.role == Role.BUTTON and item.UIAAutomationId == "SpeedButton"), False)
        
        if not targetButton:
            # TRANSLATORS: Message spoken when nothing is playing
            message(_("Nothing is playing right now"))
            return
        
        # Focus and click the button
        targetButton.setFocus()
        targetButton.doAction()

    def get_audio_player_close_button(self):
        """The close button of the audio player (from PR #20).
        Current Unigram has no ShuffleButton to anchor on, and the close button has no
        automation id and a localized name, so it is found by its icon among the controls
        next to the player's PlaybackButton. Without a PlaybackButton no player is open."""
        for playback_button in find_all_descendants_by_automation_id(_get_ui_root(), "PlaybackButton"):
            try: siblings = playback_button.parent.children
            except Exception: continue
            for item in siblings:
                try:
                    if item.role == Role.BUTTON and not item.UIAAutomationId and item.firstChild and item.firstChild.name == icons_in_audio_player["close"]:
                        return item
                except Exception: pass
        return False

    @script(
        # TRANSLATORS: Input help message for closing audio player
        description=_("Close audio player"),
        gesture="kb:ALT+E"
    )
    def script_closingVoiceMessage(self, gesture, isMessage = True):
        targetButton = self.get_audio_player_close_button()
        if targetButton:
            lastFocus = api.getFocusObject()
            targetButton.doAction()
            lastFocus.setFocus()
            # TRANSLATORS: Message spoken when audio player is closed
            message(_("The audio player has been closed"))
        else: 
            # TRANSLATORS: Message spoken when nothing is playing
            message(_("Nothing is playing right now"))

    @script(
        # TRANSLATORS: Input help message for pausing voice messages
        description=_("Play/pause the voice message currently playing"),
        gesture="kb:ALT+P"
    )
    def script_pauseVoiceMessage(self, gesture):
        targetButton = next((item for item in self.getElements() if item.role == Role.BUTTON and item.UIAAutomationId == "PlaybackButton"), False)
        if targetButton:
            lastFocus = api.getFocusObject()
            targetButton.doAction()
            lastFocus.setFocus()
        else: 
            # TRANSLATORS: Message spoken when nothing is playing
            message(_("Nothing is playing right now"))

    # Playing and opening media with the space bar - AŽURIRANO
    # Selection mode of messages (from PR #18)
    _selection_toggle = None

    def _messages_list_of(self, obj):
        candidate = obj
        for _i in range(12):
            parent = _relative(candidate, "parent")
            if parent is None or parent is candidate:
                return None
            if getattr(parent, "UIAAutomationId", "") == "Messages":
                return parent
            candidate = parent
        return None

    def _is_message_selection_mode(self, obj):
        if _is_selected(obj):
            return True  # Unigram clears every selection when the mode ends
        messages = self._messages_list_of(obj)
        return bool(messages) and _is_message_selection_bar_shown(messages)

    def _toggle_selection(self, obj):
        """Selects or unselects the message the way Unigram does it, with Space
        (the UIA selection pattern does not reach Unigram's view model), then announces the new state."""
        pending = {"object": obj, "selected": _is_selected(obj), "polls": 0}
        self._selection_toggle = pending
        self.keys["space"].send()  # injected keys bypass NVDA's own Space script
        core.callLater(_SELECTION_POLL_DELAY_MS, self._report_selection, pending)

    def _report_selection(self, pending):
        if self._selection_toggle is not pending:
            return
        selected = _is_selected(pending["object"])
        if selected is not None and selected != pending["selected"]:
            self._selection_toggle = None
            message(State.SELECTED.displayString if selected else State.SELECTED.negativeDisplayString)
            return
        pending["polls"] += 1
        if pending["polls"] < _SELECTION_POLL_LIMIT:
            core.callLater(_SELECTION_POLL_DELAY_MS, self._report_selection, pending)
        else:
            self._selection_toggle = None

    # Unigram 13.3 presses a message's content itself on Space (from PR #18)
    _UNIGRAM_SPACE_VERSION = (13, 3)
    _MEDIA_BUTTON_IDS = ("Button", "Download")
    # Content that only holds a button has no UIA element of its own, so its texts sit beside the button
    # in the message: a round video's "Subtitle" (duration), a call's "TitleLabel"/"DateLabel".
    _TEXT_BESIDE_CONTENT_BUTTON_IDS = ("Subtitle", "TitleLabel", "DateLabel")

    def _unigram_presses_content_on_space(self):
        version = _version_tuple(self.productVersion)
        # An unknown version counts as a current one
        return version is None or version >= self._UNIGRAM_SPACE_VERSION

    @staticmethod
    def _media_button_opens_viewer(button):
        """A photo/video/GIF button is wide and holds no "Title" (a file or song does)."""
        try:
            if not button.UIAAutomationId or not (button.location and button.location.width > 150):
                return False
            return not any(child.UIAAutomationId == "Title" for child in button.children)
        except Exception:
            return False

    # After Space on a song or a file of an album (_space_on_message), the focus goes back to the message
    # and the navigator back to the item, so that Right/Left Arrow and Space go on through the album
    _album_return = None
    # How long a focus that Unigram moves into the item is still sent back
    _ALBUM_RETURN_TIMEOUT = 3.0

    def _handle_album_return(self, obj):
        """event_gainFocus while _album_return is pending. True when the focus event was consumed:
        the message gets back what its arrows went through and is not announced again."""
        pending = self._album_return
        if time.monotonic() > pending["deadline"]:
            self._album_return = None
            return False
        message_obj = pending["message"]
        if obj == message_obj:
            self._album_return = None
            # NVDA made a new object for the message
            obj.selected_media = pending["selected"]
            obj.list_media = pending["list"]
            obj.media = pending["media"]
            self.saved_items.save("last focus object", obj)
            # The name NVDA+Tab reads, as on any focus of a message
            try: obj.name = self.action_message_focus(obj)
            except Exception: log.debugWarning("Could not prepare the message name", exc_info=True)
            if pending["navigator"] is not None:
                api.setNavigatorObject(pending["navigator"])
            return True
        if _is_inside(obj, pending["media"]):
            message_obj.setFocus()
            return True
        # Something else, such as a dialog, got the focus: it stays there
        self._album_return = None
        return False

    def _space_on_message(self, obj, gesture):
        """Unigram 13.3+: Space goes to Unigram except where Unigram's Space does nothing."""
        media = getattr(obj, "media", None)  # album item chosen with Right/Left Arrow
        if media is not None:
            try: children = list(media.children)
            except Exception: children = []
            button = next((c for c in children if c.role in (Role.BUTTON, Role.LINK) and c.UIAAutomationId in self._MEDIA_BUTTON_IDS), None)
            if button is not None:
                # Unigram's Space does nothing on an album, so the chosen item is pressed
                if _album_item_has_title(media):
                    # A song or a file: Unigram moves the focus into it, where the arrows no longer go through the album
                    self._album_return = {
                        "message": obj, "media": media, "selected": obj.selected_media, "list": obj.list_media,
                        "navigator": api.getNavigatorObject(), "deadline": time.monotonic() + self._ALBUM_RETURN_TIMEOUT}
                    button.doAction()
                    obj.setFocus()
                else:
                    # A photo or a video opens the viewer
                    button.doAction()
                    self.is_exit_from_media = True
                return
        try: children = list(obj.children)
        except Exception: children = []
        ids = {getattr(child, "UIAAutomationId", "") for child in children}
        if ids.intersection(self._TEXT_BESIDE_CONTENT_BUTTON_IDS):
            # Round video message or call: Unigram 13.3's Space ignores these, press the button as before
            button = next((c for c in children if c.role == Role.BUTTON and c.UIAAutomationId in self._MEDIA_BUTTON_IDS), None)
            if button is not None:
                button.doAction()
                obj.setFocus()
                return
        content = next((c for c in children if c.role == Role.BUTTON and c.UIAAutomationId in self._MEDIA_BUTTON_IDS), None)
        if content is not None and self._media_button_opens_viewer(content):
            # Unigram does not restore the focus when the viewer closes, Escape does it (script_action_escape_key)
            self.is_exit_from_media = True
        gesture.send()

    def script_actionMediaInMessage(self, gesture):
        obj = api.getFocusObject()

        # Prekini govor prije izvršenja akcije da se spriječi ponovno čitanje
        speech.cancelSpeech()

        if self.is_message_object(obj):
            if self._is_message_selection_mode(obj):
                # Selection mode: Space selects or unselects the message instead of playing its media
                self._toggle_selection(obj)
                return
            if self._unigram_presses_content_on_space():
                self._space_on_message(obj, gesture)
                return

        # Check if we're in a list item that has a download button (in any list, not just profile)
        if obj.role == Role.LISTITEM:
            # Look for a download button in this list item
            download_button = next((child for child in obj.children if child.UIAAutomationId == "Button" and child.role == Role.BUTTON), None)
            if download_button:
                download_button.doAction()
                # Vrati fokus na originalni objekt bez kašnjenja
                obj.setFocus()
                return
        
        # Prilikom aktiviranja medija pritisakom na razmak, samo pošalji razmak
        # bez dodatnog vraćanja fokusa ili pokretanja timera
        gesture.send()

    @script(
        # TRANSLATORS: Input help message for moving focus to chat list
        description=_("Move focus to chat list"),
        gesture="kb:ALT+1"
    )
    def script_toChatList(self, gesture, arg = False):
        obj = api.getFocusObject()
        lastFocusChatElement = self.saved_items.get("last focused chat")
        if lastFocusChatElement and lastFocusChatElement.location and lastFocusChatElement.location.width:
            if obj == lastFocusChatElement: message(obj.name)
            else: lastFocusChatElement.setFocus()
            return
        try: targetList = self.getChatsListElement()
        except Exception: targetList = None
        if not targetList:
            settings_list = self.get_settings_list()
            if settings_list:
                settings_list.setFocus()
                return True
            if not arg:
                # TRANSLATORS: Message spoken when chat list is not found
                message(_("Chat list not found"))
            return
        if targetList.firstChild:
            targetList = targetList.firstChild
            if targetList.role == Role.BUTTON and targetList.next: targetList =  targetList.next
            if targetList.role and targetList.role == Role.LISTITEM:
                targetList.setFocus()
                return
        if not arg:
            # TRANSLATORS: Message spoken when chat list is empty
            message(_("Chat list is empty"))

    @script(
        # TRANSLATORS: Input help message for moving focus to last message
        description=_("Move focus to the last message in an open chat"),
        gesture="kb:ALT+2"
    )
    def script_toLastMessage(self, gesture):
        focusObj = api.getFocusObject()
        if self.is_message_object(focusObj):
            if focusObj.parent.next: KeyboardInputGesture.fromName("end").send()
            else: message(focusObj.name)
            return True
        obj = self.getMessagesElement()
        try:
            obj.lastChild.setFocus()
            KeyboardInputGesture.fromName("end").send()
        except Exception:
            if obj and not obj.lastChild:
                # TRANSLATORS: Message spoken when chat is empty
                message(_("This chat is empty"))
                return True
            first_thread = _relative(self.get_branch_list(), "firstChild")
            if first_thread:
                first_thread.setFocus()
                return
            profile_panel = self.get_profile_panel()
            if profile_panel:
                profile_panel.setFocus()
                return
            settings_panel = self.get_settings_panel()
            if settings_panel:
                settings_panel.setFocus()
                return
            # TRANSLATORS: Message spoken when no open chat is found
            message(_("No open chat"))

    @script(
        # TRANSLATORS: Input help message for moving focus to chat folders list
        description=_("Move focus to list of chat folders"),
        gesture="kb:ALT+4"
    )
    def script_to_tabs_folder(self, gesture):
        obj = self.saved_items.get("tabs folder")
        # tabs_folder_element is set only once NVDA has created a folder tab
        folders = getattr(self, "tabs_folder_element", None)
        if folders and _is_on_screen(obj):
            el = next((item for item in folders.children if State.SELECTED in item.states), None)
            if el: el.setFocus()
            else: 
                # TRANSLATORS: Message spoken when chat folder list is not found
                message(_("Chat folder list not found"))
        else:
            list = self.getChatsListElement()
            obj = _relative(list, "previous") if list else None
            if obj:
                self.saved_items.save("tabs folder", obj)
                el = next((item for item in obj.children if State.SELECTED in item.states), None)
                if el: el.setFocus()
                else: 
                    # TRANSLATORS: Message spoken when chat folder list is not found
                    message(_("Chat folder list not found"))
            else: 
                # TRANSLATORS: Message spoken when chat folder list is not found
                message(_("Chat folder list not found"))


    @staticmethod
    def _looks_like_topic_item(obj):
        """A ForumTopicCell has TitleLabel and TimeLabel children (and BriefText, UnreadBadge)."""
        ids = set()
        child = _relative(obj, "firstChild")
        for _i in range(30):
            if child is None: break
            ids.add(getattr(child, "UIAAutomationId", ""))
            child = _relative(child, "next")
        return "TitleLabel" in ids and "TimeLabel" in ids

    def get_branch_list(self):
        """The forum topic list (from PR #18)."""
        elements = self.getElements()
        # Older Unigram exposed the forum topic list directly as "TopicList"
        branch_list = next((item for item in elements if item.role == Role.LIST and item.UIAAutomationId == "TopicList"), False)
        if branch_list: return branch_list
        # Unigram 12.x: the ForumView is "TopicListPresenter" and the inner ListView is "ScrollingHost"
        presenter = next((item for item in elements if item.UIAAutomationId == "TopicListPresenter"), False)
        if presenter:
            branch_list = find_descendant_by_automation_id(presenter, "ScrollingHost")
            if branch_list is not None and branch_list.role == Role.LIST and _relative(branch_list, "firstChild"): return branch_list
        # A forum group opened from the chat list shows topic cells in a plain list
        for item in elements:
            try:
                if item.role != Role.LIST or item.UIAAutomationId == "ChatsList": continue
                first = item.firstChild
                if not first: continue
                if first.name and first.name.startswith("forumTopic {"): return item
                if first.role == Role.LISTITEM and self._looks_like_topic_item(first): return item
            except Exception: pass
        return False

    @script(
        # TRANSLATORS: Input help message for moving focus to threads list
        description=_("Move focus to the list of group threads"),
        gesture="kb:ALT+6"
    )
    def script_move_focus_to_list_threads(self, gesture):
        first_thread = _relative(self.get_branch_list(), "firstChild")
        if first_thread: first_thread.setFocus()
        else: 
            # TRANSLATORS: Message spoken when no list with threads is found
            message(_("No list with threads was found"))

    def get_profile_panel(self):
        list = self.profile_panel_element
        if not _is_on_screen(list):
            list = next((item for item in self.getElements() if (item.role == Role.LIST and item.UIAAutomationId == "ScrollingHost" and _relative(item, "firstChild", "UIAAutomationId") in ("Photo", "Segments")) or (item.role == Role.LINK and item.UIAAutomationId == "Photo" and _relative(item, "next", "UIAAutomationId") == "Title")), None)
        if not list:
            return False
        if list.UIAAutomationId == "Photo":
            # If the profile does not contain any tabs, then the focus is set to the profile photo
            return list
        self.profile_panel_element = list
        list2 = list.firstChild
        for i in range(15):
            if list2 is None: break
            if list2.role == Role.LIST:
                # Now we find the selected element to set focus on it
                return next((item for item in list2.children if State.SELECTED in item.states), list2.firstChild)
            else: list2 = _relative(list2, "next")
        return list.firstChild

    @script(
        # TRANSLATORS: Input help message for moving focus to open profile
        description=_("Move focus to open profile"),
        gesture="kb:ALT+5"
    )
    def script_to_open_prifile(self, gesture):
        profile_panel = self.get_profile_panel()
        if profile_panel: profile_panel.setFocus()
        else: 
            # TRANSLATORS: Message spoken when there is no open profile
            message(_("There is no open profile"))

    @script(
        # TRANSLATORS: Input help message for announcing profile name and status
        description=_("Announce the name and status of an open chat"),
        gesture="kb:ALT+T"
    )
    def script_read_prifile_name(self, gesture):
        if scriptHandler.getLastScriptRepeatCount() == 1:
            if Title_change_tracking.toggle(self.saved_items): 
                # TRANSLATORS: Message spoken when chat activity tracking is enabled
                message(_("Chat activity tracking is enabled"))
            else: 
                # TRANSLATORS: Message spoken when chat activity tracking is disabled
                message(_("Chat activity tracking is disabled"))
            return
        isGroupCall = False
        title = False
        obj = self.saved_items.get("profile name")
        if _is_on_screen(obj):
            title = obj
            message(obj.name)
        for item in self.getElements():
            if not title and item.role == Role.BUTTON and item.UIAAutomationId == "Profile":
                message(item.name)
                title = item
            elif item.role == Role.LINK and item.UIAAutomationId == "GroupCall": isGroupCall = getattr(_relative(item, "firstChild"), "name", "")
        if title:
            self.saved_items.save("profile name", title)
            if isGroupCall: message(isGroupCall)
        else: 
            # TRANSLATORS: Message spoken when no open chat is found
            message(_("No open chat"))

    @script(
        # TRANSLATORS: Input help message for moving focus to unread messages label
        description=_("Move focus to 'unread messages' label"),
        gesture="kb:ALT+3"
    )
    def script_goToTheLastUnreadMessage(self, gesture):
        messages = self.getMessagesElement()
        try: lastObj = messages.lastChild
        except:
            if not messages: 
                # TRANSLATORS: Message spoken when no open chat is found
                message(_("No open chat"))
            elif not messages.lastChild: 
                # TRANSLATORS: Message spoken when chat is empty
                message(_("This chat is empty"))
            return False
        targetButton = False
        for _step in range(500):
            if not lastObj: break
            if _relative(lastObj, "firstChild", "role") == Role.BUTTON and _relative(lastObj, "firstChild", "firstChild", "next", "name") == "\ue0e5":
                targetButton = lastObj
                break
            else: lastObj = _relative(lastObj, "previous")
        if targetButton: targetButton.setFocus()
        else: 
            # TRANSLATORS: Message spoken when there are no unread messages in chat
            message(_("There are no unread messages in this chat"))

    @script(
        # TRANSLATORS: Input help message for making calls
        description=_("Call if it's a contact, or enter a voice chat if it's a group"),
        gesture="kb:shift+alt+C"
    )
    def script_call(self, gesture):
        try: targetButton = next((item for item in self.getElements() if (item.role == Role.BUTTON and item.UIAAutomationId == "Call") or (item.role == Role.LINK and item.UIAAutomationId == "GroupCall") or (item.next and item.next.UIAAutomationId == "Audio" and item.firstChild and item.firstChild.UIAAutomationId == "TitleInfo") ), False)
        except: targetButton =False
        if targetButton: targetButton.doAction()
        else: 
            # TRANSLATORS: Message spoken when call is unavailable
            message(_("Call unavailable"))

    @script(
        # TRANSLATORS: Input help message for making video calls
        description=_("Press the video call button"),
        gesture="kb:shift+alt+V"
    )
    def script_videoCall(self, gesture):
        targetButton = next((item for item in self.getElements() if item.role == Role.BUTTON and item.UIAAutomationId == "VideoCall"), False)
        if targetButton: targetButton.doAction()
        else: 
            # TRANSLATORS: Message spoken when video call is not available
            message(_("Video call not available"))

    @script(
        # TRANSLATORS: Input help message for opening instant view
        description=_("Press \"Instant view\" button, if it is included in the current message"),
        gesture="kb:ALT+Q"
    )
    def script_instantIew(self, gesture):
        obj = api.getFocusObject()
        if not self.is_message_object(obj): return
        targetButton = next((item.next for item in obj.children if item.UIAAutomationId == "TextBlock" and _relative(item, "next", "lastChild", "UIAAutomationId") == "Button"), False)
        if targetButton:
            targetButton.doAction()
            targetList = next((item for item in self.getElements() if item.role == Role.LIST and item.UIAAutomationId == "ScrollingHost"), False)
            if targetList:
                item = next((item for item in targetList.children if item.name != ""), None)
                if item: item.setFocus()
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))

    def _get_call_button_grid(self):
        """1:1 call (Unigram 12.7+): the grid with Mute, Camera, Screen and the unnamed hang-up button.
        Scoped to ActiveButtons because the story viewer has its own unrelated "Mute" (from PR #18)."""
        mute = find_descendant_by_automation_id(_get_ui_root(), "Mute")
        if mute is None:
            return None
        node = mute
        for _i in range(4):
            node = _relative(node, "parent")
            if node is None:
                break
            if getattr(node, "UIAAutomationId", "") == "ActiveButtons":
                return node
        parent = _relative(mute, "parent")  # Unigram 12.7: Mute's parent also holds Camera
        try:
            if parent is not None and any(c.UIAAutomationId == "Camera" for c in parent.children):
                return parent
        except Exception:
            pass
        return None

    def _find_call_toggle(self, automation_id):
        grid = self._get_call_button_grid()
        if grid is None:
            return None
        try: return next((c for c in grid.children if c.UIAAutomationId == automation_id), None)
        except Exception: return None

    def _find_end_call_button(self, grid):
        """The hang-up button has no automation id since Unigram 12.7; it shows the \ue711 icon."""
        fallback = None
        queue = [grid]
        while queue:
            node = queue.pop(0)
            child = _relative(node, "firstChild")
            while child is not None:
                try:
                    if child.role == Role.BUTTON and child.UIAAutomationId not in ("Screen", "Camera", "Mute"):
                        if _relative(child, "firstChild", "name") == "\ue711":
                            return child
                        if not child.UIAAutomationId and fallback is None:
                            fallback = child
                except Exception:
                    pass
                queue.append(child)
                child = _relative(child, "next")
        return fallback

    def _announce_toggle_state_later(self, button):
        """Announces the button's name (translated by Unigram) and its new state (translated by NVDA)."""
        def announce():
            try:
                pressed = State.PRESSED in button.states or State.CHECKED in button.states
                message("%s, %s" % (button.name, State.PRESSED.displayString if pressed else State.PRESSED.negativeDisplayString))
            except Exception:
                pass
        core.callLater(150, announce)

    # End a call, decline call, or leave a voice chat (called by the global plugin's Alt+N)
    def script_callCancellation(self, gesture):
        grid = self._get_call_button_grid()
        target = self._find_end_call_button(grid) if grid else None
        if target is None:
            # Group voice chat
            target = find_descendant_by_automation_id(_get_ui_root(), "Leave")
        if target is None:
            return
        lastFocus = api.getFocusObject()
        if target.name: message(target.name)
        if not self.fixedDoAction(target):
            target.doAction()
        try: lastFocus.setFocus()
        except Exception: pass

    @script(
        # TRANSLATORS: Input help message for muting/unmuting microphone
        description=_("Press \"Mute/unmute microphone\" button"),
        gesture="kb:ALT+A"
    )
    def script_microphone(self, gesture):
        obj = api.getFocusObject()
        # 1:1 call (Unigram 12.7+): the "Mute" toggle in the call's button grid (from PR #18)
        mute = self._find_call_toggle("Mute")
        if mute is not None:
            if not self.fixedDoAction(mute): mute.doAction()
            obj.setFocus()
            self._announce_toggle_state_later(mute)
            return True
        # Group voice chat: "Audio" with its "AudioInfo" label
        root = _get_ui_root()
        audio = find_descendant_by_automation_id(root, "Audio")
        info = find_descendant_by_automation_id(root, "AudioInfo")
        if audio is not None and info is not None:
            audio.doAction()
            obj.setFocus()
            def spechState():
                try: message(info.name)
                except Exception: pass
            core.callLater(100, spechState)
            return True
        # TRANSLATORS: Message spoken when button is not found
        message(_("Button not found"))

    @script(
        # TRANSLATORS: Input help message for enabling/disabling camera
        description=_("Press \"Enable/disable camera\" button"),
        gesture="kb:ALT+V"
    )
    def script_video(self, gesture):
        obj = api.getFocusObject()
        # 1:1 call (Unigram 12.7+): the "Camera" toggle in the call's button grid (from PR #18)
        camera = self._find_call_toggle("Camera")
        if camera is not None:
            if not self.fixedDoAction(camera): camera.doAction()
            obj.setFocus()
            self._announce_toggle_state_later(camera)
            return
        # Group voice chat: "Video" with its "VideoInfo" label
        root = _get_ui_root()
        video = find_descendant_by_automation_id(root, "Video")
        info = find_descendant_by_automation_id(root, "VideoInfo")
        if video is not None and info is not None:
            video.doAction()
            obj.setFocus()
            def spechState():
                icon = _relative(video, "firstChild", "name")
                if icon == "\ue964":
                    # TRANSLATORS: Status message when camera is turned on
                    message(_("Camera on"))
                elif icon == "\ue963":
                    # TRANSLATORS: Status message when camera is turned off
                    message(_("Camera off"))
            core.callLater(100, spechState)
            return
        # TRANSLATORS: Message spoken when button is not found
        message(_("Button not found"))

    # Copy current message to clipboard - IMPROVED IMPLEMENTATION
    @script(
        # TRANSLATORS: Input help message for copying messages or links
        description=_("Copy the message if it contains text. If the focus is on a link, the link will be copied"),
        gesture="kb:control+C"
    )
    def script_copyMessage(self, gesture):
        obj = api.getFocusObject()
        
        # If focus is on a link inside a message
        if getattr(_relative(obj, "parent"), "UIAAutomationId", "") in ("Message", "TextBlock"):
            textMessage = obj.name
            api.copyToClip(textMessage.strip())
            # TRANSLATORS: Message spoken when link is copied
            message(_("Link copied"))
            return
            
        # If focus is on a message
        if self.is_message_object(obj):
            text = _message_text(obj)
            if not text:
                # TRANSLATORS: Message spoken when message doesn't contain text
                message(_("This message does not contain text"))
                return

            # Copy to clipboard
            api.copyToClip(text)
            # TRANSLATORS: Message spoken when message is copied
            message(_("Message copied"))
            return
            
        # Default behavior for other cases
        gesture.send()

    # Copy message via context menu
    @script(
        # TRANSLATORS: Input help message for copying messages with formatting
        description=_("Copy messages with formatting preserved"),
        gesture="kb:control+shift+C"
    )
    def script_copy(self, gesture):
        self.activate_option_for_menu((icons_from_context_menu["copy"]), "Messages")

    # Press the "More options" button in an open chat
    @script(
        # TRANSLATORS: Input help message for opening more options
        description=_("Press \"More Options\" button in an open chat, voice chat, or call window"),
        gesture="kb:ALT+O"
    )
    def script_showMoreOptions(self, gesture):
        labels_for_button = labels_for_button_more_options.get(conf.get("lang"), labels_for_button_more_options["en"])
        targetButton = next((item for item in self.getElements() if item.role == Role.BUTTON and (item.UIAAutomationId in ("Options", "Menu", "Settings") or item.name in labels_for_button) ), False)
        if targetButton: targetButton.doAction()
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))

    @script(
        # TRANSLATORS: Input help message for moving focus to message input field
        description=_("Move the focus to the edit field. If the focus is already in the edit field, then after pressing the hotkey, it will move to where it was before"),
        gesture="kb:ALT+D"
    )
    def script_moveFocusToTextMessage(self, gesture):
        obj = api.getFocusObject()
        lastFocusObject = self.saved_items.get("last focus object")
        if (obj.role == Role.EDITABLETEXT and obj.UIAAutomationId == "TextField") or (obj.role == Role.BUTTON and obj.UIAAutomationId == "ButtonAction"):
            if lastFocusObject and lastFocusObject.location: lastFocusObject.setFocus()
            return
        targetButton = self.saved_items.get("message box")
        if not targetButton or not targetButton.location or not targetButton.location.width:
            targetButton = False
            for item in reversed(self.getElements()):
                if item.role == Role.EDITABLETEXT and item.UIAAutomationId == "TextField":
                    targetButton = item
                    self.saved_items.save("message box", item)
                    break
        if targetButton: targetButton.setFocus()
        elif lastFocusObject and lastFocusObject.location : lastFocusObject.setFocus()
        else: 
            # TRANSLATORS: Message spoken when message input field is not found
            message(_("Message input field not found"))

    @script(
        # TRANSLATORS: Input help message for attaching files
        description=_("Press \"Attach file\" button"),
        gesture="kb:alt+shift+A"
    )
    def script_add_files(self, gesture):
        button = next((item for item in self.getElements() if item.UIAAutomationId and item.UIAAutomationId == "ButtonAttach"), None)
        if button: button.doAction()
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))

    @script(
        # TRANSLATORS: Input help message for starting new conversation
        description=_("Press \"New conversation\" button"),
        gesture="kb:control+N"
    )
    def script_new_conversation(self, gesture):
        button = next((item for item in self.getElements() if item.UIAAutomationId and item.UIAAutomationId == "ComposeButton"), None)
        if button: button.doAction()
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))

    @script(
        # TRANSLATORS: Input help message for opening navigation menu
        description=_("Open navigation menu"),
        gesture="kb:ALT+M"
    )
    def script_showMenu(self, gesture):
        try:
            # Since Unigram 13.1 the menu button is a plain button that opens a menu, before it was a toggle button
            targetButton = next((item for item in self.getElements() if item.UIAAutomationId == "Photo" and item.role in (Role.BUTTON, Role.TOGGLEBUTTON)), False)
        except: targetButton = False
        if targetButton: targetButton.doAction()
        else: 
            # TRANSLATORS: Message spoken when navigation menu is not available
            message(_("Navigation menu not available"))

    @script(
        # TRANSLATORS: Input help message for opening current chat profile
        description=_("Open current chat profile"),
        gesture="kb:alt+shift+P"
    )
    def script_openProfile(self, gesture):
        profile = self.saved_items.get("profile name")
        if not _is_on_screen(profile):
            # If the element was not cached, then we will try to find it in the window
            profile = next((item for item in self.getElements() if item.role ==Role.BUTTON and item.UIAAutomationId == "Profile"), None)
            if profile:
                # If we managed to find the element, then we cache it
                self.saved_items.save("profile name", profile)
        if _is_on_screen(profile):
            self.isOpenProfile = api.getFocusObject()
            profile.doAction()
        else:
            # TRANSLATORS: Message spoken when no open chat is found
            message(_("No open chat"))

    # Function of recording and sending a voice message
    @script(gesture="kb:control+R")
    def script_recordingVoiceMessage(self, gesture):
        lastFocus = api.getFocusObject()
        if conf.get("voiceMessageRecordingIndicator") == "none":
            gesture.send()
            return
        obj = False
        log.debug("We got into the voice message recording function")
        lastFocus.setFocus()
        for item in reversed(self.getElements()):
            if item.role == Role.TOGGLEBUTTON and item.UIAAutomationId == "btnVoiceMessage":
                log.debug("Record voice message button found")
                obj = item
                break
            elif item.role == Role.BUTTON and item.UIAAutomationId in ("btnSendMessage", "btnEdit"):
                # TRANSLATORS: Message spoken when voice message recording is not available
                message(_("Recording a voice message will not be available until the edit field is empty"))
                return
        if not obj: return
        if obj.next and obj.next.UIAAutomationId == "ElapsedLabel":
            log.debug("Second press of the record voice message button")
            if conf.get("voiceMessageRecordingIndicator") == "audio":
                winsound.PlaySound(baseDir+"send_voice_message.wav", winsound.SND_ASYNC | winsound.SND_NOSTOP)
            else:
                # TRANSLATORS: Message spoken when voice message recording is sent
                message(_("Record sent"))
        else:
            log.debug("First press of the record voice message button")
            if conf.get("voiceMessageRecordingIndicator") == "audio" and State.PRESSED in obj.states:
                winsound.PlaySound(baseDir+"start_recording_video_message.wav", winsound.SND_ASYNC)
            elif conf.get("voiceMessageRecordingIndicator") == "audio":
                winsound.PlaySound(baseDir+"start_recording_voice_message.wav", winsound.SND_ASYNC)
            elif conf.get("voiceMessageRecordingIndicator") == "text" and State.PRESSED in obj.states:
                # TRANSLATORS: Status message for video recording
                message(_("Video"))
            else:
                # TRANSLATORS: Status message for audio recording
                message(_("Audio"))
        if conf.get("isFixedToggleButton"):
            log.debug("Standard button press")
            self.isSkipName = 1
            gesture.send()
        else:
            obj.doAction()
            lastFocus.setFocus()

    # Voice message discard function
    @script(gesture="kb:control+D")
    def script_cancelVoiceMessageRecording(self, gesture):
        if scriptHandler.getLastScriptRepeatCount() == 1:
            if conf.get("voiceMessageRecordingIndicator") == "none":
                conf.set("voiceMessageRecordingIndicator", "text")
                # TRANSLATORS: Message spoken when voice recording notifications are set to text
                message(_("Voice recording notifications set to text"))
            elif conf.get("voiceMessageRecordingIndicator") == "text":
                conf.set("voiceMessageRecordingIndicator", "audio")
                # TRANSLATORS: Message spoken when voice recording notifications are set to sounds
                message(_("Voice recording notifications set to sounds"))
            elif conf.get("voiceMessageRecordingIndicator") == "audio":
                conf.set("voiceMessageRecordingIndicator", "none")
                # TRANSLATORS: Message spoken when voice message recording has standard behavior
                message(_("Recording voice messages has standard behavior"))
            return
        if conf.get("voiceMessageRecordingIndicator") == "none":
            gesture.send()
            return
        obj = next((item for item in reversed(self.getElements()) if (item.UIAAutomationId == "ElapsedLabel") or (item.role == Role.BUTTON and item.UIAAutomationId == "ComposerHeaderCancel")), False)
        lastFocus = api.getFocusObject()
        if obj and obj.UIAAutomationId == "ComposerHeaderCancel":
            obj.doAction()
            lastFocus.setFocus()
            if obj.previous.name == "\uea4a": 
                # TRANSLATORS: Message spoken when reply is canceled
                message(_("Reply canceled"))
            else: 
                # TRANSLATORS: Message spoken when edit is canceled
                message(_("Edit canceled"))
        elif obj and obj.UIAAutomationId == "ElapsedLabel":
            # Unigram 13.0+ announces "Recording canceled" itself, so only the optional sound stays (from PR #18)
            if conf.get("voiceMessageRecordingIndicator") == "audio": winsound.PlaySound(baseDir+"cancel_voice_message_recording.wav", winsound.SND_ASYNC | winsound.SND_NOSTOP)
        gesture.send()
        lastFocus.setFocus()
        lastFocus.setFocus()

    @staticmethod
    def _received_sender_name(obj, profile_name):
        """The chat title to say before a received message, or None when it should not be said
        (a message with its own sender photo or header, or anything missing in the tree)."""
        if not profile_name: return None
        bubble = _relative(obj, "simpleFirstChild")
        title = _relative(profile_name, "firstChild", "name")
        if not title or not (_is_on_screen(bubble) and _is_on_screen(obj)): return None
        if getattr(bubble, "UIAAutomationId", "") in ("Photo", "1HeaderLabel", "PhotoRoot"): return None
        if bubble.location.left - obj.location.left >= 35: return None
        return title

    # Processing the message that got into focus
    def action_message_focus(self, obj):
        if not getattr(obj, "end_text", "") and hasattr(obj, "parse_name"):
            # The message had no name yet when NVDA met it (see _is_message_row)
            obj.parse_name()
        keywords = obj.keywords
        sender = ""
        header = False
        admin_label = ""
        reactions = []
        sender_message = getattr(obj, "sender_message", "") or ""
        end_text = getattr(obj, "end_text", "") or ""
        item = obj.firstChild
        while item:
            if item.UIAAutomationId in ("Question", "QuestionText"):
                # Processing messages containing a poll (Unigram 12.7 renamed Question to QuestionText)
                options, votes = "", ""
                for el in obj.children:
                    if el.UIAAutomationId == "Votes": votes = ". "+el.name+". "
                    elif el.role == Role.TOGGLEBUTTON and _relative(el, "firstChild", "role") == Role.PROGRESSBAR:
                        if el.childCount == 3: options += self.processing_of_answer_options_in_surveys(el)
                        elif el.childCount == 2: options+=el.children[1].name+", "
                if options: 
                    # TRANSLATORS: Label for answer options in surveys
                    options = _("Answer options")+": "+options
                obj.name = obj.name.replace(item.name+", ", item.name+votes+options)
            elif conf.get("actionDescriptionForLinks")  and item.role == Role.LINK and len(item.name) > 30 and not item.UIAAutomationId and item.firstChild.UIAAutomationId == "Label":
                # Processing the description of the link contained in the message
                description = item.name.strip()
                if not conf.get("voiceFullDescriptionOfLinkToYoutube") and description.startswith("YouTube "):
                    description = description.split("\n")
                    description = "\n".join(description[:2])
                # We escape all symbols \
                description = description.replace("\\", "").replace("http:\\", "\\\\")
                obj.name =re.sub(r"[.,]?{}|{}".format(keywords[3], keywords[2]), r". \n{}\g<0>".format(description), obj.name)
                obj.name =re.sub(r"(https?://\S+)\?[^\s,]+", r"\g<1>", obj.name)
            elif item.UIAAutomationId == "Subtitle" and len(item.name) < 15 and " / " in item.name:
                # Checking if a message is a voice message
                obj.name = item.name+", "+obj.name.replace(item.name[-5:], "")
            elif item.UIAAutomationId == "HeaderLabel": header = item
            item = item.next
        

        # Checking Whether to Add a Message Sender Name
        profile_name = self.saved_items.get("profile name")
        if conf.get("saySenderName") in ("sent", "all") and sender_message == "send" and not header: 
            # TRANSLATORS: Label for sender when message is sent by user
            sender = _("You")+".\n"
        elif conf.get("saySenderName") in ("received", "all") and not header:
            # No ":=" here: NVDA before 2024.1 runs Python 3.7
            received_sender = self._received_sender_name(obj, profile_name) 
            if received_sender: sender = received_sender+".\n"
        
        # Check the status of the message, whether it is read and sent
        # Checking only sent messages
        if keywords[0] in end_text:
            # If the message is read, delete information about it
            obj.name = obj.name.replace(keywords[0], ".", -1)
        elif keywords[1] in end_text:
            # If the message is not read, check whether it is necessary to display information about it
            if (sender_message == "received") or (profile_name and profile_name.childCount == 1):
                obj.name = obj.name.replace(keywords[1], ".", -1)
            elif conf.get("unreadBeforeMessageContent"):
                obj.name = obj.name.replace(keywords[1], ".", -1)
                obj.name = keywords[1][2:]+". "+obj.name
        if not conf.get("announce_endthe_message") and obj.index_last_part_in_message:
            obj.name = obj.name[:obj.index_last_part_in_message]
        
        # Check for administrator/owner phrases removal
        if not conf.get("notify administrators in messages"):
            # Pattern to match ", Admin. \n" or ", Owner. \n" or similar patterns with any word
            # This matches lines that start with ", " followed by any word, then ". " and a newline
            pattern = r', \w+\. \n'
            # Remove the admin/owner line if found
            obj.name = re.sub(pattern, '\n', obj.name, count=1)
            
            # Also try to remove patterns like ", Admin. \r" if they exist
            pattern_cr = r', \w+\. \r'
            obj.name = re.sub(pattern_cr, '\r', obj.name, count=1)

        obj.name = sender+obj.name
        # Check if a message is selected
        selected = getattr(obj, "selected_on_focus", None)
        if selected is None: selected = State.SELECTED in obj.states
        if selected: 
            # TRANSLATORS: Label for selected message
            obj.name = _("Selected")+". "+obj.name
        return obj.name

    # Processing the focused element from the list of chats
    def actionChatElementInFocus(self, obj):
        # Get original chat name
        chat_name = obj.name
        
        # Handle chat type ordering based on voiceTypeAfterChatName setting
        # This part remains the same as before
        item = obj.firstChild
        while item:
            if item.UIAAutomationId == "TitleLabel":
                title = item.name
                type = obj.name.split(", ")[0] if not obj.name.startswith(title) else ""
                if not type: break
                elif type and conf.get("voiceTypeAfterChatName") == "afterName":
                    obj.name = obj.name.replace(type+", "+title, title+", "+type, 1)
                elif type and conf.get("voiceTypeAfterChatName") == "don'tVoice":
                    obj.name = obj.name.replace(type+", ", "", 1)
                break
            item = item.next
        
        # Now process Premium, Verified, Muted, Pinned, and Online based on settings
        # These are added at the end of the chat name
        
        # Check for premium account - remove if disabled
        if not conf.get("announce_premium_accounts", True):
            # Remove premium text from chat name
            premium_texts = [_("Premium account"), "Premium account"]
            for text in premium_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
        
        # Check for verified account - remove if disabled
        if not conf.get("announce_verified_accounts", True):
            # Remove verified text from chat name
            verified_texts = [_("Verified account"), "Verified"]
            for text in verified_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
        
        # Check for muted chat - remove if disabled
        if not conf.get("announce_muted_chats", True):
            # Remove muted text from chat name
            muted_texts = [_("Muted"), "Muted"]
            for text in muted_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
        
        # Check for pinned chat - add or remove based on settings
        if conf.get("announce_pinned_chats", True):
            # Check if chat has a PinnedIcon element
            has_pinned_icon = _uia_find_first(obj, "PinnedIcon") is not None
            
            # Remove pinned text first to avoid duplicates
            pinned_texts = [_("Pinned"), "Pinned"]
            for text in pinned_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
            
            # Add "Pinned" if the icon is found
            if has_pinned_icon:
                obj.name = obj.name.strip(", ")
                if obj.name:
                    obj.name += ", " + _("Pinned")
                else:
                    obj.name = _("Pinned")
        else:
            # Remove pinned text if setting is disabled
            pinned_texts = [_("Pinned"), "Pinned"]
            for text in pinned_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
        
        # Check for online status - remove if disabled
        if not conf.get("announce_online_status", True):
            # Remove online text from chat name
            online_texts = [online_status_label, "Online"]
            for text in online_texts:
                if text in obj.name:
                    obj.name = obj.name.replace(text, "").strip(", ")
        
        # Clean up any double commas or trailing commas
        while ", ," in obj.name:
            obj.name = obj.name.replace(", ,", ",")
        obj.name = obj.name.strip(", ")
        
        return obj.name

    @script(
        # TRANSLATORS: Input help message for toggling progress bar announcements
        description=_("Toggle progress bar announcements"),
        gesture="kb:ALT+U"
    )
    def script_toggleVoicingPerformanceIndicators(self, gesture):
        if conf.get("voicingPerformanceIndicators") == "none":
            conf.set("voicingPerformanceIndicators", "all")
            # TRANSLATORS: Message spoken when all progress bars are announced
            message(_("Announce all progress bars"))
        else:
            conf.set("voicingPerformanceIndicators", "none")
            # TRANSLATORS: Message spoken when no progress bars are announced
            message(_("Do not announce any progress bars"))

    def script_reviewRecentMessage(self, gesture):
        try: index = int(gesture.mainKeyName[-1])
        except (AttributeError, ValueError): return
        if index == 0: index = 10
        obj = self.getMessagesElement()
        if not obj:
            # TRANSLATORS: Message spoken when no open chat is found
            message(_("No open chat"))
            return
        target = obj.lastChild
        if not target:
            # TRANSLATORS: Message spoken when chat is empty
            message(_("This chat is empty"))
            return
        i = 0
        while target:
            child = target.firstChild
            if child.role not in (Role.BUTTON, Role.GROUPING):
                i += 1
                if i == index:
                    message(self.action_message_focus(target))
                    api.setNavigatorObject(target)
                    break
            target = target.previous
        if i < index:
            # TRANSLATORS: Message spoken when chat is empty
            message(_("This chat is empty"))
            return

    def find_title_and_subtitle_elements(self, obj):
        """Pronađi Title i Subtitle elemente unutar objekta (slično kao u whatsapp.py za vrijeme)"""
        title = None
        subtitle = None
        
        # Prvo pokušaj pronaći direktne child elemente
        for child in obj.children:
            if child.UIAAutomationId == "Title":
                title = child.name
            elif child.UIAAutomationId == "Subtitle":
                subtitle = child.name
        
        # If not found among direct children, search the whole subtree (the first element with a non-empty name)
        if not title:
            element = find_descendant_by_automation_id(obj, "Title", non_empty_name=True)
            if element: title = element.name
        if not subtitle:
            element = find_descendant_by_automation_id(obj, "Subtitle", non_empty_name=True)
            if element: subtitle = element.name
        
        return title, subtitle

    def get_caret_position(self):
        """Dohvati trenutnu poziciju kursora u tekstualnom objektu"""
        try:
            obj = api.getFocusObject()
            if hasattr(obj, 'makeTextInfo'):
                info = obj.makeTextInfo(textInfos.POSITION_CARET)
                return info.bookmark
        except:
            pass
        return None

    def restore_caret_position(self, obj, bookmark):
        """Vrati kursor na prethodnu poziciju"""
        try:
            if obj and hasattr(obj, 'makeTextInfo') and bookmark:
                info = obj.makeTextInfo(textInfos.POSITION_ALL)
                info.bookmark = bookmark
                info.updateCaret()
        except:
            pass

    # Focus change tracking - AŽURIRANO prema WhatsApp pristupu
    def event_gainFocus(self, obj, nextHandler):
        # Važno: Preskoči obradu za objekte s rolom LIST da se ne izgovara "popis"
        if obj.role == Role.LIST:
            nextHandler()
            return
            
        if conf.get("automatically announce new messages") and Chat_update.pouse:
            # Since the timer is suspended when the program window is minimized, it needs to be restored as soon as the focus is set on some element in the window
            Chat_update.restore(self)
        if conf.get("automatically announce activity in chats") and Title_change_tracking.pouse:
            # Since the timer is suspended when the program window is minimized, it needs to be restored as soon as the focus is set on some element in the window
            Title_change_tracking.restore(self.saved_items)
        if conf.get("play_typing_sound") and (Typing_sound_tracking.pouse or not Typing_sound_tracking.active or Typing_sound_tracking.app is not self):
            # Also starts the check after the setting is turned on and after Unigram is restarted
            Typing_sound_tracking.restore(self)
        if not isinstance(obj, UIA):
            # An input method's composition/candidate objects have no UIAAutomationId, which the code
            # below relies on: the focus was not announced and an error was logged (from PR #18)
            nextHandler()
            return
        if self._album_return and self._handle_album_return(obj):
            return

        # Check if we need to return focus to message after closing comments
        if self.comments_closed and (self.last_message_before_comments or self.comments_message_index is not None):
            # Wait a moment for the focus to settle
            def return_focus():
                try:
                    # Prvo pokušaj pronaći originalnu poruku po objektu
                    if self.last_message_before_comments and self.last_message_before_comments.location and self.last_message_before_comments.location.width:
                        try:
                            self.last_message_before_comments.setFocus()
                            # Restore caret position if available
                            if self.comments_message_caret_position:
                                self.restore_caret_position(self.last_message_before_comments, self.comments_message_caret_position)
                            # Announce the message
                            if hasattr(self.last_message_before_comments, 'name'):
                                message(self.last_message_before_comments.name)
                        except:
                            # Ako ne uspije, pokušaj po indeksu
                            self.return_focus_by_index()
                    else:
                        # Pokušaj pronaći poruku po indeksu
                        self.return_focus_by_index()
                finally:
                    self.last_message_before_comments = None
                    self.comments_message_index = None
                    self.comments_message_text = None
                    self.comments_message_caret_position = None
                    self.comments_closed = False
            
            core.callLater(100, return_focus)
        
        # Provjera da li treba preskočiti izgovor za slider (premotavanje)
        if self.skip_slider_announcement and obj.role == Role.SLIDER:
            self.skip_slider_announcement = False
            # Ništa ne izgovaraj - samo vrati
            nextHandler()
            return
        
        # Preskoči izgovor "popis" za datum ske gumbe
        if obj.role == Role.LISTITEM and self.is_date_button(obj):
            # Samo izgovori datum bez "popis"
            message(obj.name)
            return
        
        # Preskoči izgovor "list item" za sve LISTITEM objekte - KAO U WHATSAPP
        if obj.role == Role.LISTITEM:
            # Prekini izgovor "list item" kao u WhatsApp
            speech.cancelSpeech()
            if self.is_message_object(obj):
                # action_message_focus says "Selected" for a selected message (selection mode),
                # so the state is remembered before it is discarded below
                obj.selected_on_focus = State.SELECTED in obj.states
            obj.states.discard(State.SELECTABLE)
            obj.states.discard(State.SELECTED)
        
        # Dodaj label za dugme Repeat u dijalogu za zakazivanje poruka
        if obj.UIAAutomationId == "RepeatButton":
            # TRANSLATORS: Button label for repeat in scheduled messages dialog
            obj.name = _("Repeat")
        
        if self.isSkipName:
            self.isSkipName -= 1
            return True
        elif self.isOpenProfile:
            self.isOpenProfile = False
            panel = next((item for item in self.getElements() if item.UIAAutomationId == "ScrollingHost"), None)
            if panel and panel.firstChild:
                self.profile_panel_element = panel
                panel.firstChild.setFocus()
        elif self.execute_context_menu_option:
            self._handle_pending_context_menu_focus(obj, nextHandler)
            return
        elif self.isRecord:
            self.isRecord.setFocus()
            self.isRecord = False
            self.isSkipName = 1
            return True
        elif self.isDelete and self.deleteMessageAndChat(obj):
            return
        
        # Track chat title changes with Alt+Up/Down arrows
        if (hasattr(self, 'last_chat_title') and 
            obj.role == Role.BUTTON and 
            obj.UIAAutomationId == "Profile" and
            obj.name != self.last_chat_title):
            # If chat title changed, announce it
            self.last_chat_title = obj.name
            queueHandler.queueFunction(queueHandler.eventQueue, message, obj.name)
        elif obj.role == Role.BUTTON and obj.UIAAutomationId == "Profile":
            # Initially set chat title
            self.last_chat_title = obj.name
        
        if obj.role == Role.LISTITEM:
            if self.is_message_object(obj):
                self.saved_items.save("last focus object", obj)
                obj.name = self.action_message_focus(obj)
            elif obj.parent.UIAAutomationId == "ChatsList":
                # Remove SELECTED and SELECTABLE states to prevent "selected" and "not selected" announcements
                obj.states.discard(State.SELECTED)
                obj.states.discard(State.SELECTABLE)
                self.saved_items.save("last focused chat", obj)
                obj.name = self.actionChatElementInFocus(obj)
            elif obj.parent.UIAAutomationId == "TopicList":
                # Remove SELECTED and SELECTABLE states to prevent "selected" and "not selected" announcements
                obj.states.discard(State.SELECTED)
                obj.states.discard(State.SELECTABLE)
                self.saved_items.save("last focused chat", obj)
                obj.name = self.actionChatElementInFocus(obj)
            elif obj.name.startswith("forumTopic {\n  info = forumTopicInfo {"):
                # A raw TDLib dump of a forum topic, also in the 12.x topic list, which is a ScrollingHost (from PR #18)
                obj.name = self._format_forum_topic_name(obj)
            elif obj.parent.UIAAutomationId == "ScrollingHost":
                # Ovo su stavke u postavkama, uključujući Telegram Premium
                # Pronađi Title i Subtitle elemente (slično kao u whatsapp.py za vrijeme)
                title, subtitle = self.find_title_and_subtitle_elements(obj)
                
                if title and subtitle:
                    # Ako imamo oba, spojimo ih
                    obj.name = f"{title}: {subtitle}"
                elif title:
                    obj.name = title
                elif subtitle:
                    obj.name = subtitle
                elif obj.name == "" and obj.childCount != 0:
                    for item in obj.children: obj.name+=item.name
                elif obj.name.startswith("inlineQueryResult"):
                    # Processing inline results
                    name = [item.name for item in obj.children if item.name != ""]
                    obj.name = ". ".join(name)
            elif obj.name == "Unigram.ViewModels.MessageViewModel": obj.name = obj.firstChild.name
            elif obj.name.startswith("EETypeRva"): 
                # Ovo su također Premium stavke, ali možda nemaju Title/Subtitle strukturu
                # Pokušajmo pronaći Title i Subtitle
                title, subtitle = self.find_title_and_subtitle_elements(obj)
                if title and subtitle:
                    obj.name = f"{title}: {subtitle}"
                elif title:
                    obj.name = title
                elif subtitle:
                    obj.name = subtitle
                else:
                    # Ako nema Title/Subtitle, koristimo originalni pristup
                    obj.name = ", ".join([item.name for item in obj.children[1:]])
            elif obj.name == "Unigram.Entities.StoragePhoto": 
                # TRANSLATORS: Label for image media type
                obj.name = _("Image")
            elif obj.name == "Unigram.ViewModels.Folders.FilterFlag": obj.name = obj.children[1].name
            elif obj.name.startswith("chatTheme {"): obj.name = obj.firstChild.name
        elif obj.role == Role.EDITABLETEXT:
            try:
                # Determining if this input field is a message input field. If yes, then check if its title needs to be changed
                if obj.UIAAutomationId == "TextField" and (obj.previous.UIAAutomationId == "ComposerHeaderCancel" or obj.previous.previous.UIAAutomationId == "ComposerHeaderCancel"):
                    label = obj.previous.previous.previous if obj.previous.UIAAutomationId == "ButtonMore" else obj.previous.previous
                    if label.name == "\uea4b": 
                        # TRANSLATORS: Label for editing mode in message input field
                        obj.name = _("Editing")
                    elif label.name == "\uea4a": 
                        # TRANSLATORS: Label for reply mode in message input field
                        obj.name = _("Reply")
            except: pass
        elif obj.role == Role.LINK:
            try:
                if obj.UIAAutomationId in ("Button", "Download") and obj.parent.parent.parent.UIAAutomationId == "Messages":
                    # Announcing the name and size of the file when the focus is on the button to open or download this file
                    def action(title, subtitle):
                        arr = subtitle.split(" - ")
                        for index, value in enumerate(arr):
                            if ":" in value: 
                                # TRANSLATORS: Label for duration of media file
                                arr[index] = _("Duration")+": "+arr[index]
                            else: 
                                # TRANSLATORS: Label for size of media file
                                arr[index] = _("Size")+": "+arr[index]
                        subtitle = ". ".join(arr)
                        return ": "+title+". "+subtitle
                    if obj.next.UIAAutomationId == "Title" and obj.next.next.UIAAutomationId == "Subtitle": obj.name += action(obj.next.name, obj.next.next.name)
                    elif obj.next.next.UIAAutomationId == "Title" and obj.next.next.next.UIAAutomationId == "Subtitle": obj.name += action(obj.next.next.name, obj.next.next.next.name)
                elif obj.parent.UIAAutomationId in ("TextBlock", "Message"): pass
            except: pass
        elif obj.role == Role.BUTTON:
            try:
                # Add a label to unmute the microphone on a voice call
                # Add a label to turn on the camera on a voice call
                if obj.UIAAutomationId == "Audio" and obj.firstChild.name == "\ue720" and obj.next.UIAAutomationId == "AudioInfo": obj.name = obj.next.name
                elif obj.UIAAutomationId == "Video" and obj.firstChild.name == "\ue963": 
                    # TRANSLATORS: Button label for enabling video
                    obj.name = _("Enable video")
                elif obj.UIAAutomationId == "Video" and obj.firstChild.name == "\ue964": 
                    # TRANSLATORS: Button label for disabling video
                    obj.name = _("Disable video")
            except: pass
        elif obj.role == Role.TOGGLEBUTTON:
            try:
                # Checking if a toggle button is an answer option in a vote
                if "reactionTypeEmoji {" in obj.name:
                    obj.name = re.sub(r"^(.+)reactionTypeEmoji.+\"(.)\".+", r"\g<1>\g<2>", obj.name, flags=re.S)
                if obj.firstChild.UIAAutomationId == "Loading"  and obj.lastChild.UIAAutomationId == "Votes" and obj.childCount == 3: obj.name = self.processing_of_answer_options_in_surveys(obj)
            except: pass
        
        # Replace "38833FF26BA1D.UnigramPreview" with "Unigram" wherever it appears
        if obj.name and "38833FF26BA1D.UnigramPreview" in obj.name:
            obj.name = obj.name.replace("38833FF26BA1D.UnigramPreview", "Unigram")
        
        # Also handle the product name in the app module properties
        if hasattr(obj, 'appModule') and hasattr(obj.appModule, 'productName'):
            if obj.appModule.productName and "38833FF26BA1D.UnigramPreview" in obj.appModule.productName:
                obj.appModule.productName = obj.appModule.productName.replace("38833FF26BA1D.UnigramPreview", "Unigram")
        
        nextHandler()

    def _format_forum_topic_name(self, obj):
        """A forum topic cell as "title. time. preview" (from PR #18).
        Unigram 12.7 renamed the preview BriefInfo to BriefText; with only two labels the old
        code raised IndexError inside event_gainFocus, and the topic was not announced at all."""
        try:
            labels = [label.name for label in obj.children if label.UIAAutomationId in ("TitleLabel", "BriefInfo", "BriefText", "TimeLabel")]
        except Exception:
            return obj.name
        if len(labels) >= 3: return ". ".join((labels[0], labels[2], labels[1]))
        if labels: return ". ".join(labels)
        return obj.name

    def is_date_button(self, obj):
        """Provjeri da li je objekt datumski gumb (button unutar listitem-a)"""
        if obj.role != Role.LISTITEM:
            return False
        
        # Provjeri da li ima samo jedno dijete koje je BUTTON
        if obj.childCount != 1:
            return False
        
        child = obj.firstChild
        if child.role != Role.BUTTON:
            return False
        
        # Provjeri da li se naziv podudara (datum)
        # Datumi su obično kratki nazivi bez novog reda
        if '\n' in obj.name:
            return False
        
        # Provjeri da li je naziv kratak (manje od 30 znakova)
        if len(obj.name) > 30:
            return False
        
        # Datumi često sadrže naziv mjeseca i broj
        # Ovo je jednostavna heuristika koja radi za većinu jezika
        month_keywords = [
            'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december',
            'januar', 'februar', 'mart', 'april', 'maj', 'jun',
            'jul', 'avgust', 'septembar', 'oktobar', 'novembar', 'decembar',
            'siječanj', 'veljača', 'ožujak', 'travanj', 'svibanj', 'lipanj',
            'srpanj', 'kolovoz', 'rujan', 'listopad', 'studeni', 'prosinac'
        ]
        
        name_lower = obj.name.lower()
        for month in month_keywords:
            if month in name_lower:
                return True
        
        # Ako nema mjeseca, možda je samo broj (npr. "1" za prvi u mjesecu)
        # Ali to bi mogao biti i neki drugi element
        return False

    def return_focus_by_index(self):
        """Vrati fokus na poruku po indeksu nakon zatvaranja komentara"""
        if self.comments_message_index is None:
            return
        
        try:
            messages_element = self.getMessagesElement()
            if not messages_element:
                return
            
            # Pronađi poruku po indeksu
            current = messages_element.firstChild
            index = 1
            
            while current:
                if self.is_message_object(current):
                    if index == self.comments_message_index:
                        current.setFocus()
                        # Restore caret position if available
                        if self.comments_message_caret_position:
                            self.restore_caret_position(current, self.comments_message_caret_position)
                        # Announce the message
                        if hasattr(current, 'name'):
                            message(current.name)
                        break
                    index += 1
                current = current.next
        except:
            pass

    # Processing item initialization - AŽURIRANO prema WhatsApp pristupu
    def _choose_list_item_overlay(self, obj, clsList):
        """The list item part of chooseNVDAObjectOverlayClasses. False when the add-on leaves the item alone,
        so that the other checks still run for it. The checks made and their results stay on the object
        for the diagnostic report (NVDA+Shift+F1)."""
        steps = obj._unigramplus_list_item_checks = []
        try:
            kind = _list_item_kind(obj, steps)
        except Exception:
            steps.append(("error", _report_exception()))
            raise
        steps.append(("result", kind))
        if kind is None:
            return False
        if kind == "ChatFolders":
            self.tabs_folder_element = obj.parent
            if conf.get("voiceFolderNames") and State.SELECTED in obj.states: self.change_chats_folder(obj, kind)
        elif kind in ("ChatsList", "TopicList"):
            # Remove SELECTABLE state to prevent "not selected" announcement - KAO U WHATSAPP
            obj.states.discard(State.SELECTABLE)
        elif kind == "message":
            # Message_list_item.parse_name stores who sent it on the object itself
            clsList.insert(0, Message_list_item)
        # Navigation: tab lists (settings categories, Emoji/GIFs/Stickers tabs, since Unigram 13.1 the
        # Chats/Settings bar) are not messages. Their Enter and Space are no longer replaced:
        # since Unigram 13.0 the focused button opens by itself (from PR #18)
        return True

    def chooseNVDAObjectOverlayClasses(self, obj, clsList):
        try:
            if obj.role == Role.LISTITEM and self._choose_list_item_overlay(obj, clsList):
                return
            if conf.get("action_when_pressing_up_arrow_in_text_field") != "normal" and obj.role == Role.EDITABLETEXT and obj.UIAAutomationId == "TextField":
                # Add processing for pressing the up arrow key to the message input field
                clsList.insert(0, EditableText)
            elif obj.role == Role.BUTTON and obj.UIAAutomationId == "Profile":
                self.saved_items.save("profile name", obj)
            elif obj.UIAAutomationId in ("Audio", "Video"):
                clsList.insert(0, Audio_and_video_button)
            elif obj.UIAAutomationId == "Slider" and self._is_playback_slider(obj):
                self.saved_items.save("slider", obj)
            elif conf.get("voicingPerformanceIndicators") == "none" and obj.role == Role.PROGRESSBAR:
                clsList.pop(0)
        except Exception as e: 
            log.debug(f"Error in chooseNVDAObjectOverlayClasses: {e}")

    # How long a started deletion waits for Unigram's delete popup
    _DELETE_TIMEOUT_MS = 20000

    def _find_deletion_primary_button(self, obj):
        """The delete popup's confirmation button, searched from the focused popup control upwards (from PR #18)."""
        for _i in range(5):
            if obj is None:
                return None
            button = find_descendant_by_automation_id(obj, "PrimaryButton")
            if button is not None and button.role == Role.BUTTON:
                return button
            obj = _relative(obj, "parent")
        return None

    def _expire_delete(self, pending):
        # Without this a deletion that never reached the popup (e.g. the message cannot be deleted)
        # stayed pending, and Alt+Delete / Shift+Delete then only passed the key to Unigram
        if self.isDelete is pending:
            self.isDelete = False

    def deleteMessageAndChat(self, obj):
        """Handles the focus while a deletion is pending. Returns True if the focus event was consumed."""
        pending = self.isDelete
        if not pending:
            return False
        automation_id = getattr(obj, "UIAAutomationId", "") or ""
        if pending["state"] == 1:
            is_checkbox = obj.role == Role.CHECKBOX and automation_id in ("CheckBox", "RevokeCheck")
            is_primary = obj.role == Role.BUTTON and automation_id == "PrimaryButton"
            if not (is_checkbox or is_primary):
                # The popup can take seconds; other focus changes (e.g. the context menu) go through
                return False
            speech.cancelSpeech()
            if is_checkbox:
                # Checking if a checkbox needs to be checked to delete on both sides
                if pending["isCompleteDeletion"] != (State.CHECKED in obj.states):
                    obj.doAction()
                button = self._find_deletion_primary_button(obj)
                if button is None:
                    self.isDelete = False
                    return True
                button.doAction()
            else:
                obj.doAction()
            if not pending["nativeDelete"]:
                target = next((x for x in pending["elements"] if _is_on_screen(x)), None)
                if target is not None: target.setFocus()
                elif pending["list"] == "messages": self.script_toLastMessage(False)
                elif pending["list"] == "chats": self.script_toChatList(False)
            pending["state"] = 2
            return True
        # state 2: the deletion is done, announce it on the next focus
        if pending["message"] == "audio": winsound.PlaySound(baseDir+"delete.wav", winsound.SND_ASYNC)
        else: message(pending["message"])
        if pending["list"] == "messages": message(obj.name)
        elif pending["list"] == "chats": message(self.actionChatElementInFocus(obj))
        self.isDelete = False
        return True

    @script(
        # TRANSLATORS: Input help message for deleting messages or chats
        description=_("Delete a message or chat"),
        gesture="kb:ALT+delete"
    )
    def script_deletion(self, gesture):
        if not self.isDelete and not self.startDeleteMessage(False): gesture.send()
    
    @script(
        # TRANSLATORS: Input help message for deleting messages from both sides
        description=_("Delete message or chat from both sides"),
        gesture="kb:shift+delete"
    )
    def script_completeDeletion(self, gesture):
        # Messages are deleted with Unigram's own Delete key, which opens its delete popup
        if not self.isDelete and not self.startDeleteMessage(True, useNativeDelete=True): gesture.send()
    
    @script(
        # TRANSLATORS: Input help message for switching to selection mode
        description=_("Switch to selection mode"),
        gesture="kb:control+space"
    )
    def script_selectMessage(self, gesture):
        obj = api.getFocusObject()
        if self.is_message_object(obj) and self._is_message_selection_mode(obj):
            # The menu of a selected message has no Select command: toggle the message as Space does
            self._toggle_selection(obj)
            return
        self.activate_option_for_menu((icons_from_context_menu["select"]), "Messages")
    
    @script(
        # TRANSLATORS: Input help message for forwarding messages
        description=_("Forward message"),
        gesture="kb:ALT+F"
    )
    def script_forwardMessage(self, gesture):
        self.activate_option_for_menu((icons_from_context_menu["forward"]), "Messages")
    
    @script(
        # TRANSLATORS: Input help message for marking chats as read
        description=_("Mark a chat as read"),
        gesture="kb:ALT+shift+R"
    )
    def script_readMessage(self, gesture):
        self.activate_option_for_menu((icons_from_context_menu["read"], icons_from_context_menu["unread"]), "ChatsList")
    
    @script(
        # TRANSLATORS: Input help message for saving files
        description=_("Saves file"),
        gesture="kb:control+S"
    )
    def script_save_file(self, gesture):
        # Prekinuti govor na početku
        speech.cancelSpeech()
        
        # Sačuvaj trenutni fokusirani objekt
        original_focus = api.getFocusObject()
        
        # Otvori kontekstni izbornik
        KeyboardInputGesture.fromName("Applications").send()
        
        def find_and_activate_save_as():
            try:
                # Pronađi osnovni UIA element za izbornik (MenuFlyout)
                foreground = api.getForegroundObject()
                
                # Brza pretraga - koristi UIA pattern za direktan pristup djeci
                # Pronađi sve MENUITEM elemente u trenutnom fokusu
                import UIAHandler
                from comtypes import COMError
                
                try:
                    # Kreiraj UIA element za trenutni fokus
                    focus_obj = api.getFocusObject()
                    
                    # Pronađi roditeljski MenuFlyout (POPUPMENU)
                    parent_menu = None
                    current = focus_obj
                    for _ in range(5):  # Ograniči na 5 nivoa
                        if hasattr(current, 'role') and current.role == Role.POPUPMENU:
                            parent_menu = current
                            break
                        if hasattr(current, 'parent'):
                            current = current.parent
                        else:
                            break
                    
                    # Ako imamo roditeljski meni, traži stavke u njemu
                    if parent_menu and hasattr(parent_menu, 'children'):
                        # Traži stavke koje završavaju s "..." (tri tačke)
                        for item in parent_menu.children:
                            if (hasattr(item, 'role') and item.role == Role.MENUITEM and 
                                hasattr(item, 'name') and item.name and 
                                item.name.strip().endswith('...')):
                                # Pronađena stavka koja završava s "..."
                                item.setFocus()
                                KeyboardInputGesture.fromName("enter").send()
                                # Vrati fokus na originalni objekt
                                core.callLater(100, original_focus.setFocus)
                                return
                    
                    # Ako nismo pronašli po "...", pokušaj direktnom pretragom svih MENUITEM-a
                    # Kreiraj UIA uslove za pretragu
                    condition = UIAHandler.handler.clientObject.createPropertyCondition(
                        UIAHandler.UIA_ControlTypePropertyId,
                        UIAHandler.UIA_MenuItemControlTypeId
                    )
                    
                    # Pronađi sve MenuItem elemente
                    element = focus_obj.UIAElement if hasattr(focus_obj, 'UIAElement') else None
                    if element:
                        # Koristi FindAll za brzo pronalaženje svih stavki
                        items_array = element.FindAll(UIAHandler.TreeScope_Descendants, condition)
                        
                        if items_array and items_array.Length > 0:
                            # Prođi kroz sve stavke i traži "Save As..."
                            for i in range(items_array.Length):
                                item = items_array.GetElement(i)
                                name = item.CurrentName
                                if name and name.strip().endswith('...'):
                                    # Pronađena stavka koja završava s "..."
                                    # Fokusiraj se na nju i pritisni Enter
                                    from NVDAObjects.UIA import UIA
                                    ui_obj = UIA(UIAElement=item)
                                    ui_obj.setFocus()
                                    KeyboardInputGesture.fromName("enter").send()
                                    # Vrati fokus na originalni objekt
                                    core.callLater(100, original_focus.setFocus)
                                    return
                
                except (COMError, AttributeError, Exception) as e:
                    log.debug(f"UIA search error: {e}")
                
                # Ako nije pronađen, zatvori meni
                KeyboardInputGesture.fromName("escape").send()
                core.callLater(100, original_focus.setFocus)
                
            except Exception as e:
                log.error(f"Error in find_and_activate_save_as: {e}")
                # Pokušaj zatvoriti meni i vratiti fokus
                try:
                    KeyboardInputGesture.fromName("escape").send()
                    core.callLater(100, original_focus.setFocus)
                except:
                    pass
        
        # Run the search after a short pause, when the context menu has opened
        core.callLater(200, find_and_activate_save_as)

    @script(
        # TRANSLATORS: Input help message for pinning messages or chats
        description=_("Pin a message or chat")
    )
    def script_attach(self, gesture):
        self.activate_option_for_menu((icons_from_context_menu["attach"], icons_from_context_menu["unpin"]))

    def activate_option_for_menu(self, option, list_name=False):
        """Opens the context menu and runs the command with the given icon(s) when the menu gets the focus
        (event_gainFocus -> _handle_pending_context_menu_focus)."""
        if self.execute_context_menu_option: return False
        obj = api.getFocusObject()
        parent_id = getattr(_relative(obj, "parent"), "UIAAutomationId", "")
        if list_name == "Messages" and not self.is_message_object(obj): return False
        elif list_name == "ChatsList" and parent_id and parent_id != list_name: return False
        elif not list_name and (not self.is_message_object(obj) and parent_id and parent_id != "ChatsList"): return False
        # A single icon was passed as a string, where "in" would be a substring test that "" always passes
        icons = (option,) if isinstance(option, str) else tuple(option)
        pending = {"icons": icons, "moves": 0, "navigationScheduled": False, "timeoutToken": 0}
        self.execute_context_menu_option = pending
        self._arm_context_menu_timeout(pending, _CONTEXT_MENU_OPEN_TIMEOUT_MS)
        self.keys["Applications"].send()
        return True

    def _handle_pending_context_menu_focus(self, obj, nextHandler):
        pending = self.execute_context_menu_option
        role = getattr(obj, "role", None)
        target, siblings = _find_context_menu_command(obj, pending["icons"])
        if target is None and role == Role.MENUITEM and _menu_item_has_icon(obj, pending["icons"]):
            target = obj
        if target is not None:
            self.execute_context_menu_option = False
            core.callLater(_CONTEXT_MENU_STEP_DELAY_MS, self._invoke_context_menu_item, target)
            return
        if role == Role.MENUITEM and sum(1 for s in siblings if getattr(s, "role", None) == Role.MENUITEM) >= 2:
            # The command list is shown and the command is not in it (e.g. Edit on someone else's message),
            # so the menu is closed now instead of arrowing through it
            self.execute_context_menu_option = False
            self.keys["escape"].send()
            return
        if role not in (Role.MENUITEM, Role.LINK, Role.BUTTON):
            # The popup itself (or something else) got the focus first: let NVDA announce it and keep waiting
            nextHandler()
            return
        # Since Unigram 12.9 the menu of a message focuses a reaction first; Down moves to the first menu item
        self._arm_context_menu_timeout(pending, _CONTEXT_MENU_ACTIVITY_TIMEOUT_MS)
        if pending["navigationScheduled"]:
            return
        pending["moves"] += 1
        if pending["moves"] <= _CONTEXT_MENU_NAVIGATION_LIMIT:
            pending["navigationScheduled"] = True
            core.callLater(_CONTEXT_MENU_NAVIGATION_DELAY_MS, self._send_pending_context_menu_navigation_key, pending)
        else:
            self.execute_context_menu_option = False
            self.keys["escape"].send()

    def _send_pending_context_menu_navigation_key(self, pending):
        if self.execute_context_menu_option is not pending:
            return
        pending["navigationScheduled"] = False
        self.keys["downArrow"].send()

    def _invoke_context_menu_item(self, item):
        try:
            item.doAction()
        except Exception:
            log.debugWarning("Could not invoke the Unigram context-menu item", exc_info=True)
            self.keys["escape"].send()

    def _arm_context_menu_timeout(self, pending, delay_ms):
        pending["timeoutToken"] += 1
        core.callLater(delay_ms, self._expire_context_menu_option, pending, pending["timeoutToken"])

    def _expire_context_menu_option(self, pending, token):
        """Without a timeout a menu whose focus never arrived kept the command pending until some
        unrelated focus change, which then got Escape or ran a random item."""
        if self.execute_context_menu_option is not pending or pending["timeoutToken"] != token:
            return
        self.execute_context_menu_option = False
        # Only close what is still a menu: a plain Escape in the chat would navigate back
        if getattr(api.getFocusObject(), "role", None) in (Role.MENUITEM, Role.POPUPMENU):
            self.keys["escape"].send()

    def script_action_escape_key(self, gesture):
        # Check if we're in comments and mark that they're being closed
        focus_obj = api.getFocusObject()
        if focus_obj and hasattr(focus_obj, 'parent') and focus_obj.parent and focus_obj.parent.UIAAutomationId == "TopicList":
            # We're in comments, mark that they're being closed
            self.comments_closed = True

        gesture.send()
        if self.is_exit_from_media:
            # Returning from the media viewer: Unigram does not put the focus back on the message
            self.is_exit_from_media = False
            last = self.saved_items.get("last focus object")
            if _is_on_screen(last):
                last.setFocus()

    __gestures = {
        "kb:escape": "action_escape_key",
        "kb:space": "actionMediaInMessage",
        "kb:control+D": "cancelVoiceMessageRecording",
        "kb:alt+downArrow": "navigateToNextChat",
        "kb:alt+upArrow": "navigateToPreviousChat",
        "kb:alt+control+leftArrow": "rewindVoiceMessageBackAltControl",
        "kb:alt+control+rightArrow": "rewindVoiceMessageForwardAltControl",
    }

    def startDeleteMessage(self, isCompleteDeletion = False, useNativeDelete = False):
        obj = api.getFocusObject()
        isMessage = self.is_message_object(obj)
        if isMessage or getattr(_relative(obj, "parent"), "UIAAutomationId", "") == "ChatsList":
            # Chats have no native Delete handler in Unigram
            useNativeDelete = useNativeDelete and isMessage
            self.isDelete = {"isCompleteDeletion": isCompleteDeletion, "elements": [], "message": "", "list": "", "state": 1, "nativeDelete": useNativeDelete}
            if isMessage:
                self.isDelete["list"] = "messages"
                if self.isDelete["isCompleteDeletion"]: 
                    # TRANSLATORS: Message spoken when message is deleted on both sides
                    self.isDelete["message"] = _("Message deleted on both sides")
                else: 
                    # TRANSLATORS: Message spoken when message is deleted
                    self.isDelete["message"] = _("Message deleted")
            elif obj.parent.UIAAutomationId == "ChatsList":
                self.isDelete["list"] = "chats"
                if obj.children[1].name == "": 
                    # TRANSLATORS: Message spoken when user leaves a group
                    self.isDelete["message"] = _("You left the group")
                elif obj.children[1].name == "": 
                    # TRANSLATORS: Message spoken when user leaves a channel
                    self.isDelete["message"] = _("You left the channel")
                elif obj.children[1].name == "" and self.isDelete["isCompleteDeletion"]: 
                    # TRANSLATORS: Message spoken when bot is removed and blocked
                    self.isDelete["message"] = _("Bot removed and blocked")
                elif obj.children[1].name == "": 
                    # TRANSLATORS: Message spoken when bot is removed
                    self.isDelete["message"] = _("Bot removed")
                elif self.isDelete["isCompleteDeletion"]: 
                    # TRANSLATORS: Message spoken when chat is deleted on both sides
                    self.isDelete["message"] = _("Chat deleted on both sides")
                else: 
                    # TRANSLATORS: Message spoken when chat is deleted
                    self.isDelete["message"] = _("Chat deleted")
            if conf.get("audioPlaybackWhenDeleted"): self.isDelete["message"] = "audio"
            pending = self.isDelete
            if useNativeDelete:
                # Unigram deletes the focused message on Delete itself and asks in its own popup (from PR #18)
                self.keys["delete"].send()
            else:
                if obj.parent.role == Role.LISTITEM: obj = obj.parent
                if obj.next and obj.next.role == Role.LISTITEM and obj.next.childCount > 1: self.isDelete["elements"].append(obj.next.firstChild)
                if obj.previous and obj.previous.role == Role.LISTITEM and obj.previous.childCount > 1: self.isDelete["elements"].append(obj.previous.firstChild)
                if obj.previous and obj.previous.previous and obj.previous.previous.role == Role.LISTITEM and obj.previous.previous.childCount > 1: self.isDelete["elements"].append(obj.previous.previous.firstChild)
                if obj.next and obj.next.next and obj.next.next.role == Role.LISTITEM and obj.next.next.childCount > 1: self.isDelete["elements"].append(obj.next.next.firstChild)
                # The delete command is run through the context menu, as Enter runs Reply
                if not self.activate_option_for_menu((icons_from_context_menu["delete"],), "Messages" if isMessage else "ChatsList"):
                    self.isDelete = False
                    return False
            if conf.get("confirmation_at_deletion"):
                # The user confirms in Unigram's popup
                self.isDelete = False
            else:
                core.callLater(self._DELETE_TIMEOUT_MS, self._expire_delete, pending)
            return True
        else: return False


    def fixedDoAction(self, obj):
        """Clicks the middle of obj with the mouse. Returns False if obj is not on screen."""
        if not _is_on_screen(obj): return False
        p = obj.location.center
        oldX, oldY = winUser.getCursorPos()
        winUser.setCursorPos(p.x, p.y)
        mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTDOWN, 0, 0)
        mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTUP, 0, 0)
        winUser.setCursorPos(oldX, oldY)
        return True

    def change_chats_folder(self, obj, parent):
        tab_items = obj.name.split(", ")
        count_chats = None
        last_selected_folder = self.saved_items.get("last selected folder")
        if last_selected_folder != tab_items[0]:
            self.saved_items.save("last selected folder", tab_items[0])
            if len(tab_items) > 1 and tab_items[1] != "0": count_chats = tab_items[1]
        else: return False
        text = self.saved_items.get("last selected folder")
        if count_chats: text+= ", "+count_chats
        queueHandler.queueFunction(queueHandler.eventQueue, message, text)

    @script(
        # TRANSLATORS: Input help message for the diagnostic report, which users send to the developer
        description=_("Copy a report for the developer of UnigramPlus about the focused element to the clipboard: whether UnigramPlus recognizes it as a message, and why"),
        gesture="kb:NVDA+shift+F1"
    )
    def script_copy_diagnostic_report(self, gesture):
        try:
            report = _diagnostic_report(self, api.getFocusObject())
        except Exception:
            log.error("UnigramPlus could not make the diagnostic report", exc_info=True)
            # TRANSLATORS: Message spoken when the diagnostic report could not be made
            message(_("Could not make the report. The error is written to the NVDA log"))
            return
        log.info(report)
        api.copyToClip(report)
        # TRANSLATORS: Message spoken after the diagnostic report is copied to the clipboard
        message(_("The report is copied. Paste it into a message to the developer of UnigramPlus"))

    @script(
        # TRANSLATORS: Input help message for copying broadcast data
        description=_("Copy data for broadcasting to the clipboard"),
        gesture="kb:ALT+shift+L"
    )
    def script_copy_data_for_broadcast(self, gesture):
        dialog = next((item for item in self.getElements() if item.role == Role.DIALOG), False)
        if not dialog:
            # TRANSLATORS: Message spoken when broadcast window is not found
            message(_("Broadcast window not found"))
            return False
        data_area = next((item for item in dialog.children if item.role == Role.PANE and item.UIAAutomationId == "ContentScrollViewer"), False)
        if not data_area:
            # TRANSLATORS: Message spoken when broadcast window is not found
            message(_("Broadcast window not found"))
            return False
        url = next((item for item in data_area.children if item.UIAAutomationId == "Presenter"), None)
        key = _relative(url, "next", "next")
        if not (url and key and _relative(url, "previous") and _relative(key, "previous")):
            # TRANSLATORS: Message spoken when broadcast window is not found
            message(_("Broadcast window not found"))
            return False
        result_message = f"{url.previous.name}: {url.name}\n{key.previous.name}: {key.name}"
        api.copyToClip(result_message.strip())
        # TRANSLATORS: Message template for copying URL and key to clipboard
        text_message = _("%url and %key copied to clipboard")
        text_message = text_message.replace("%url", url.previous.name)
        text_message = text_message.replace("%key", key.previous.name)
        message(text_message)

    # Function for rewinding voice messages with Alt+Control+arrow keys
    @staticmethod
    def _is_visible_slider(obj):
        try:
            location = obj.location
            return bool(obj.UIAAutomationId == "Slider" and location and location.width > 0)
        except Exception:
            # UIA objects become stale whenever Unigram rebuilds the player header
            return False

    @staticmethod
    def _is_playback_slider(obj):
        # Current Unigram exposes the Seek slider as a custom control, not a slider (PR #20)
        try: return obj.role == Role.SLIDER or obj.name == "Seek"
        except Exception: return False

    def get_playback_slider(self):
        slider = self.saved_items.get("slider")
        if self._is_visible_slider(slider): return slider
        # The slider is only saved when NVDA has created it, which may never happen, so it is searched for directly
        candidates = [item for item in find_all_descendants_by_automation_id(_get_ui_root(), "Slider") if self._is_visible_slider(item)]
        # The name "Seek" may be translated in a localized Unigram, so any visible "Slider" is the fallback
        slider = next((item for item in candidates if self._is_playback_slider(item)), None) or (candidates[0] if candidates else None)
        if slider: self.saved_items.save("slider", slider)
        return slider

    def rewind_voice_message_alt_control(self, direction):
        slider = self.get_playback_slider()
        if not slider:
            # TRANSLATORS: Message spoken when nothing is playing
            message(_("Nothing is playing right now"))
            return
        # Move focus to slider; NVDA then announces the playback position
        slider.setFocus()
        # The user still holds Ctrl+Alt: without lifting them Unigram gets Ctrl+Alt+Arrow and ignores it
        send_key_without_held_modifiers("rightArrow" if direction == "rightArrow" else "leftArrow")

    @script(
        # TRANSLATORS: Input help message for fast forwarding voice messages
        description=_("Fast forward a voice message"),
        gesture="kb:control+ALT+rightArrow"
    )    
    def script_rewindVoiceMessageForward(self, gesture):
        self.rewind_voice_message_alt_control("rightArrow")

    @script(
        # TRANSLATORS: Input help message for rewinding voice messages
        description=_("Rewind voice message"),
        gesture="kb:control+ALT+leftArrow"
    )
    def script_rewindVoiceMessageBack(self, gesture):
        self.rewind_voice_message_alt_control("leftArrow")

    @script(
        # TRANSLATORS: Input help message for rewinding voice messages
        description=_("Rewinds voice message"),
        gesture="kb:alt+control+leftArrow"
    )
    def script_rewindVoiceMessageBackAltControl(self, gesture):
        self.rewind_voice_message_alt_control("leftArrow")

    @script(
        # TRANSLATORS: Input help message for fast forwarding voice messages
        description=_("Fast forwards voice message"),
        gesture="kb:alt+control+rightArrow"
    )
    def script_rewindVoiceMessageForwardAltControl(self, gesture):
        self.rewind_voice_message_alt_control("rightArrow")

    def processing_of_answer_options_in_surveys(self, obj):
        tmp_el = obj.firstChild
        processing_of_answer_options_in_surveys = False # Checking the correctness of the answer in the vote
        while tmp_el.next: # Going through the elements, checking if this option is the correct answer in the vote
            tmp_el = tmp_el.next
            if tmp_el.name == "\uf13e": processing_of_answer_options_in_surveys = True
        # TRANSLATORS: Label for correct answer in surveys
        _("Right answer") # This is necessary for this phrase to appear in the translation dictionary
        return f'{_("Right answer")+": " if processing_of_answer_options_in_surveys else ""}{obj.name}, '


    # A timer that checks if the voice message has been converted to text
    def waiting_for_recognition(self, obj):
        # Runs on the shared background poller (as in PR #18) and gives up
        # rather than polling for ever when the transcription never arrives.
        interval = .5  # seconds
        limit = 120  # one minute
        key = "recognition:%d" % id(obj)
        state = {"polls": 0}
        def tick():
            state["polls"] += 1
            if state["polls"] > limit: return
            try:
                if not obj or not obj.next: return
                is_recognized = obj.next.UIAAutomationId == "RecognizedText" and obj.next.name
            except Exception:
                # The element no longer exists (for example, the chat was switched), stop waiting
                return
            if is_recognized:
                def speak_result():
                    try: text = obj.next.name if obj and obj.next else ""
                    except Exception: text = ""
                    message(text)
                # core.callLater runs speak_result on NVDA's main thread
                core.callLater(400, speak_result)
                try: playWaveFile(baseDir+"RecognitionFinish.wav")
                except: pass
                return
            _BackgroundPoller.schedule(key, interval, tick)
        _BackgroundPoller.schedule(key, interval, tick)

    @script(
        # TRANSLATORS: Input help message for converting voice messages to text
        description=_("Convert voice message to text"),
        gesture="kb:NVDA+ALT+R"
    )
    def script_Recognize_voice_message(self, gesture):
        obj = api.getFocusObject()
        button = next((item for item in obj.children if item.UIAAutomationId == "Recognize"), None)
        if button:
            if State.PRESSED in button.states or button.next and button.next.UIAAutomationId == "RecognizedText":
                if button.next.UIAAutomationId == "RecognizedText" and button.next.name: 
                    # TRANSLATORS: Message spoken when voice message is already converted to text
                    message(_("This voice message is already converted to text"))
                elif button.next.UIAAutomationId == "RecognizedText" and button.next.name == "": 
                    # TRANSLATORS: Message spoken when voice message conversion is in process
                    message(_("Converting this voice message is already in process"))
                return
            button.doAction()
            obj.setFocus()
            try: playWaveFile(baseDir+"RecognitionStart.wav")
            except: message("Conversion started")
            self.waiting_for_recognition(button)
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))


    @script(
        # TRANSLATORS: Input help message for toggling automatic message reading
        description=_("Enable automatic reading of new messages in the current chat"),
        gesture="kb:ALT+L"
    )
    def script_toggle_live_chat(self, gesture):
        if Chat_update.toggle(self): 
            # TRANSLATORS: Message spoken when automatic reading of messages is enabled
            message(_("Automatic reading of messages is enabled"))
        else: 
            # TRANSLATORS: Message spoken when automatic reading of new messages is disabled
            message(_("Automatic reading of new messages is disabled"))
    
    @script(
        # TRANSLATORS: Input help message for showing help with shortcuts
        description=_("Show a list of all UnigramPlus shortcuts"),
        gesture="kb:ALT+H"
    )
    def script_help(self, gesture):
        a = next((item for item in list(addonHandler.getAvailableAddons()) if item.name == "unigramPlus"), None)
        a = a.getDocFilePath()
        # We replace the file extension, because we need an md file
        a = a[:-4]+"md"
        with open(a, "r", encoding="utf-8") as file:
            text = file.read()
        blocks = text.split("\n\n")
        count_rows = [len(item.split("\n")) for item in blocks]
        index = count_rows.index(max(count_rows))
        text = blocks[index]
        text = text.replace("* ", "")
        text = text.replace("## ", "")
        # TRANSLATORS: Title for shortcuts list window
        TextWindow(text.strip(), _("List of shortcuts"), readOnly=True)


    @script(
        # TRANSLATORS: Input help message for going to the end of chat
        description=_("Go to the end"),
        gesture="kb:ALT+end"
    )
    def script_to_down(self, gesture):
        # Since Unigram 12.7 the "Go to bottom" button is nested in the arrows overlay, so it is
        # searched in the whole window; it is hidden while the chat is already at the bottom (from PR #18)
        button = find_descendant_by_automation_id(_get_ui_root(), "MessagesButton")
        if _is_on_screen(button): button.doAction()
        else: self.script_toLastMessage(gesture)

    @script(
        # TRANSLATORS: Input help message for going to search results list
        description=_("Go to the list with search results"),
        gesture="kb:ALT+I"
    )
    def script_go_to_list_search_results(self, gesture):
        # From PR #18. Older Unigram versions exposed the result counter as a button. Current
        # versions expose a ListAutocomplete through the search field's UIA ControllerFor
        # relation. The list is collapsed until the field receives focus, so its location
        # and sibling position cannot be used to find it.
        elements = tuple(self.getElements())
        found_search_field = False
        for field in elements:
            try:
                if field.UIAAutomationId != "Field":
                    continue
                location = field.location
                if location and (location.width <= 0 or location.height <= 0):
                    continue
            except Exception:
                continue
            found_search_field = True
            try:
                controlled = tuple(field.controllerFor or ())
            except Exception:
                controlled = ()
            results_list = next((item for item in controlled
                if getattr(item, "UIAAutomationId", "") == "ListAutocomplete"), None)
            if results_list is None:
                # Some older UIA providers omit ControllerFor
                results_list = next((item for item in elements
                    if getattr(item, "UIAAutomationId", "") == "ListAutocomplete"), None)
            counter = field
            count = None
            for _step in range(_SEARCH_RESULT_COUNTER_SIBLING_LIMIT):
                counter = _relative(counter, "next")
                if not counter:
                    break
                count = _parse_search_result_counter(counter)
                if count is None:
                    continue
                if getattr(counter, "role", None) == Role.BUTTON:
                    # Older Unigram: the counter is the button that opens the list
                    try:
                        counter.doAction()
                        return True
                    except Exception:
                        break
                if count[1] <= 0:
                    # TRANSLATORS: Message spoken when the message search found nothing
                    message(_("No search results"))
                    return False
                break
            if results_list is not None or count is not None:
                try:
                    field.setFocus()
                except Exception:
                    continue
                # Down in the focused search field moves into the list of results
                queueHandler.queueFunction(queueHandler.eventQueue, self.keys["downArrow"].send)
                return True
        if found_search_field:
            # TRANSLATORS: Message spoken when the message search found nothing
            message(_("No search results"))
        else:
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))
        return False

    @script(
        # TRANSLATORS: Input help message for going to next search result
        description=_("Go to the next search result"),
        gesture="kb:F3"
    )
    def script_go_to_previous_search_result(self, gesture):
        btn = next((element for element in self.getElements()
            if element.UIAAutomationId == "SearchPrevious"and element.role == Role.BUTTON), None)
        if btn and State.FOCUSABLE in btn.states: btn.doAction()
        elif btn: 
            # TRANSLATORS: Message spoken when there is no next search result
            message(_("No next search result"))
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))
    
    @script(
        # TRANSLATORS: Input help message for going to previous search result
        description=_("Go to the previous search result"),
        gesture="kb:shift+F3"
    )
    def script_go_to_next_search_result(self, gesture):
        btn = next((element for element in self.getElements()
            if element.UIAAutomationId == "SearchNext"and element.role == Role.BUTTON), None)
        if btn and State.FOCUSABLE in btn.states: btn.doAction()
        elif btn: 
            # TRANSLATORS: Message spoken when there is no previous search result
            message(_("No previous search result"))
        else: 
            # TRANSLATORS: Message spoken when button is not found
            message(_("Button not found"))

    @script(
        # TRANSLATORS: Input help message for navigating to next chat
        description=_("Navigate to next chat in the list"),
        gesture="kb:alt+downArrow"
    )
    def script_navigateToNextChat(self, gesture):
        # 1. Pošalji komandu za promjenu razgovora
        gesture.send()
        
        # 2. Prekini govor
        speech.cancelSpeech()
        
        # 3. Funkcija koja će se izvršiti nakon kratkog kašnjenja
        def after_switch():
            # 4. Ponovno prekini govor, za svaki slučaj
            speech.cancelSpeech()
            
            # 5. Pokušaj prebaciti fokus na polje za unos poruke
            targetButton = self.saved_items.get("message box")
            if not targetButton or not targetButton.location or not targetButton.location.width:
                # Ako nije u cache-u, potraži ga
                for item in reversed(self.getElements()):
                    if item.role == Role.EDITABLETEXT and item.UIAAutomationId == "TextField":
                        targetButton = item
                        self.saved_items.save("message box", item)
                        break
            
            if targetButton:
                targetButton.setFocus()
            
            # 6. Ponovno prekini govor nakon postavljanja fokusa
            speech.cancelSpeech()
            
            # 7. Sada pročitaj naslov razgovora
            self.read_chat_title_after_switch()
        
        # Pokreni nakon 0.1 sekunde
        core.callLater(100, after_switch)

    @script(
        # TRANSLATORS: Input help message for navigating to previous chat
        description=_("Navigate to previous chat in the list"),
        gesture="kb:alt+upArrow"
    )
    def script_navigateToPreviousChat(self, gesture):
        # 1. Pošalji komandu za promjenu razgovora
        gesture.send()
        
        # 2. Prekini govor
        speech.cancelSpeech()
        
        # 3. Funkcija koja će se izvršiti nakon kratkog kašnjenja
        def after_switch():
            # 4. Ponovno prekini govor, za svaki slučaj
            speech.cancelSpeech()
            
            # 5. Pokušaj prebaciti fokus na polje za unos poruke
            targetButton = self.saved_items.get("message box")
            if not targetButton or not targetButton.location or not targetButton.location.width:
                # Ako nije u cache-u, potraži ga
                for item in reversed(self.getElements()):
                    if item.role == Role.EDITABLETEXT and item.UIAAutomationId == "TextField":
                        targetButton = item
                        self.saved_items.save("message box", item)
                        break
            
            if targetButton:
                targetButton.setFocus()
            
            # 6. Ponovno prekini govor nakon postavljanja fokusa
            speech.cancelSpeech()
            
            # 7. Sada pročitaj naslov razgovora
            self.read_chat_title_after_switch()
        
        # Pokreni nakon 0.1 sekunde
        core.callLater(100, after_switch)

    def read_chat_title_after_switch(self):
        """Pročitaj naslov razgovora nakon prebacivanja"""
        # Pronađi profile button
        profile_button = self.saved_items.get("profile name")
        if not profile_button or not profile_button.location or not profile_button.location.width:
            # Pokušaj pronaći profile button ako nije u cache-u
            profile_button = next((item for item in self.getElements() if item.role == Role.BUTTON and item.UIAAutomationId == "Profile"), None)
            if profile_button:
                self.saved_items.save("profile name", profile_button)
        
        if profile_button:
            # Dohvati trenutni naslov razgovora
            current_title = profile_button.name
            
            # Provjeri da li se naslov promijenio od zadnjeg izgovorenog
            if current_title != self.last_spoken_chat_title:
                # Izgovori naslov razgovora
                message(current_title)
                # Sačuvaj zadnji izgovoreni naslov
                self.last_spoken_chat_title = current_title