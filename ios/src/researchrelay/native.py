"""iPhone services for the dashboard: the Keychain, the share sheet and background time.

`Dashboard(root, native=Device(app))` reaches these through the routes under /api/native/
in dashboard/server.py. They never run on a desktop, where the dashboard has no `native`.
Nothing here logs, prints or writes a key anywhere but the Keychain and os.environ.
"""

import os
import re
import shutil
import tempfile
import threading
import time
import traceback
import uuid
from ctypes import POINTER, byref, c_int32, c_void_p
from pathlib import Path

from rubicon.objc import (
    Block,
    CGPoint,
    CGRect,
    CGSize,
    NSRange,
    ObjCClass,
    ObjCInstance,
    objc_const,
)
from rubicon.objc.runtime import load_library, objc_id

Security = load_library("Security")
CoreFoundation = load_library("CoreFoundation")
UIKit = load_library("UIKit")

NSArray = ObjCClass("NSArray")
NSDictionary = ObjCClass("NSDictionary")
NSLocale = ObjCClass("NSLocale")
NSMutableData = ObjCClass("NSMutableData")
NSMutableDictionary = ObjCClass("NSMutableDictionary")
NSString = ObjCClass("NSString")
NSURL = ObjCClass("NSURL")
NSValue = ObjCClass("NSValue")
UIActivityViewController = ObjCClass("UIActivityViewController")
UIApplication = ObjCClass("UIApplication")
UIPrintPageRenderer = ObjCClass("UIPrintPageRenderer")

for function, restype, argtypes in [
    (Security.SecItemAdd, c_int32, [objc_id, c_void_p]),
    (Security.SecItemCopyMatching, c_int32, [objc_id, POINTER(objc_id)]),
    (Security.SecItemUpdate, c_int32, [objc_id, objc_id]),
    (Security.SecItemDelete, c_int32, [objc_id]),
    (UIKit.UIGraphicsBeginPDFContextToData, None, [objc_id, CGRect, objc_id]),
    (UIKit.UIGraphicsBeginPDFPage, None, []),
    (UIKit.UIGraphicsGetPDFContextBounds, CGRect, []),
    (UIKit.UIGraphicsEndPDFContext, None, []),
]:
    function.restype, function.argtypes = restype, argtypes

KEYS = ("HF_TOKEN", "SERPAPI_API_KEY")
SERVICE = "Research Relay API keys"
UTF8 = 4  # NSUTF8StringEncoding
SUCCESS, NOT_FOUND = 0, -25300  # errSecSuccess, errSecItemNotFound
LETTER, A4 = (612, 792), (595.28, 841.89)  # Paper sizes in points.
LETTER_REGIONS = {"US", "CA", "MX", "CL", "CO", "PH", "VE", "GT", "CR", "PA", "PR", "DO", "SV"}
MARGIN = 16 / 25.4 * 72  # The 16 mm side margin from @page in styles.css.


class KeychainError(RuntimeError):
    def __init__(self, action: str, status: int):
        super().__init__(f"The Keychain refused to {action} a key (status {status}).")


class Keychain:
    """Generic passwords for this app only, kept on this device and out of backups."""

    def query(self, account: str):
        query = NSMutableDictionary.dictionary()
        query.setObject(objc_const(Security, "kSecClassGenericPassword"),
                        forKey=objc_const(Security, "kSecClass"))
        query.setObject(SERVICE, forKey=objc_const(Security, "kSecAttrService"))
        query.setObject(account, forKey=objc_const(Security, "kSecAttrAccount"))
        return query

    def read(self, account: str) -> str | None:
        query = self.query(account)
        query.setObject(objc_const(CoreFoundation, "kCFBooleanTrue"),
                        forKey=objc_const(Security, "kSecReturnData"))
        query.setObject(objc_const(Security, "kSecMatchLimitOne"),
                        forKey=objc_const(Security, "kSecMatchLimit"))
        found = objc_id()
        status = Security.SecItemCopyMatching(query, byref(found))
        if status == NOT_FOUND:
            return None
        if status != SUCCESS:
            raise KeychainError("read", status)
        return str(NSString.alloc().initWithData(ObjCInstance(found), encoding=UTF8))

    def write(self, account: str, value: str) -> None:
        attributes = NSMutableDictionary.dictionary()
        attributes.setObject(NSString.stringWithString(value).dataUsingEncoding(UTF8),
                             forKey=objc_const(Security, "kSecValueData"))
        # Readable once the phone has been unlocked after a restart, so a stage can finish
        # in the background; never copied to backups or another device.
        attributes.setObject(objc_const(Security, "kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly"),
                             forKey=objc_const(Security, "kSecAttrAccessible"))
        query = self.query(account)
        status = Security.SecItemUpdate(query, attributes)
        if status == NOT_FOUND:
            query.addEntriesFromDictionary(attributes)
            status = Security.SecItemAdd(query, None)
        if status != SUCCESS:
            raise KeychainError("save", status)

    def delete(self, account: str) -> None:
        status = Security.SecItemDelete(self.query(account))
        if status not in {SUCCESS, NOT_FOUND}:
            raise KeychainError("remove", status)


def value(owner, name: str):
    """Read a property such as NSLocale.currentLocale or sheet.popoverPresentationController.

    Rubicon returns some properties as values and others as methods, depending on how the
    SDK declares them and on private subclasses, so accept either. For the same reason,
    properties are set here with explicit setters: assigning to one rubicon does not
    recognise only stores a Python attribute and changes nothing.
    """
    found = getattr(owner, name)
    return found() if callable(found) else found


def application():
    return value(UIApplication, "sharedApplication")


def share_name(title: str, suffix: str) -> str:
    name = re.sub(r"\s+", " ", re.sub(r"[^\w .,()'-]+", " ", title)).strip(" .")[:100]
    return f"{name or 'Research report'}{suffix}"


class Device:
    """The `native` hook Dashboard calls. Request threads call in; UIKit work runs on main."""

    def __init__(self, app):
        self.app = app  # The toga.App, whose event loop runs on the main thread.
        self.keychain = Keychain()
        self.shares = Path(tempfile.gettempdir()) / "share"
        self.background_lock = threading.Lock()
        self.background_task = 0
        self.expired = Block(self.end_background, None)

    def capabilities(self) -> dict[str, bool]:
        return {"keys": True, "share": True}

    # --- Keys -----------------------------------------------------------------------------
    def load_keys(self) -> None:
        """Put saved keys in os.environ, where the pipeline reads them. Call before Dashboard."""
        for variable in KEYS:
            value = self.keychain.read(variable)
            if value:
                os.environ[variable] = value

    def save_keys(self, changes: dict[str, str | None]) -> None:
        for variable, value in changes.items():
            if variable not in KEYS:
                raise ValueError(f"Unknown key {variable!r}.")
            if value is None:
                self.keychain.delete(variable)
                os.environ.pop(variable, None)  # An empty value would hide every string.
            else:
                self.keychain.write(variable, value)
                os.environ[variable] = value

    # --- Sharing --------------------------------------------------------------------------
    def on_main(self, work, timeout=60):
        if threading.current_thread() is threading.main_thread():
            return work()
        done, outcome = threading.Event(), {}

        def run():
            try:
                outcome["value"] = work()
            except BaseException as exc:  # Handed back to the request thread below.
                traceback.print_exc()  # Sharing never handles keys, so the log may say why.
                outcome["error"] = exc
            finally:
                done.set()

        self.app.loop.call_soon_threadsafe(run)
        if not done.wait(timeout):
            raise TimeoutError("The app did not respond in time.")
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("value")

    def fresh_path(self, name: str) -> Path:
        """A new folder per share; earlier shared copies are deleted."""
        shutil.rmtree(self.shares, ignore_errors=True)
        folder = self.shares / uuid.uuid4().hex
        folder.mkdir(parents=True)
        return folder / name

    def share_pdf(self, title: str) -> None:
        def work():
            path = self.fresh_path(share_name(title, ".pdf"))
            self.render_pdf(path)
            self.present(path)
        self.on_main(work)

    def share_file(self, name: str, content: str) -> None:
        def work():
            path = self.fresh_path(name)
            path.write_text(content, encoding="utf-8")
            self.present(path)
        self.on_main(work)

    def render_pdf(self, path: Path) -> int:
        """Lay out the page with its print styles, which show only #print-root."""
        region = str(value(NSLocale, "currentLocale").countryCode or "")
        width, height = LETTER if region in LETTER_REGIONS else A4
        paper = CGRect(CGPoint(0, 0), CGSize(width, height))
        printable = CGRect(CGPoint(MARGIN, MARGIN), CGSize(width - 2 * MARGIN, height - 2 * MARGIN))
        renderer = UIPrintPageRenderer.alloc().init()
        renderer.addPrintFormatter(self.app.webview._impl.native.viewPrintFormatter(),
                                   startingAtPageAtIndex=0)
        renderer.setValue(NSValue.valueWithCGRect(paper), forKey="paperRect")
        renderer.setValue(NSValue.valueWithCGRect(printable), forKey="printableRect")
        data = NSMutableData.data()
        UIKit.UIGraphicsBeginPDFContextToData(data, paper, None)
        try:
            pages = renderer.numberOfPages
            renderer.prepareForDrawingPages(NSRange(0, pages))
            bounds = UIKit.UIGraphicsGetPDFContextBounds()
            for index in range(pages):
                UIKit.UIGraphicsBeginPDFPage()
                renderer.drawPageAtIndex(index, inRect=bounds)
        finally:
            UIKit.UIGraphicsEndPDFContext()
        if not pages or not data.writeToFile(str(path), atomically=True):
            raise RuntimeError("The report could not be laid out as a PDF.")
        return pages

    def present(self, path: Path) -> None:
        sheet = UIActivityViewController.alloc().initWithActivityItems(
            NSArray.arrayWithObject(NSURL.fileURLWithPath(str(path))), applicationActivities=None)
        presenter = value(self.app.main_window._impl.native, "rootViewController")
        while value(presenter, "presentedViewController") is not None:
            presenter = value(presenter, "presentedViewController")
        # The sheet is a popover on an iPad, and from iOS 26 on an iPhone too, so it needs a
        # place to point at: the bottom middle of the page.
        popover = value(sheet, "popoverPresentationController")
        if popover is not None:
            web = self.app.webview._impl.native
            size = value(web, "bounds").size
            popover.setSourceView(web)
            popover.setSourceRect(CGRect(CGPoint(size.width / 2, size.height - 1), CGSize(1, 1)))
        presenter.presentViewController(sheet, animated=True, completion=None)

    def open_external(self, url: str) -> None:
        application().openURL(
            NSURL.URLWithString(url), options=NSDictionary.dictionary(), completionHandler=None)

    # --- Background time ------------------------------------------------------------------
    def begin_background(self, busy) -> None:
        """Ask iOS for time to finish a running stage after the app leaves the screen.

        iOS grants about 30 seconds. A stage that needs longer is suspended with the app and
        either continues on return or fails, and Retry in the dashboard runs it again.
        """
        with self.background_lock:
            if self.background_task or not busy():
                return
            self.background_task = application().beginBackgroundTaskWithName(
                "Research stage", expirationHandler=self.expired)
        threading.Thread(target=self.watch_background, args=(busy,), name="background",
                         daemon=True).start()

    def watch_background(self, busy) -> None:
        while self.background_task and busy():
            time.sleep(0.5)
        self.end_background()

    def end_background(self) -> None:
        with self.background_lock:
            task, self.background_task = self.background_task, 0
        if task:
            application().endBackgroundTask(task)
