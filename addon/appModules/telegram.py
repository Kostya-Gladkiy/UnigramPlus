import appModuleHandler

class AppModule(appModuleHandler.AppModule):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		product_name = getattr(self, "productName", "")
		
		# Check if "Unigram" is part of the product name (e.g., '38833FF26BA1D.UnigramPreview')
		if "Unigram" in product_name:
			try:
				from .unigram import AppModule as UnigramAppModule
				self.__class__ = UnigramAppModule
				UnigramAppModule.__init__(self, *args, **kwargs)
			except ImportError:
				pass
		else:
			try:
				from .telegramDesctop import AppModule as TelegramDesktopAppModule
				self.__class__ = TelegramDesktopAppModule
				TelegramDesktopAppModule.__init__(self, *args, **kwargs)
			except ImportError:
				pass