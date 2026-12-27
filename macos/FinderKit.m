#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>
#import <AVFoundation/AVFoundation.h>
#import <ImageIO/ImageIO.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

// Called on a server worker. These functions never create a window.
static NSData *jpeg(CGImageRef frame) {
    if (!frame) return nil;
    NSMutableData *data = [NSMutableData data];
    CGImageDestinationRef out = CGImageDestinationCreateWithData(
        (__bridge CFMutableDataRef)data, (__bridge CFStringRef)UTTypeJPEG.identifier, 1, NULL);
    if (!out) return nil;
    CGImageDestinationAddImage(out, frame, NULL);
    BOOL ok = CGImageDestinationFinalize(out);
    CFRelease(out);
    return ok ? data : nil;
}

static NSData *videoFrame(NSURL *url, int side) {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:url options:@{
        AVURLAssetReferenceRestrictionsKey: @(AVAssetReferenceRestrictionForbidAll),
        AVURLAssetShouldSupportAliasDataReferencesKey: @NO
    }];
    AVAssetImageGenerator *generator = [AVAssetImageGenerator assetImageGeneratorWithAsset:asset];
    generator.appliesPreferredTrackTransform = YES;
    generator.maximumSize = CGSizeMake(side, side);
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block NSData *frame = nil;
    [generator generateCGImagesAsynchronouslyForTimes:@[[NSValue valueWithCMTime:kCMTimeZero]]
        completionHandler:^(CMTime requested, CGImageRef image, CMTime actual,
                            AVAssetImageGeneratorResult result, NSError *error) {
            if (result == AVAssetImageGeneratorSucceeded) frame = jpeg(image);
            dispatch_semaphore_signal(done);
        }];
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 8 * NSEC_PER_SEC))) {
        [generator cancelAllCGImageGeneration];
        return nil;
    }
    return frame;
}

static NSData *imageFrame(NSURL *url, int side) {
    CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)url, NULL);
    if (!source) return nil;
    NSDictionary *options = @{
        (__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways: @YES,
        (__bridge NSString *)kCGImageSourceCreateThumbnailWithTransform: @YES,
        (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize: @(side)
    };
    CGImageRef image = CGImageSourceCreateThumbnailAtIndex(source, 0, (__bridge CFDictionaryRef)options);
    NSData *frame = jpeg(image);
    if (image) CGImageRelease(image);
    CFRelease(source);
    return frame;
}

size_t dfPreview(const char *path, bool video, int side, void **buffer) {
    @autoreleasepool {
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:path]];
        NSData *frame = video ? videoFrame(url, side) : imageFrame(url, side);
        if (!frame.length || !(*buffer = malloc(frame.length))) return 0;
        memcpy(*buffer, frame.bytes, frame.length);
        return frame.length;
    }
}

void dfFree(void *bytes) { free(bytes); }

@interface FinderView : WKWebView
@property BOOL acceptsFolders;
@end

@implementation FinderView
- (NSArray<NSURL *> *)dropped:(id<NSDraggingInfo>)sender {
    if (!self.acceptsFolders) return @[];
    return [sender.draggingPasteboard readObjectsForClasses:@[NSURL.class]
        options:@{NSPasteboardURLReadingFileURLsOnlyKey: @YES}] ?: @[];
}
- (NSDragOperation)draggingEntered:(id<NSDraggingInfo>)sender {
    return [self dropped:sender].count ? NSDragOperationCopy : NSDragOperationNone;
}
- (NSDragOperation)draggingUpdated:(id<NSDraggingInfo>)sender {
    return [self draggingEntered:sender];
}
- (BOOL)prepareForDragOperation:(id<NSDraggingInfo>)sender {
    return [self dropped:sender].count > 0;
}
- (BOOL)performDragOperation:(id<NSDraggingInfo>)sender {
    NSArray *urls = [self dropped:sender];
    if (!urls.count) return NO;
    NSMutableArray *paths = [NSMutableArray array];
    for (NSURL *url in urls) {
        NSNumber *directory = nil;
        [url getResourceValue:&directory forKey:NSURLIsDirectoryKey error:nil];
        if (directory.boolValue) [paths addObject:url.path];
    }
    [self callAsyncJavaScript:@"window.dispatchEvent(new CustomEvent('finder-folders',{detail:paths}))"
        arguments:@{@"paths": paths} inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
    return YES;
}
@end

@interface FinderApp : NSObject <NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply>
@property (strong) NSWindow *window;
@property (strong) FinderView *view;
@property (strong) NSURL *startURL;
@property BOOL moving;
@end

@implementation FinderApp

- (NSMenu *)submenu:(NSString *)title {
    NSMenuItem *item = [NSApp.mainMenu addItemWithTitle:title action:nil keyEquivalent:@""];
    item.submenu = [[NSMenu alloc] initWithTitle:title];
    return item.submenu;
}

- (void)menus {
    NSApp.mainMenu = [NSMenu new];
    NSMenu *app = [self submenu:@"Duplicate Finder"];
    [app addItemWithTitle:@"About Duplicate Finder" action:@selector(orderFrontStandardAboutPanel:) keyEquivalent:@""];
    [app addItem:NSMenuItem.separatorItem];
    [app addItemWithTitle:@"Hide Duplicate Finder" action:@selector(hide:) keyEquivalent:@"h"];
    [app addItemWithTitle:@"Quit Duplicate Finder" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit = [self submenu:@"Edit"];
    [edit addItemWithTitle:@"Undo" action:@selector(undo:) keyEquivalent:@"z"];
    [edit addItemWithTitle:@"Redo" action:@selector(redo:) keyEquivalent:@"Z"];
    [edit addItem:NSMenuItem.separatorItem];
    [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    NSMenu *view = [self submenu:@"View"];
    [view addItemWithTitle:@"Zoom In" action:@selector(zoomIn:) keyEquivalent:@"="].target = self;
    [view addItemWithTitle:@"Zoom Out" action:@selector(zoomOut:) keyEquivalent:@"-"].target = self;
    [view addItemWithTitle:@"Actual Size" action:@selector(resetZoom:) keyEquivalent:@"0"].target = self;
    NSMenu *window = [self submenu:@"Window"];
    [window addItemWithTitle:@"Minimize" action:@selector(performMiniaturize:) keyEquivalent:@"m"];
    [window addItemWithTitle:@"Close" action:@selector(performClose:) keyEquivalent:@"w"];
    NSApp.windowsMenu = window;
}

- (void)zoomIn:(id)sender { self.view.pageZoom = MIN(3, self.view.pageZoom + 0.1); }
- (void)zoomOut:(id)sender { self.view.pageZoom = MAX(0.7, self.view.pageZoom - 0.1); }
- (void)resetZoom:(id)sender { self.view.pageZoom = 1; }

- (void)applicationDidFinishLaunching:(NSNotification *)note {
    [self menus];
    NSSize screen = NSScreen.mainScreen.visibleFrame.size;
    NSRect rect = NSMakeRect(0, 0, MIN(1440, screen.width * 0.93), MIN(900, screen.height * 0.9));
    NSWindowStyleMask style = NSWindowStyleMaskTitled | NSWindowStyleMaskResizable |
                              NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable;
    self.window = [[NSWindow alloc] initWithContentRect:rect styleMask:style
                                               backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"Duplicate Finder";
    self.window.delegate = self;
    self.window.releasedWhenClosed = NO;
    self.window.contentMinSize = NSMakeSize(600, 460);
    [self prepareWebView:rect];
    self.window.contentView = self.view;
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [self.window makeFirstResponder:self.view];
    [NSApp activateIgnoringOtherApps:YES];
    [self.view loadRequest:[NSURLRequest requestWithURL:self.startURL]];
}

- (void)prepareWebView:(NSRect)rect {
    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    config.preferences.javaScriptCanOpenWindowsAutomatically = NO;
    [config.userContentController addScriptMessageHandlerWithReply:self
        contentWorld:WKContentWorld.pageWorld name:@"finder"];
    NSString *theme = [NSUserDefaults.standardUserDefaults stringForKey:@"FinderAppearance"];
    if (theme && [@[@"dark", @"light"] containsObject:theme]) {
        NSString *script = [NSString stringWithFormat:@"window.finderTheme='%@'", theme];
        [config.userContentController addUserScript:[[WKUserScript alloc] initWithSource:script
            injectionTime:WKUserScriptInjectionTimeAtDocumentStart forMainFrameOnly:YES]];
    }
    self.view = [[FinderView alloc] initWithFrame:rect configuration:config];
    self.view.navigationDelegate = self;
    [self.view registerForDraggedTypes:@[NSPasteboardTypeFileURL]];
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)flag {
    [self.window makeKeyAndOrderFront:nil];
    return YES;
}

- (BOOL)allowed:(NSURL *)url {
    return [url.scheme isEqual:@"http"] && [url.host isEqual:self.startURL.host] &&
        [url.port isEqual:self.startURL.port] && [url.path isEqual:self.startURL.path];
}

- (void)webView:(WKWebView *)webView decidePolicyForNavigationAction:(WKNavigationAction *)action
    decisionHandler:(void (^)(WKNavigationActionPolicy))handler {
    BOOL allowed = action.targetFrame.mainFrame && [self allowed:action.request.URL];
    handler(allowed ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}

- (void)webView:(WKWebView *)webView didFailProvisionalNavigation:(WKNavigation *)navigation
      withError:(NSError *)error {
    if (!self.window || error.code == NSURLErrorCancelled) return;
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"Couldn’t load Duplicate Finder";
    alert.informativeText = @"Quit and reopen the app to start a fresh local session.";
    [alert runModal];
    [NSApp stop:nil];
}

- (void)webViewWebContentProcessDidTerminate:(WKWebView *)webView {
    self.moving = NO;
    [webView loadRequest:[NSURLRequest requestWithURL:self.startURL]];
}

- (void)userContentController:(WKUserContentController *)controller
      didReceiveScriptMessage:(WKScriptMessage *)message
                 replyHandler:(void (^)(id, NSString *))reply {
    if (!message.frameInfo.mainFrame || ![self allowed:message.frameInfo.request.URL] ||
        ![message.body isKindOfClass:NSString.class]) {
        reply(nil, @"Unavailable outside the local app.");
        return;
    }
    NSString *command = message.body;
    if ([command isEqual:@"choose"] && self.window && self.view.acceptsFolders) {
        NSOpenPanel *panel = NSOpenPanel.openPanel;
        panel.canChooseDirectories = YES;
        panel.canChooseFiles = NO;
        panel.allowsMultipleSelection = YES;
        panel.resolvesAliases = NO;
        panel.prompt = @"Add folders";
        [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result) {
            reply(result == NSModalResponseOK ? [panel.URLs valueForKey:@"path"] : @[], nil);
        }];
        return;
    }
    if ([@[@"setup", @"moving", @"review"] containsObject:command]) {
        self.view.acceptsFolders = [command isEqual:@"setup"];
        self.moving = [command isEqual:@"moving"];
    } else if ([@[@"light", @"dark", @"system"] containsObject:command]) {
        if ([command isEqual:@"system"]) {
            [NSUserDefaults.standardUserDefaults removeObjectForKey:@"FinderAppearance"];
        } else {
            [NSUserDefaults.standardUserDefaults setObject:command forKey:@"FinderAppearance"];
        }
    } else {
        reply(nil, @"This action is unavailable.");
        return;
    }
    reply(@YES, nil);
}

- (BOOL)windowShouldClose:(NSWindow *)window {
    if (!self.moving) return YES;
    if (!window.attachedSheet) {
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"Files are being checked and moved.";
        alert.informativeText = @"Wait for the move report before closing the window.";
        [alert beginSheetModalForWindow:window completionHandler:nil];
    }
    return NO;
}

- (void)windowWillClose:(NSNotification *)notification {
    [NSApp stop:nil];
}

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)app {
    if ([self windowShouldClose:self.window]) {
        [self.window orderOut:nil];
        [app stop:nil]; // Return to Python and close the listening socket first.
    }
    return NSTerminateCancel;
}
@end

void dfRun(const char *address) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        FinderApp *delegate = [FinderApp new];
        delegate.startURL = [NSURL URLWithString:[NSString stringWithUTF8String:address]];
        NSApp.delegate = delegate;
        [NSApp run];
        [delegate.view.configuration.userContentController removeScriptMessageHandlerForName:@"finder"
            contentWorld:WKContentWorld.pageWorld];
        NSApp.delegate = nil;
    }
}

void dfAlert(const char *message) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"Duplicate Finder couldn’t start";
        alert.informativeText = [NSString stringWithUTF8String:message];
        [alert runModal];
    }
}
