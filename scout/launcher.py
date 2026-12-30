"""Native desktop lifecycle. Only the main thread calls Tk."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
from queue import SimpleQueue
import shutil
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import webbrowser

from . import __version__, desktop_update, release_update

URL = "http://127.0.0.1:8765/"
LICENSE = "https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md"
RELEASES = "https://github.com/bighead514188/RoundScope/releases/latest"


def prepare_snapshot(db, progress, cancel):
    from tools.fetch_arena import select_series
    from valprep.build import build

    if db.exists():
        return
    base = (Path.home() / "Library/Application Support" if sys.platform == "darwin"
            else Path(os.getenv("LOCALAPPDATA", Path.home())))
    cache = base / "RoundScope/stl-hackathon-2026-grid-starter"
    root = Path(os.getenv("STL_DATA_DIR") or cache).resolve()

    def received(index, total):
        progress("正在下载和核验比赛数据", f"已完成 {index} / {total} 场系列赛，已缓存的数据会复用。", index / total)

    def processed(index, total):
        if cancel.is_set():
            raise InterruptedError
        if index == total:
            progress("正在核验比分与时间切片", "通过检查后会保存到程序旁的 arena.duckdb。", None)
        else:
            progress("正在建立比赛数据库", f"已处理 {index} / {total} 场系列赛", index / total)

    # Test write access before downloading, and publish only a complete, non-empty snapshot.
    db.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=db.parent) as work:
        progress("正在读取赛事目录", "正在连接 Cloud9 数据源并检查本地缓存。", None)
        ids = select_series(root, True, progress=received, cancel=cancel)
        if cancel.is_set() or db.exists():
            return
        progress("正在建立比赛数据库", f"共 {len(ids)} 场系列赛", 0)
        staged = Path(work) / db.name
        stats, _ = build(root, ids, staged, progress=processed)
        if not stats[2]:
            raise ValueError("No valid rounds")
        if not cancel.is_set() and not db.exists():
            staged.rename(db)


def already_running():
    if os.getenv("ROUNDSCOPE_PASSWORD"):
        return False
    try:
        with closing(HTTPConnection("127.0.0.1", 8765, timeout=1)) as conn:
            conn.request("GET", "/mark.svg")
            with conn.getresponse() as response:
                mark = Path(__file__).resolve().parents[1] / "web/mark.svg"
                return response.status == 200 and response.read(8192) == mark.read_bytes()
    except (OSError, HTTPException):
        return False


def serve(db, stop, ready, port=8765):
    """Keep the server loop, socket cleanup and DuckDB owner on one worker."""
    from waitress import create_server, wasyncore
    from .server import create_app, COACH_BODY_LIMIT
    from .service import Scout

    # Bind before Waitress starts its thread pool, including on retries after a port conflict.
    with socket.socket() as listener, closing(Scout(db)) as scout:
        option = socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR
        listener.setsockopt(socket.SOL_SOCKET, option, 1)
        listener.bind(("127.0.0.1", port))
        if stop.is_set():
            return
        sockets = {}
        app = create_app(scout, password=os.getenv("ROUNDSCOPE_PASSWORD", ""), desktop_api=True)
        server = create_server(app, map=sockets, sockets=[listener], threads=8,
                               connection_limit=64, channel_timeout=195, max_request_header_size=16384,
                               max_request_body_size=COACH_BODY_LIMIT)
        try:
            ready(len(scout.teams), scout.info["stats"]["rounds"])
            while not stop.is_set():
                wasyncore.loop(timeout=.2, map=sockets, count=1)
        finally:
            server.task_dispatcher.shutdown(timeout=195)
            wasyncore.close_all(sockets)


def _worker(fn):
    thread = Thread(target=fn, daemon=True)
    thread.start()
    return thread


class Controller:
    def __init__(self, root, view):
        self.root, self.view = root, view
        self.events = SimpleQueue()
        self.db = desktop_update.directory() / "arena.duckdb"
        self.app, self.target = desktop_update.installation()
        self.cancel = Event()
        self.server_stop = Event()
        self.job = self.updater = None
        self.release = None
        self.checking = self.closing = self.installing = False
        self.previous = None
        self.opened = False
        self.stage = "starting"
        self.status = ("检查更新", "正在检查 GitHub 最新正式版…", False)

    def start(self):
        if self.target == "windows-x64":
            _worker(lambda: desktop_update.cleanup_windows(self.app))
        self.check()
        self.start_service()
        self.root.after(40, self.poll)

    def display(self, stage, title, detail="", progress=None):
        self.stage = stage
        self.view.show(stage, title, detail, progress)
        self.footer()

    def footer(self):
        if self.stage == "updating":
            self.view.update_status("正在更新", "校验通过后将自动重启。", False)
        elif self.release and self.stage == "existing":
            self.view.update_status("更新到最新版", "请在原启动窗口中更新，或先退出其他实例。", False)
        else:
            label, info, enabled = self.status
            self.view.update_status(label, info, enabled and self.stage not in ("starting", "preparing", "loading"))

    def check(self):
        if not self.target:
            self.status = ("打开发布页", "源码或非标准安装，请从 GitHub 获取桌面版。", True)
            self.footer()
            return
        self.checking = True
        self.status = ("正在检查", "正在检查 GitHub 最新正式版…", False)
        self.footer()

        def fetch():
            try:
                self.events.put(("checked", release_update.latest(__version__, self.target)))
            except Exception:
                self.events.put(("offline",))

        _worker(fetch)

    def start_service(self, prepare=False):
        self.server_stop.clear()
        self.display("preparing" if prepare else "starting", "正在检查本地数据")

        def run():
            def progress(*args):
                self.events.put(("preparing", *args))

            try:
                if already_running():
                    self.events.put(("existing", "工作台已打开", "另一个 RoundScope 正在运行。可直接打开浏览器访问。"))
                    return
                if prepare:
                    prepare_snapshot(self.db, progress, self.cancel)
                if self.cancel.is_set():
                    return
                if not self.db.is_file():
                    self.events.put(("missing", "准备比赛数据", "可将已有的 arena.duckdb 放在程序旁并重新启动，或在获授权后下载。"))
                    return
                self.events.put(("loading", "正在载入比赛数据", "正在读取 arena.duckdb，整理战队和选手索引。"))
                serve(self.db, self.server_stop, lambda teams, rounds: self.events.put(
                    ("running", "工作台已就绪", f"{teams} 支战队  ·  {rounds:,} 个回合　 {URL}")))
            except Exception as exc:
                if isinstance(exc, OSError) and exc.errno in (48, 98, 10048):
                    detail = "端口 8765 已被占用，请关闭其他服务后重试。"
                elif isinstance(exc, PermissionError) or isinstance(exc, OSError) and exc.errno == 30:
                    detail = "无法写入文件。请完整解压并将程序和数据移到可写的本地文件夹后重新打开。"
                elif not self.db.is_file():
                    detail = "请检查网络、磁盘空间和目录写入权限。已核验的数据会在重试时复用。"
                else:
                    detail = "请检查 arena.duckdb 是否完整、版本兼容，以及本机端口 8765 是否可用。"
                self.events.put(("error", "暂时无法启动", detail))

        self.job = _worker(run)

    def update(self):
        self.previous = self.stage
        self.display("updating", f"正在下载 v{self.release.version}", "来源  GitHub Releases", 0)

        def download():
            def progress(done, total):
                if done == total:
                    self.events.put(("updating", "正在验证新版程序", "正在核对 SHA-256 并检查安装包。"))
                else:
                    detail = f"{done/1048576:.1f} / {total/1048576:.1f} MB"
                    self.events.put(("updating", f"正在下载 v{self.release.version}", detail, done / total))
            try:
                staged = desktop_update.download(self.app, self.release, progress, self.cancel)
                self.events.put(("install", staged))
            except Exception:
                self.events.put(("failed",))

        self.updater = _worker(download)

    def action(self, name):
        if self.closing or self.installing:
            return
        if name == "close":
            self.closing = True
            self.cancel.set()
            self.server_stop.set()
            self.display("starting", "正在退出", "正在安全结束当前任务。")
        elif name == "license":
            webbrowser.open(LICENSE)
        elif name == "prepare" and self.stage == "missing":
            self.start_service(prepare=True)
        elif name == "retry" and self.stage == "error":
            self.start_service()
        elif name == "open" and self.stage in ("running", "existing"):
            self.opened = True
            webbrowser.open(URL)
        elif name == "update" and not self.checking and self.stage in ("missing", "running", "error", "existing"):
            if not self.target:
                webbrowser.open(RELEASES)
            elif not self.release:
                self.check()
            elif self.stage != "existing":
                self.update()

    def handle(self, event, *args):
        if event in ("checked", "offline"):
            self.checking = False
            if event == "offline":
                self.status = ("重新检查", "暂时无法检查更新，当前版本仍可使用。", True)
            else:
                self.release = args[0]
                self.status = (("更新到最新版", f"发现新版本 v{self.release.version}，更新会保留本地数据库。", True)
                               if self.release else ("检查更新", "已是最新正式版", True))
            self.footer()
        elif event == "install":
            self.installing = True
            self.server_stop.set()
            self.display("updating", "正在安装并重启", "正在保留数据库并替换程序，请稍候。")
            self.root.after(50, lambda: self.finish(args[0]))
        elif event == "failed":
            self.status = ("重试更新", "下载或校验失败，请检查网络和安装目录写入权限。", True)
            if self.previous == "running":
                self.display("running", "当前版本仍在运行", URL)
            else:
                self.display("error", "更新未完成", "原程序和比赛数据未变。点重试可继续使用当前版本。")
        else:
            self.display(event, *args)
            if event in ("running", "existing"):
                # Give the release check a short head start, never block startup offline.
                self.root.after(1200 if self.checking else 100, self.auto_open)

    def auto_open(self):
        if not self.opened and not self.release and not self.closing and self.stage in ("running", "existing"):
            self.action("open")

    def finish(self, staged):
        if self.job and self.job.is_alive():
            self.root.after(100, lambda: self.finish(staged))
            return
        try:
            desktop_update.install(self.app, staged)
        except Exception:
            self.installing = False
            self.display("error", "无法完成安装", "请退出其他实例并检查写入权限。点重试可重新启动当前版本。")
        else:
            self.root.destroy()

    def poll(self):
        while not self.events.empty():
            event, *args = self.events.get()
            if not self.closing:
                self.handle(event, *args)
            elif event == "install":
                shutil.rmtree(args[0].parent, ignore_errors=True)
        if (self.closing and not any(worker and worker.is_alive() for worker in (self.job, self.updater))
                and self.events.empty()):
            self.root.destroy()
            return
        self.root.after(50, self.poll)


def launch(check=False):
    import tkinter as tk
    from .launcher_ui import Launcher

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        if check and "display" in str(exc).lower():
            return 77
        raise
    if check:
        # The incoming package must also be able to import the actual desktop dependencies.
        import waitress
        from .service import Scout
        from .server import create_app
        root.withdraw()
    view = Launcher(root, __version__, lambda action: controller.action(action))
    controller = Controller(root, view)
    if check:
        view.show("missing", "准备比赛数据")
        root.update_idletasks()
        root.destroy()
        return 0
    root.after(10, controller.start)
    root.mainloop()
    return 0
