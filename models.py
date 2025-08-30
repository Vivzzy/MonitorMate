class WindowData:
    """Хранит данные об окне"""
    def __init__(self, hwnd, rect=None, monitor_rect=None):
        self.hwnd = hwnd
        self.rect = rect                  # rect окна
        self.monitor_rect = monitor_rect  # исходный монитор