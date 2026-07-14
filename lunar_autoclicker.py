import objc
from AppKit import *
import Quartz
import ApplicationServices
from PyObjCTools import AppHelper
import time
import threading
import random
import sys
import traceback

# ==========================================
# Global Thread-Safe State
# ==========================================
app_state = {
    "target_app": "Minecraft",
    "cps": 15.0,
    "jitter": 10.0,
    "paused": False,
    "bind_keycode": 109,
    "bind_char": "`",
    "is_listening_for_bind": False,
    "running": True,
    "active_app_name": "",  
    "active_app_path": ""   
}

# Mac Hardware Keycodes for UI Mapping
KEY_MAP = {
    122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5",
    97: "F6", 98: "F7", 100: "F8", 101: "F9", 109: "F10",
    103: "F11", 111: "F12",
    49: "Space", 53: "Esc", 36: "Return", 51: "Backspace",
    48: "Tab", 123: "Left", 124: "Right", 125: "Down", 126: "Up",
    55: "Cmd", 58: "Opt", 59: "Ctrl", 56: "Shift"
}

# ==========================================
# Standalone UI Helper
# ==========================================
def create_label(frame, text):
    label = NSTextField.alloc().initWithFrame_(frame)
    label.setStringValue_(text)
    label.setEditable_(False)
    label.setBordered_(False)
    label.setDrawsBackground_(False)
    return label

# ==========================================
# Background Autoclicker Thread
# ==========================================
def autoclicker_loop():
    event_source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
    hold_start_time = 0
    was_held = False
    
    while app_state["running"]:
        with objc.autorelease_pool():
            # 1. Read the TRUE physical hardware state
            is_physically_held = Quartz.CGEventSourceButtonState(
                Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGMouseButtonLeft
            )
            
            is_sustained_hold = False
            if is_physically_held:
                if not was_held:
                    hold_start_time = time.time()
                    was_held = True
                elif (time.time() - hold_start_time) > 0.15:
                    is_sustained_hold = True
            else:
                was_held = False
                hold_start_time = 0
                
            if not is_sustained_hold or app_state["paused"]:
                time.sleep(0.01)
                continue
                
            target = app_state["target_app"]
            active_name = app_state["active_app_name"]
            active_path = app_state["active_app_path"]
            
            if not target:
                time.sleep(0.01)
                continue
                
            is_target = (target.lower() == active_name.lower()) or \
                        (target.lower() == "java" and active_name.lower() in ["java", "lunar client"]) or \
                        (target.lower() == "minecraft" and "lunarclient" in active_path.lower())
            
            if not is_target:
                time.sleep(0.01)
                continue
                
            current_event = Quartz.CGEventCreate(None)
            pos = Quartz.CGEventGetLocation(current_event)
            
            mouse_down = Quartz.CGEventCreateMouseEvent(event_source, Quartz.kCGEventLeftMouseDown, pos, Quartz.kCGMouseButtonLeft)
            mouse_up = Quartz.CGEventCreateMouseEvent(event_source, Quartz.kCGEventLeftMouseUp, pos, Quartz.kCGMouseButtonLeft)
            
            # THE FIX: Inject at the Software Session level (kCGSessionEventTap) so the synthetic "mouse up" 
            # does not accidentally trigger the HID hardware scanner above.
            Quartz.CGEventPost(Quartz.kCGSessionEventTap, mouse_down)
            
            # Hold the click for 10ms to prevent Minecraft Java engine lag
            time.sleep(0.01)
            
            Quartz.CGEventPost(Quartz.kCGSessionEventTap, mouse_up)
            
            base_delay = 1.0 / app_state["cps"]
            jitter_pct = app_state["jitter"] / 100.0
            
            min_delay = (base_delay * (1.0 - jitter_pct)) - 0.01
            max_delay = (base_delay * (1.0 + jitter_pct)) - 0.01
            
            min_delay = max(0.001, min_delay)
            max_delay = max(0.001, max_delay)
            
            time.sleep(random.uniform(min_delay, max_delay))

# ==========================================
# Native AppKit GUI & Delegate
# ==========================================
class AppDelegate(NSObject):
    def applicationDidFinishLaunching_(self, notification):
        try:
            self.setup_ui()
        except Exception as e:
            print("\n=== FATAL ERROR DURING STARTUP ===")
            traceback.print_exc()
            print("==================================\n")
            NSApp.terminate_(self)

    def setup_ui(self):
        try:
            trusted = ApplicationServices.AXIsProcessTrusted()
        except Exception:
            trusted = True
        
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 420, 540),
            NSTitledWindowMask | NSClosableWindowMask | NSMiniaturizableWindowMask,
            NSBackingStoreBuffered,
            False
        )
        self.window.setTitle_("Mac Native Autoclicker")
        self.window.center()
        self.window.setLevel_(NSFloatingWindowLevel) 
        
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 420, 540))
        
        self.cpsLabel = create_label(NSMakeRect(20, 490, 380, 24), "Target CPS: 15.0")
        view.addSubview_(self.cpsLabel)
        
        self.cpsSlider = NSSlider.alloc().initWithFrame_(NSMakeRect(20, 460, 380, 24))
        self.cpsSlider.setMinValue_(1.0)
        self.cpsSlider.setMaxValue_(50.0)
        self.cpsSlider.setDoubleValue_(15.0)
        self.cpsSlider.setTarget_(self)
        self.cpsSlider.setAction_(objc.selector(self.sliderChanged_, signature=b'v@:@'))
        view.addSubview_(self.cpsSlider)
        
        self.jitterLabel = create_label(NSMakeRect(20, 410, 380, 24), "Randomness / Fluctuation: 10%")
        view.addSubview_(self.jitterLabel)
        
        self.jitterSlider = NSSlider.alloc().initWithFrame_(NSMakeRect(20, 380, 380, 24))
        self.jitterSlider.setMinValue_(0.0)
        self.jitterSlider.setMaxValue_(100.0)
        self.jitterSlider.setDoubleValue_(10.0)
        self.jitterSlider.setTarget_(self)
        self.jitterSlider.setAction_(objc.selector(self.jitterChanged_, signature=b'v@:@'))
        view.addSubview_(self.jitterSlider)
        
        self.appLabel = create_label(NSMakeRect(20, 330, 380, 24), "Target Application (Autoclick only if focused):")
        view.addSubview_(self.appLabel)
        
        self.searchField = NSSearchField.alloc().initWithFrame_(NSMakeRect(20, 300, 380, 24))
        self.searchField.setDelegate_(self) 
        self.searchField.setPlaceholderString_("Type to search running apps...")
        view.addSubview_(self.searchField)
        
        self.appDropdown = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(20, 260, 380, 24), False)
        self.appDropdown.setTarget_(self)
        self.appDropdown.setAction_(objc.selector(self.appSelected_, signature=b'v@:@'))
        view.addSubview_(self.appDropdown)
        
        self.bindButton = NSButton.alloc().initWithFrame_(NSMakeRect(20, 200, 380, 32))
        self.bindButton.setTitle_(f"Pause/Resume Toggle Bind: {app_state['bind_char']}")
        self.bindButton.setBezelStyle_(NSRoundedBezelStyle)
        self.bindButton.setTarget_(self)
        self.bindButton.setAction_(objc.selector(self.startBinding_, signature=b'v@:@'))
        view.addSubview_(self.bindButton)
        
        self.statusLabel = create_label(NSMakeRect(20, 40, 380, 140), "Initializing...")
        self.statusLabel.setFont_(NSFont.monospacedSystemFontOfSize_weight_(13, NSFontWeightRegular))
        self.statusLabel.cell().setWraps_(True)
        view.addSubview_(self.statusLabel)
        
        self.madeLabel = create_label(NSMakeRect(120, 10, 60, 20), "made by")
        self.madeLabel.setAlignment_(NSRightTextAlignment)
        view.addSubview_(self.madeLabel)
        
        self.cgmButton = NSButton.alloc().initWithFrame_(NSMakeRect(185, 10, 40, 20))
        self.cgmButton.setBordered_(False)
        attrs = {
            NSForegroundColorAttributeName: NSColor.blueColor(),
            NSUnderlineStyleAttributeName: 1 
        }
        attr_str = NSAttributedString.alloc().initWithString_attributes_("CGM", attrs)
        self.cgmButton.setAttributedTitle_(attr_str)
        self.cgmButton.setTarget_(self)
        self.cgmButton.setAction_(objc.selector(self.openGithub_, signature=b'v@:@'))
        view.addSubview_(self.cgmButton)
        
        self.gemniLabel = create_label(NSMakeRect(230, 10, 80, 20), "and gemni")
        self.gemniLabel.setAlignment_(NSLeftTextAlignment)
        view.addSubview_(self.gemniLabel)
        
        if not trusted:
            self.statusLabel.setStringValue_("❌ ACCESSIBILITY DENIED\n\nPlease enable your Terminal in:\nSystem Settings > Privacy & Security > Accessibility\nThen restart this app.")
            self.statusLabel.setTextColor_(NSColor.redColor())
            
        self.window.setContentView_(view)
        self.window.makeKeyAndOrderFront_(None)
        
        if trusted:
            self.populateDropdown_("")
            
            NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, self.handleGlobalKey_)
            NSEvent.addLocalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, self.handleLocalKey_)
            
            self.updateTimer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                0.1, self, objc.selector(self.updateUI_, signature=b'v@:@'), None, True
            )
            
            threading.Thread(target=autoclicker_loop, daemon=True).start()

    @objc.IBAction
    def openGithub_(self, sender):
        url = NSURL.URLWithString_("https://github.com/Nateeeeee")
        NSWorkspace.sharedWorkspace().openURL_(url)

    @objc.IBAction
    def sliderChanged_(self, sender):
        app_state["cps"] = self.cpsSlider.doubleValue()
        self.cpsLabel.setStringValue_(f"Target CPS: {app_state['cps']:.1f}")
        
    @objc.IBAction
    def jitterChanged_(self, sender):
        app_state["jitter"] = self.jitterSlider.doubleValue()
        self.jitterLabel.setStringValue_(f"Randomness / Fluctuation: {app_state['jitter']:.0f}%")
        
    @objc.IBAction
    def appSelected_(self, sender):
        sel = self.appDropdown.titleOfSelectedItem()
        if sel:
            app_state["target_app"] = sel

    def controlTextDidChange_(self, notification):
        if notification.object() == self.searchField:
            query = self.searchField.stringValue().lower()
            self.populateDropdown_(query)
            
    def populateDropdown_(self, query):
        self.appDropdown.removeAllItems()
        apps = NSWorkspace.sharedWorkspace().runningApplications()
        names = set([app.localizedName() for app in apps if app.localizedName()])
        
        names.update(["java", "Lunar Client", "Minecraft"])
        
        filtered = sorted([n for n in names if query in n.lower()])
        if not filtered:
            filtered = ["(No apps found)"]
            
        self.appDropdown.addItemsWithTitles_(filtered)
        
        if app_state["target_app"] in filtered:
            self.appDropdown.selectItemWithTitle_(app_state["target_app"])
        else:
            app_state["target_app"] = filtered[0]
            self.appDropdown.selectItemWithTitle_(filtered[0])

    @objc.IBAction
    def startBinding_(self, sender):
        app_state["is_listening_for_bind"] = True
        self.bindButton.setTitle_("Press any key to bind...")
        self.window.makeFirstResponder_(self.window.contentView())

    def handleLocalKey_(self, event):
        if app_state["is_listening_for_bind"]:
            keycode = event.keyCode()
            app_state["bind_keycode"] = keycode
            
            char = KEY_MAP.get(keycode)
            if not char:
                raw_chars = event.charactersIgnoringModifiers()
                char = raw_chars.upper() if raw_chars and raw_chars.strip() else str(keycode)
                
            app_state["bind_char"] = char
            app_state["is_listening_for_bind"] = False
            self.bindButton.setTitle_(f"Pause/Resume Toggle Bind: {app_state['bind_char']}")
            return None 
            
        if event.keyCode() == app_state["bind_keycode"]:
            app_state["paused"] = not app_state["paused"]
            
        return event

    def handleGlobalKey_(self, event):
        if app_state["is_listening_for_bind"]:
            return
        if event.keyCode() == app_state["bind_keycode"]:
            app_state["paused"] = not app_state["paused"]

    @objc.IBAction
    def updateUI_(self, timer):
        active_app = NSWorkspace.sharedWorkspace().frontmostApplication()
        active_name = active_app.localizedName() if active_app else "None"
        active_path = active_app.executableURL().path() if active_app and active_app.executableURL() else ""
        
        app_state["active_app_name"] = active_name
        app_state["active_app_path"] = active_path
        
        is_held = Quartz.CGEventSourceButtonState(Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGMouseButtonLeft)
        
        status = "PAUSED (Hotkey Toggled)" if app_state["paused"] else "ACTIVE & ARMED"
        color = "🔴" if app_state["paused"] else "🟢"
        
        text = f"{color} Status: {status}\n\n"
        text += f"🎯 Target App Needed: {app_state['target_app']}\n"
        text += f"👀 Currently Focused: {active_name}\n\n"
        text += f"🖱️ Physical Mouse Held: {'Yes (Firing!)' if is_held and not app_state['paused'] else ('Yes (Ignored)' if is_held else 'No')}"
        
        self.statusLabel.setStringValue_(text)

    def applicationShouldTerminateAfterLastWindowClosed_(self, sender):
        return True
        
    def applicationWillTerminate_(self, notification):
        app_state["running"] = False

if __name__ == "__main__":
    print("Launching Mac Native Autoclicker...")
    app = NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    app.activateIgnoringOtherApps_(True)
    
    AppHelper.runEventLoop()