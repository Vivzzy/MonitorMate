import win32gui
import win32api
import win32con
import time
from collections import defaultdict
from models import WindowData

ANIMATION_DELAY = 0.01
MONITOR_CACHE_TIMEOUT = 1

monitor_windows = defaultdict(list)  # rect -> [WindowData]
monitors_cache = {}                   # rect -> {'rect':..., 'work_area':...}
last_update_time = 0

def update_monitors():
    """Обновляет список мониторов и их рабочие области"""
    global monitors_cache, last_update_time
    current_time = time.time()
    if current_time - last_update_time > MONITOR_CACHE_TIMEOUT:
        monitors_cache.clear()
        for (hMon, hdc, rect) in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(hMon)
            monitors_cache[rect] = {
                'rect': info['Monitor'],
                'work_area': info['Work']
            }
        last_update_time = current_time

def get_window_rect(hwnd):
    """Возвращает rect окна, корректно для максимизированных окон и больших координат"""
    try:
        placement = win32gui.GetWindowPlacement(hwnd)
        rect = placement[4]  # normal_position
        return rect
    except Exception as e:
        print(f"[WARN] Не удалось получить rect окна {hwnd}: {e}")
        return None

def find_monitor_for_window(hwnd):
    """Определяет монитор для окна по центру и fallback на max площадь пересечения"""
    rect = get_window_rect(hwnd)
    if rect is None:
        return None

    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    maximized = bool(style & win32con.WS_MAXIMIZE)

    update_monitors()

    # берем центр окна
    cx = (rect[0] + rect[2]) // 2
    cy = (rect[1] + rect[3]) // 2

    for m_rect, monitor in monitors_cache.items():
        left, top, right, bottom = monitor['work_area']
        if left <= cx <= right and top <= cy <= bottom:
            return m_rect

    # fallback: монитор с наибольшей площадью пересечения
    max_area = 0
    best_monitor = None
    for m_rect, monitor in monitors_cache.items():
        l1, t1, r1, b1 = rect
        l2, t2, r2, b2 = monitor['work_area']
        inter_w = max(0, min(r1,r2)-max(l1,l2))
        inter_h = max(0, min(b1,b2)-max(t1,t2))
        area = inter_w*inter_h
        if area > max_area:
            max_area = area
            best_monitor = m_rect
    return best_monitor

def move_window_safe(hwnd, dest_monitor_rect):
    """Перенос окна с анимацией и сохранением состояния макс"""
    if dest_monitor_rect not in monitors_cache:
        return

    rect = get_window_rect(hwnd)
    if rect is None:
        return

    dest_monitor = monitors_cache[dest_monitor_rect]
    target_x, target_y = dest_monitor['work_area'][:2]
    width = rect[2] - rect[0]
    height = rect[3] - rect[1]

    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    maximized = bool(style & win32con.WS_MAXIMIZE)
    if maximized:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.05)

    start_x, start_y = rect[:2]
    frames = 30
    for frame in range(frames + 1):
        progress = frame / frames
        cur_x = int(start_x + (target_x - start_x) * progress)
        cur_y = int(start_y + (target_y - start_y) * progress)
        win32gui.MoveWindow(hwnd, cur_x, cur_y, width, height, True)
        time.sleep(ANIMATION_DELAY)

    if maximized:
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)

def update_monitor_windows(hwnd):
    """Обновление списка окон по мониторам"""
    monitor_rect = find_monitor_for_window(hwnd)
    if monitor_rect:
        rect = get_window_rect(hwnd)
        if rect is None:
            return
        if hwnd not in [wd.hwnd for wd in monitor_windows[monitor_rect]]:
            monitor_windows[monitor_rect].append(WindowData(hwnd, rect, monitor_rect))