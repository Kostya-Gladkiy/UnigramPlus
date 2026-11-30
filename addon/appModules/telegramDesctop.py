# -*- coding:utf-8 -*-
import appModuleHandler
import api
from controlTypes import Role, State
import speech
import speech
import ui
from ui import message
from logHandler import log
from scriptHandler import script
import scriptHandler


names = {
	"list_messages": ("Messages", "Повідомлення"),
	"message_input": ("Message...", "Повідомлення..."),
	"chat_list": ("Chats", "Чати"),
}

class AppModule(appModuleHandler.AppModule):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.chat_list = None
		self.list_messages = None
		self.window = None
		self.message_input = None
		print("Initializing Telegram Desktop AppModule")
		
	@script(description=_("Перейти до чатів"), gesture="kb:ALT+1")
	def script_go_to_list_chats(self, gesture):
		if self.chat_list and self.chat_list.location:
			self.chat_list.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["chat_list"] and el.role == Role.LIST:
				el.setFocus();
				self.chat_list = el
				return
			el = el.simpleNext
	
	@script(description=_("Перейти до повідомлень"), gesture="kb:ALT+2")
	def script_go_to_list_messages(self, gesture):
		if self.list_messages and self.list_messages.location:
			self.list_messages.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["list_messages"] and el.role == Role.LIST:
				el.name = ""
				el.setFocus();
				self.list_messages = el
				return
			el = el.simpleNext
	
	@script(description=_("Перейти до поля вводу повідомлень"), gesture="kb:ALT+d")
	def script_go_to_message_input(self, gesture):
		if self.message_input and self.message_input.location:
			self.message_input.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["message_input"] and el.role == Role.EDITABLETEXT:
				el.setFocus();
				self.message_input = el
				return
			el = el.simpleNext
	

	def get_object(self, name):
		window = api.getForegroundObject().children
		for child in window:
			if child.name == name:
				return child
		return None

	def event_gainFocus(self, obj, nextHandler):
		# print(obj.name, obj.role)
		if obj.role == Role.LISTITEM:
			speech.cancelSpeech()
		nextHandler()

	def get_window(self):
		if self.window and self.window.location:
			return self.window
		focus = api.getFocusObject().simpleParent
		while focus:
			if focus.role == Role.WINDOW:
				window = focus
				self.window = window
				return window
			focus = focus.simpleParent