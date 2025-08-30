import time
import win32gui
import win32api
import win32con
from monitorcontrol import get_monitors
from logic import (
    update_monitors,
    update_monitor_windows,
    move_window_safe,
    monitor_windows,
    monitors_cache,
    MONITOR_CACHE_TIMEOUT,
    get_window_rect
)

# Состояние мониторов
monitor_power_state = {}          # rect -> 0/1
prev_monitor_power_state = {}     # предыдущие состояния
monitor_fail_count = {}           # rect -> количество подряд неудачных ответов
FAILED_THRESHOLD = 3              # монитор считается выключенным после 3 подряд ошибок
moved_windows = {}                # hwnd -> исходный монитор

def refresh_monitor_power_state():
    """Обновляет power mode всех мониторов с учётом fail count"""
    global monitor_power_state, monitor_fail_count
    monitor_power_state.clear()

    api_monitors = list(win32api.EnumDisplayMonitors())
    ddc_monitors = list(get_monitors())

    for i, (hMon, hdc, rect) in enumerate(api_monitors):
        power = 1  # по умолчанию включен
        if i < len(ddc_monitors):
            try:
                with ddc_monitors[i]:
                    pm = ddc_monitors[i].get_power_mode()
                    power = 1 if pm == 1 else 0
                    monitor_fail_count[rect] = 0  # сброс ошибок
            except Exception as e:
                # увеличиваем счётчик ошибок
                count = monitor_fail_count.get(rect, 0) + 1
                monitor_fail_count[rect] = count
                if count >= FAILED_THRESHOLD:
                    power = 0
                else:
                    power = 1  # временно считаем включенным
                print(f"[WARN] Монитор {i} ({rect}) не ответил: {e} (fail {monitor_fail_count[rect]})")
        monitor_power_state[rect] = power

def debug_print_windows():
    print("=== Состояние окон по мониторам ===")
    for m_rect, wds in monitor_windows.items():
        print(f"Монитор {m_rect}:")
        for wd in wds:
            rect = get_window_rect(wd.hwnd)
            if rect:
                style = win32gui.GetWindowLong(wd.hwnd, win32con.GWL_STYLE)
                maximized = bool(style & win32con.WS_MAXIMIZE)
                print(f"  hwnd={wd.hwnd} rect={rect} {'[MAX]' if maximized else ''}")
            else:
                print(f"  hwnd={wd.hwnd} невозможно получить rect")
    print("=== Конец ===\n")

if __name__ == "__main__":
    refresh_monitor_power_state()
    prev_monitor_power_state = monitor_power_state.copy()

    while True:
        update_monitors()

        # Получаем все окна
        windows = []
        def callback(hwnd, extra):
            windows.append(hwnd)
            return True
        win32gui.EnumWindows(callback, None)

        # Обновляем список окон на мониторах
        for hwnd in windows:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                update_monitor_windows(hwnd)

        debug_print_windows()
        refresh_monitor_power_state()

        # Перенос/возврат окон только при изменении состояния монитора
        for m_rect, power in monitor_power_state.items():
            prev_power = prev_monitor_power_state.get(m_rect, power)
            if power != prev_power:
                if power == 0:  # монитор выключен
                    for wd in monitor_windows[m_rect]:
                        hwnd = wd.hwnd
                        active_monitors = [r for r, p in monitor_power_state.items() if p == 1]
                        if active_monitors and hwnd not in moved_windows:
                            print(f"[DEBUG] Перенос окна {hwnd} с {m_rect} на {active_monitors[0]}")
                            move_window_safe(hwnd, active_monitors[0])
                            moved_windows[hwnd] = m_rect
                            # удаляем из текущего списка, чтобы не попало обратно
                            monitor_windows[m_rect] = [w for w in monitor_windows[m_rect] if w.hwnd != hwnd]
                elif power == 1:  # монитор включен
                    to_return = [hwnd for hwnd, orig in moved_windows.items() if orig == m_rect]
                    for hwnd in to_return:
                        print(f"[DEBUG] Возврат окна {hwnd} на {m_rect}")
                        move_window_safe(hwnd, m_rect)
                        update_monitor_windows(hwnd)  # добавляем обратно в список монитора
                        del moved_windows[hwnd]

        prev_monitor_power_state = monitor_power_state.copy()
        time.sleep(MONITOR_CACHE_TIMEOUT + 0.1)