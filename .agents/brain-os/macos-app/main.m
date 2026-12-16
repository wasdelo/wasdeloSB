#import <AVFoundation/AVFoundation.h>
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

static NSString *const kServerOrigin = @"http://127.0.0.1:4321";
static NSString *const kPingPath = @"/api/ping";

static NSColor *DarkBgColor(void) {
    return [NSColor colorWithSRGBRed:10.0 / 255.0
                               green:14.0 / 255.0
                                blue:23.0 / 255.0
                               alpha:1.0];
}

static BOOL IsLocalServerURL(NSURL * _Nullable url) {
    if (!url) return NO;
    NSString *scheme = url.scheme.lowercaseString ?: @"";
    NSString *host = url.host.lowercaseString ?: @"";
    return ([scheme isEqualToString:@"http"] || [scheme isEqualToString:@"https"]) &&
           ([host isEqualToString:@"127.0.0.1"] || [host isEqualToString:@"localhost"]);
}

@interface PopupWindowController : NSObject <NSWindowDelegate, WKNavigationDelegate, WKUIDelegate>
@property (nonatomic, strong) NSWindow *window;
@property (nonatomic, strong) WKWebView *webView;
@property (nonatomic, copy) void (^onClose)(PopupWindowController *ctrl);
- (instancetype)initWithConfiguration:(WKWebViewConfiguration *)configuration
                              onClose:(void (^)(PopupWindowController *ctrl))onClose;
- (void)show;
@end

@implementation PopupWindowController

- (instancetype)initWithConfiguration:(WKWebViewConfiguration *)configuration
                              onClose:(void (^)(PopupWindowController *))onClose {
    self = [super init];
    if (self) {
        _onClose = [onClose copy];
        NSRect rect = NSMakeRect(0.0, 0.0, 1040.0, 760.0);
        NSWindow *win = [[NSWindow alloc]
            initWithContentRect:rect
                      styleMask:(NSWindowStyleMaskTitled |
                                 NSWindowStyleMaskClosable |
                                 NSWindowStyleMaskMiniaturizable |
                                 NSWindowStyleMaskResizable)
                        backing:NSBackingStoreBuffered
                          defer:NO];
        win.title = @"Anteprima — wasdelo brain OS";
        win.minSize = NSMakeSize(640.0, 480.0);
        win.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
        win.backgroundColor = DarkBgColor();
        win.titlebarAppearsTransparent = YES;
        win.releasedWhenClosed = NO;
        [win center];

        WKWebView *wv = [[WKWebView alloc] initWithFrame:rect configuration:configuration];
        [wv setValue:@NO forKey:@"drawsBackground"];
        wv.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
        win.contentView = wv;

        _window = win;
        _webView = wv;
        win.delegate = self;
        wv.navigationDelegate = self;
        wv.UIDelegate = self;
    }
    return self;
}

- (void)show {
    [self.window makeKeyAndOrderFront:nil];
}

- (void)windowWillClose:(NSNotification *)notification {
    if (self.onClose) {
        self.onClose(self);
    }
}

- (void)webView:(WKWebView *)webView
    decidePolicyForNavigationAction:(WKNavigationAction *)navigationAction
                    decisionHandler:(void (^)(WKNavigationActionPolicy))decisionHandler {
    NSURL *url = navigationAction.request.URL;
    if (!url) {
        decisionHandler(WKNavigationActionPolicyAllow);
        return;
    }
    NSString *scheme = url.scheme.lowercaseString ?: @"";
    if (IsLocalServerURL(url) ||
        [scheme isEqualToString:@"about"] ||
        [scheme isEqualToString:@"data"] ||
        [scheme isEqualToString:@"blob"]) {
        decisionHandler(WKNavigationActionPolicyAllow);
        return;
    }
    [[NSWorkspace sharedWorkspace] openURL:url];
    decisionHandler(WKNavigationActionPolicyCancel);
}

@end

@interface AppDelegate : NSObject <NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate>
@property (nonatomic, strong) NSWindow *mainWindow;
@property (nonatomic, strong) WKWebView *webView;
@property (nonatomic, strong) NSTimer *keepAliveTimer;
@property (nonatomic, strong) NSMutableSet<PopupWindowController *> *popupControllers;
@property (nonatomic, assign) BOOL isBooting;
@end

@implementation AppDelegate

- (NSString *)vaultPath {
    NSString *override = NSProcessInfo.processInfo.environment[@"WASDELO_VAULT_PATH"];
    if (override.length > 0) {
        return override.stringByExpandingTildeInPath;
    }
    return [NSHomeDirectory() stringByAppendingPathComponent:@"Desktop/Second Brain"];
}

- (NSString *)findPythonExecutable {
    NSString *home = NSHomeDirectory();
    NSArray<NSString *> *candidates = @[
        [home stringByAppendingPathComponent:@".local/bin/python3"],
        @"/opt/homebrew/bin/python3",
        @"/usr/local/bin/python3",
        @"/usr/bin/python3",
    ];
    NSFileManager *fm = [NSFileManager defaultManager];
    for (NSString *cand in candidates) {
        if ([fm isExecutableFileAtPath:cand]) {
            return cand;
        }
    }
    return @"/usr/bin/python3";
}

- (NSDictionary<NSString *, NSString *> *)enrichedEnvironmentForVault:(NSString *)vaultPath {
    NSMutableDictionary<NSString *, NSString *> *env =
        [NSProcessInfo.processInfo.environment mutableCopy];
    NSString *home = NSHomeDirectory();
    NSArray<NSString *> *extra = @[
        [home stringByAppendingPathComponent:@".local/bin"],
        [home stringByAppendingPathComponent:@".gemini/antigravity/bin"],
        @"/Applications/Docker.app/Contents/Resources/bin",
        @"/opt/homebrew/bin",
        @"/usr/local/bin",
        @"/usr/bin",
        @"/bin",
        @"/usr/sbin",
        @"/sbin",
    ];
    NSString *existingRaw = env[@"PATH"] ?: @"";
    NSArray<NSString *> *existing = [existingRaw componentsSeparatedByString:@":"];
    NSMutableArray<NSString *> *merged = [NSMutableArray array];
    for (NSString *entry in [extra arrayByAddingObjectsFromArray:existing]) {
        if (entry.length > 0 && ![merged containsObject:entry]) {
            [merged addObject:entry];
        }
    }
    env[@"PATH"] = [merged componentsJoinedByString:@":"];
    env[@"SECOND_BRAIN_VAULT"] = vaultPath;
    return env;
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    self.popupControllers = [NSMutableSet set];
    [self setupMenus];
    [self setupMainWindow];
    [self bootServerAndLoadForceRestart:NO];
    [self startKeepAliveTimer];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    return YES;
}

- (void)applicationWillTerminate:(NSNotification *)notification {
    [self.keepAliveTimer invalidate];
    self.keepAliveTimer = nil;
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)flag {
    if (!flag) {
        [self.mainWindow makeKeyAndOrderFront:nil];
    }
    return YES;
}

- (void)setupMainWindow {
    NSRect initialRect = NSMakeRect(0.0, 0.0, 1380.0, 880.0);
    NSWindow *win = [[NSWindow alloc]
        initWithContentRect:initialRect
                  styleMask:(NSWindowStyleMaskTitled |
                             NSWindowStyleMaskClosable |
                             NSWindowStyleMaskMiniaturizable |
                             NSWindowStyleMaskResizable)
                    backing:NSBackingStoreBuffered
                      defer:NO];
    win.title = @"wasdelo brain OS";
    win.minSize = NSMakeSize(980.0, 660.0);
    win.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    win.titlebarAppearsTransparent = YES;
    win.backgroundColor = DarkBgColor();
    [win center];
    [win setFrameAutosaveName:@"WasdeloBrainOSMainWindow"];

    WKWebViewConfiguration *config = [[WKWebViewConfiguration alloc] init];
    config.preferences.javaScriptCanOpenWindowsAutomatically = YES;
    config.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeNone;

    WKWebView *wv = [[WKWebView alloc] initWithFrame:initialRect configuration:config];
    [wv setValue:@NO forKey:@"drawsBackground"];
    wv.navigationDelegate = self;
    wv.UIDelegate = self;
    wv.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    win.contentView = wv;

    self.mainWindow = win;
    self.webView = wv;

    [self showSplashHTML];
    [win makeKeyAndOrderFront:nil];
    [NSApp activate];
}

- (void)showSplashHTML {
    NSString *html =
        @"<!doctype html><html lang=\"it\"><head><meta charset=\"utf-8\">"
        "<style>"
        "html,body{margin:0;padding:0;height:100%;width:100%;background:#0a0e17;color:#f8fafc;"
        "font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif;"
        "display:flex;align-items:center;justify-content:center;}"
        ".wrap{text-align:center;}"
        ".spinner{width:34px;height:34px;margin:0 auto 18px;border:3px solid rgba(99,102,241,.22);"
        "border-top-color:#6366f1;border-radius:50%;animation:spin .85s linear infinite;}"
        "h1{font-size:18px;font-weight:600;margin:0 0 6px;letter-spacing:-.01em;}"
        "p{font-size:13px;color:#94a3b8;margin:0;}"
        "@keyframes spin{to{transform:rotate(360deg);}}"
        "</style></head><body><div class=\"wrap\">"
        "<div class=\"spinner\"></div>"
        "<h1>Avvio wasdelo brain OS...</h1>"
        "<p>Connessione al Second Brain locale in corso</p>"
        "</div></body></html>";
    [self.webView loadHTMLString:html baseURL:nil];
}

- (void)showErrorHTMLWithDetail:(NSString *)detail {
    NSString *escaped = [[detail stringByReplacingOccurrencesOfString:@"&" withString:@"&amp;"]
        stringByReplacingOccurrencesOfString:@"<" withString:@"&lt;"];
    escaped = [escaped stringByReplacingOccurrencesOfString:@">" withString:@"&gt;"];
    NSString *html = [NSString stringWithFormat:
        @"<!doctype html><html lang=\"it\"><head><meta charset=\"utf-8\">"
        "<style>"
        "html,body{margin:0;padding:0;height:100%%;width:100%%;background:#0a0e17;color:#f8fafc;"
        "font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif;"
        "display:flex;align-items:center;justify-content:center;}"
        ".card{max-width:480px;padding:28px 32px;border-radius:16px;background:#151d30;"
        "border:1px solid #232e48;text-align:center;}"
        "h1{font-size:18px;margin:0 0 10px;}"
        "p{font-size:13px;color:#94a3b8;line-height:1.5;margin:0 0 18px;}"
        ".btn{display:inline-block;padding:10px 18px;border-radius:10px;background:#6366f1;"
        "color:#fff;text-decoration:none;font-size:13px;font-weight:600;}"
        ".btn:hover{background:#818cf8;}"
        "</style></head><body><div class=\"card\">"
        "<h1>Server locale non raggiungibile</h1>"
        "<p>%@</p>"
        "<a class=\"btn\" href=\"wasdelo-retry://reload\">Riprova avvio</a>"
        "</div></body></html>",
        escaped];
    [self.webView loadHTMLString:html baseURL:nil];
}

- (BOOL)runLifecycleCommand:(NSString *)subcommand
                  vaultPath:(NSString *)vaultPath
                     error:(NSString **)outError {
    NSString *scriptPath = [vaultPath stringByAppendingPathComponent:@".agents/hooks/brain_os_lifecycle.py"];
    if (![[NSFileManager defaultManager] fileExistsAtPath:scriptPath]) {
        if (outError) {
            *outError = [NSString stringWithFormat:@"Script lifecycle non trovato in %@", scriptPath];
        }
        return NO;
    }

    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:[self findPythonExecutable]];
    task.arguments = @[scriptPath, subcommand];
    task.currentDirectoryURL = [NSURL fileURLWithPath:vaultPath isDirectory:YES];
    task.environment = [self enrichedEnvironmentForVault:vaultPath];

    NSPipe *errPipe = [NSPipe pipe];
    task.standardOutput = [NSFileHandle fileHandleWithNullDevice];
    task.standardError = errPipe;

    NSError *launchErr = nil;
    if (![task launchAndReturnError:&launchErr]) {
        if (outError) *outError = launchErr.localizedDescription ?: @"Errore avvio Python";
        return NO;
    }
    [task waitUntilExit];
    NSData *errData = [errPipe.fileHandleForReading readDataToEndOfFile];
    NSString *errText = [[NSString alloc] initWithData:errData encoding:NSUTF8StringEncoding] ?: @"";
    if (task.terminationStatus == 0) {
        return YES;
    }
    if (outError) {
        *outError = errText.length > 0
            ? errText
            : [NSString stringWithFormat:@"Codice uscita %d", task.terminationStatus];
    }
    return NO;
}

- (BOOL)waitUntilServerReadyWithTimeout:(NSTimeInterval)timeoutSeconds {
    NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:timeoutSeconds];
    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    cfg.timeoutIntervalForRequest = 0.8;
    NSURLSession *session = [NSURLSession sessionWithConfiguration:cfg];
    NSURL *pingURL = [NSURL URLWithString:[kServerOrigin stringByAppendingString:kPingPath]];

    while ([[NSDate date] compare:deadline] == NSOrderedAscending) {
        dispatch_semaphore_t sem = dispatch_semaphore_create(0);
        __block BOOL ready = NO;
        NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:pingURL];
        req.cachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        NSURLSessionDataTask *task = [session dataTaskWithRequest:req
                                               completionHandler:^(NSData * _Nullable data,
                                                                   NSURLResponse * _Nullable response,
                                                                   NSError * _Nullable error) {
            if ([response isKindOfClass:[NSHTTPURLResponse class]]) {
                NSHTTPURLResponse *http = (NSHTTPURLResponse *)response;
                if (http.statusCode == 200) {
                    ready = YES;
                }
            }
            dispatch_semaphore_signal(sem);
        }];
        [task resume];
        dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(1.0 * NSEC_PER_SEC)));
        if (ready) {
            [session finishTasksAndInvalidate];
            return YES;
        }
        [NSThread sleepForTimeInterval:0.15];
    }
    [session finishTasksAndInvalidate];
    return NO;
}

- (void)bootServerAndLoadForceRestart:(BOOL)forceRestart {
    if (self.isBooting) return;
    self.isBooting = YES;
    [self showSplashHTML];

    NSString *vaultPath = [self vaultPath];
    __weak typeof(self) weakSelf = self;
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        __strong typeof(weakSelf) strongSelf = weakSelf;
        if (!strongSelf) return;

        if (forceRestart) {
            [strongSelf runLifecycleCommand:@"stop" vaultPath:vaultPath error:nil];
        }
        NSString *pausedFile = [vaultPath stringByAppendingPathComponent:@".agents/brain-os/.runtime/server.paused"];
        [[NSFileManager defaultManager] removeItemAtPath:pausedFile error:nil];

        NSString *errMsg = nil;
        BOOL ok = [strongSelf runLifecycleCommand:@"ensure" vaultPath:vaultPath error:&errMsg];
        BOOL ready = ok && [strongSelf waitUntilServerReadyWithTimeout:10.0];

        dispatch_async(dispatch_get_main_queue(), ^{
            strongSelf.isBooting = NO;
            if (ready) {
                NSURL *url = [NSURL URLWithString:[kServerOrigin stringByAppendingString:@"/"]];
                NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url
                                                                   cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                               timeoutInterval:15.0];
                [strongSelf.webView loadRequest:req];
            } else {
                NSString *detail = errMsg.length > 0
                    ? errMsg
                    : [NSString stringWithFormat:@"Verifica che il vault esista in %@ e riprova.", vaultPath];
                [strongSelf showErrorHTMLWithDetail:detail];
            }
        });
    });
}

- (void)startKeepAliveTimer {
    [self.keepAliveTimer invalidate];
    NSURL *pingURL = [NSURL URLWithString:[kServerOrigin stringByAppendingString:kPingPath]];
    self.keepAliveTimer = [NSTimer scheduledTimerWithTimeInterval:120.0
                                                          repeats:YES
                                                            block:^(NSTimer * _Nonnull timer) {
        NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:pingURL];
        req.cachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        [[[NSURLSession sharedSession] dataTaskWithRequest:req] resume];
    }];
}

#pragma mark - Menus

- (void)setupMenus {
    NSMenu *mainMenu = [[NSMenu alloc] init];
    NSApp.mainMenu = mainMenu;

    // App Menu
    NSMenuItem *appMenuItem = [[NSMenuItem alloc] init];
    [mainMenu addItem:appMenuItem];
    NSMenu *appMenu = [[NSMenu alloc] init];
    appMenuItem.submenu = appMenu;

    NSMenuItem *restartItem = [[NSMenuItem alloc] initWithTitle:@"Riavvia server locale"
                                                         action:@selector(restartLocalServer:)
                                                  keyEquivalent:@"r"];
    restartItem.keyEquivalentModifierMask = NSEventModifierFlagOption | NSEventModifierFlagCommand;
    [appMenu addItem:restartItem];

    [appMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Apri nel Browser"
                                                action:@selector(openInBrowser:)
                                         keyEquivalent:@""]];
    [appMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Apri cartella Second Brain"
                                                action:@selector(openVaultFolder:)
                                         keyEquivalent:@""]];
    [appMenu addItem:[NSMenuItem separatorItem]];
    [appMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Nascondi wasdelo brain OS"
                                                action:@selector(hide:)
                                         keyEquivalent:@"h"]];
    NSMenuItem *hideOthers = [[NSMenuItem alloc] initWithTitle:@"Nascondi altre"
                                                        action:@selector(hideOtherApplications:)
                                                 keyEquivalent:@"h"];
    hideOthers.keyEquivalentModifierMask = NSEventModifierFlagOption | NSEventModifierFlagCommand;
    [appMenu addItem:hideOthers];
    [appMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Mostra tutte"
                                                action:@selector(unhideAllApplications:)
                                         keyEquivalent:@""]];
    [appMenu addItem:[NSMenuItem separatorItem]];
    [appMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Esci da wasdelo brain OS"
                                                action:@selector(terminate:)
                                         keyEquivalent:@"q"]];

    // Edit Menu
    NSMenuItem *editMenuItem = [[NSMenuItem alloc] init];
    [mainMenu addItem:editMenuItem];
    NSMenu *editMenu = [[NSMenu alloc] initWithTitle:@"Composizione"];
    editMenuItem.submenu = editMenu;
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Annulla"
                                                 action:NSSelectorFromString(@"undo:")
                                          keyEquivalent:@"z"]];
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Ripristina"
                                                 action:NSSelectorFromString(@"redo:")
                                          keyEquivalent:@"Z"]];
    [editMenu addItem:[NSMenuItem separatorItem]];
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Taglia"
                                                 action:@selector(cut:)
                                          keyEquivalent:@"x"]];
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Copia"
                                                 action:@selector(copy:)
                                          keyEquivalent:@"c"]];
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Incolla"
                                                 action:@selector(paste:)
                                          keyEquivalent:@"v"]];
    [editMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Seleziona tutto"
                                                 action:@selector(selectAll:)
                                          keyEquivalent:@"a"]];

    // View Menu
    NSMenuItem *viewMenuItem = [[NSMenuItem alloc] init];
    [mainMenu addItem:viewMenuItem];
    NSMenu *viewMenu = [[NSMenu alloc] initWithTitle:@"Vista"];
    viewMenuItem.submenu = viewMenu;
    [viewMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Ricarica"
                                                 action:@selector(reloadWebView:)
                                          keyEquivalent:@"r"]];
    [viewMenu addItem:[NSMenuItem separatorItem]];
    [viewMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Dimensione reale"
                                                 action:@selector(resetZoom:)
                                          keyEquivalent:@"0"]];
    [viewMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Ingrandisci"
                                                 action:@selector(zoomIn:)
                                          keyEquivalent:@"+"]];
    [viewMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Riduci"
                                                 action:@selector(zoomOut:)
                                          keyEquivalent:@"-"]];
    [viewMenu addItem:[NSMenuItem separatorItem]];
    NSMenuItem *fsItem = [[NSMenuItem alloc] initWithTitle:@"Attiva/Disattiva schermo intero"
                                                    action:@selector(toggleFullScreen:)
                                             keyEquivalent:@"f"];
    fsItem.keyEquivalentModifierMask = NSEventModifierFlagControl | NSEventModifierFlagCommand;
    [viewMenu addItem:fsItem];

    // Window Menu
    NSMenuItem *windowMenuItem = [[NSMenuItem alloc] init];
    [mainMenu addItem:windowMenuItem];
    NSMenu *windowMenu = [[NSMenu alloc] initWithTitle:@"Finestra"];
    windowMenuItem.submenu = windowMenu;
    [windowMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Contrai"
                                                   action:@selector(performMiniaturize:)
                                            keyEquivalent:@"m"]];
    [windowMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Ridimensiona"
                                                   action:@selector(performZoom:)
                                            keyEquivalent:@""]];
    [windowMenu addItem:[NSMenuItem separatorItem]];
    [windowMenu addItem:[[NSMenuItem alloc] initWithTitle:@"Chiudi finestra"
                                                   action:@selector(performClose:)
                                            keyEquivalent:@"w"]];
    NSApp.windowsMenu = windowMenu;
}

- (void)restartLocalServer:(id)sender {
    [self bootServerAndLoadForceRestart:YES];
}

- (void)openInBrowser:(id)sender {
    NSURL *url = [NSURL URLWithString:[kServerOrigin stringByAppendingString:@"/"]];
    [[NSWorkspace sharedWorkspace] openURL:url];
}

- (void)openVaultFolder:(id)sender {
    [[NSWorkspace sharedWorkspace] openURL:[NSURL fileURLWithPath:[self vaultPath] isDirectory:YES]];
}

- (void)reloadWebView:(id)sender {
    if (IsLocalServerURL(self.webView.URL)) {
        [self.webView reloadFromOrigin];
    } else {
        [self bootServerAndLoadForceRestart:NO];
    }
}

- (void)resetZoom:(id)sender {
    self.webView.pageZoom = 1.0;
}

- (void)zoomIn:(id)sender {
    self.webView.pageZoom = MIN(2.0, self.webView.pageZoom + 0.1);
}

- (void)zoomOut:(id)sender {
    self.webView.pageZoom = MAX(0.6, self.webView.pageZoom - 0.1);
}

#pragma mark - WKNavigationDelegate

- (void)openPopupWindowForURL:(NSURL *)url configuration:(WKWebViewConfiguration *)configuration {
    __weak typeof(self) weakSelf = self;
    PopupWindowController *popup = [[PopupWindowController alloc]
        initWithConfiguration:configuration
                      onClose:^(PopupWindowController *ctrl) {
        [weakSelf.popupControllers removeObject:ctrl];
    }];
    [self.popupControllers addObject:popup];
    [popup.webView loadRequest:[NSURLRequest requestWithURL:url]];
    [popup show];
}

- (void)webView:(WKWebView *)webView
    decidePolicyForNavigationAction:(WKNavigationAction *)navigationAction
                    decisionHandler:(void (^)(WKNavigationActionPolicy))decisionHandler {
    NSURL *url = navigationAction.request.URL;
    if (!url) {
        decisionHandler(WKNavigationActionPolicyAllow);
        return;
    }
    NSString *scheme = url.scheme.lowercaseString ?: @"";
    if ([scheme isEqualToString:@"wasdelo-retry"]) {
        decisionHandler(WKNavigationActionPolicyCancel);
        [self bootServerAndLoadForceRestart:NO];
        return;
    }
    if (IsLocalServerURL(url)) {
        if (navigationAction.targetFrame == nil && [url.path hasPrefix:@"/api/file"]) {
            [self openPopupWindowForURL:url configuration:webView.configuration];
            decisionHandler(WKNavigationActionPolicyCancel);
            return;
        }
        decisionHandler(WKNavigationActionPolicyAllow);
        return;
    }
    if ([scheme isEqualToString:@"about"] ||
        [scheme isEqualToString:@"data"] ||
        [scheme isEqualToString:@"blob"]) {
        decisionHandler(WKNavigationActionPolicyAllow);
        return;
    }
    [[NSWorkspace sharedWorkspace] openURL:url];
    decisionHandler(WKNavigationActionPolicyCancel);
}

#pragma mark - WKUIDelegate

- (WKWebView *)webView:(WKWebView *)webView
    createWebViewWithConfiguration:(WKWebViewConfiguration *)configuration
               forNavigationAction:(WKNavigationAction *)navigationAction
                    windowFeatures:(WKWindowFeatures *)windowFeatures {
    NSURL *url = navigationAction.request.URL;
    if (url) {
        NSString *scheme = url.scheme.lowercaseString ?: @"";
        if (!IsLocalServerURL(url) && ![scheme isEqualToString:@"about"]) {
            [[NSWorkspace sharedWorkspace] openURL:url];
            return nil;
        }
    }
    __weak typeof(self) weakSelf = self;
    PopupWindowController *popup = [[PopupWindowController alloc]
        initWithConfiguration:configuration
                      onClose:^(PopupWindowController *ctrl) {
        [weakSelf.popupControllers removeObject:ctrl];
    }];
    [self.popupControllers addObject:popup];
    [popup show];
    return popup.webView;
}

- (void)webView:(WKWebView *)webView
    runOpenPanelWithParameters:(WKOpenPanelParameters *)parameters
              initiatedByFrame:(WKFrameInfo *)frame
             completionHandler:(void (^)(NSArray<NSURL *> * _Nullable))completionHandler {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseFiles = YES;
    panel.canChooseDirectories = parameters.allowsDirectories;
    panel.allowsMultipleSelection = parameters.allowsMultipleSelection;
    [panel beginSheetModalForWindow:self.mainWindow
                  completionHandler:^(NSModalResponse result) {
        completionHandler(result == NSModalResponseOK ? panel.URLs : nil);
    }];
}

- (void)webView:(WKWebView *)webView
    requestMediaCapturePermissionForOrigin:(WKSecurityOrigin *)origin
                          initiatedByFrame:(WKFrameInfo *)frame
                                      type:(WKMediaCaptureType)type
                           decisionHandler:(void (^)(WKPermissionDecision))decisionHandler {
    NSString *host = origin.host.lowercaseString ?: @"";
    if (!([host isEqualToString:@"127.0.0.1"] || [host isEqualToString:@"localhost"])) {
        decisionHandler(WKPermissionDecisionDeny);
        return;
    }
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio
                             completionHandler:^(BOOL granted) {
        dispatch_async(dispatch_get_main_queue(), ^{
            decisionHandler(granted ? WKPermissionDecisionGrant : WKPermissionDecisionDeny);
        });
    }];
}

- (void)webView:(WKWebView *)webView
    runJavaScriptAlertPanelWithMessage:(NSString *)message
                      initiatedByFrame:(WKFrameInfo *)frame
                     completionHandler:(void (^)(void))completionHandler {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"wasdelo brain OS";
    alert.informativeText = message ?: @"";
    [alert addButtonWithTitle:@"OK"];
    [alert beginSheetModalForWindow:self.mainWindow
                  completionHandler:^(NSModalResponse returnCode) {
        completionHandler();
    }];
}

- (void)webView:(WKWebView *)webView
    runJavaScriptConfirmPanelWithMessage:(NSString *)message
                        initiatedByFrame:(WKFrameInfo *)frame
                       completionHandler:(void (^)(BOOL))completionHandler {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"wasdelo brain OS";
    alert.informativeText = message ?: @"";
    [alert addButtonWithTitle:@"Conferma"];
    [alert addButtonWithTitle:@"Annulla"];
    [alert beginSheetModalForWindow:self.mainWindow
                  completionHandler:^(NSModalResponse returnCode) {
        completionHandler(returnCode == NSAlertFirstButtonReturn);
    }];
}

- (void)webView:(WKWebView *)webView
    runJavaScriptTextInputPanelWithPrompt:(NSString *)prompt
                              defaultText:(NSString *)defaultText
                         initiatedByFrame:(WKFrameInfo *)frame
                        completionHandler:(void (^)(NSString * _Nullable))completionHandler {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"wasdelo brain OS";
    alert.informativeText = prompt ?: @"";
    [alert addButtonWithTitle:@"OK"];
    [alert addButtonWithTitle:@"Annulla"];
    NSTextField *input = [[NSTextField alloc] initWithFrame:NSMakeRect(0.0, 0.0, 300.0, 24.0)];
    input.stringValue = defaultText ?: @"";
    alert.accessoryView = input;
    [alert beginSheetModalForWindow:self.mainWindow
                  completionHandler:^(NSModalResponse returnCode) {
        completionHandler(returnCode == NSAlertFirstButtonReturn ? input.stringValue : nil);
    }];
}

@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        AppDelegate *delegate = [[AppDelegate alloc] init];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
