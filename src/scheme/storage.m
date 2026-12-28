// macOS: what a page stored (localStorage, IndexedDB) must be on disk before
// the process ends. WebKit keeps it in its network process, which commits in
// timed batches and goes away with the app's process, so a value stored just
// before the window closed was lost now and then. The page's writes reach the
// network process from the page's own process, on a channel of their own:
// trebol_storage_flush closes the page, waits for that process to end (its
// writes are then delivered), then asks WebKit to close its storage
// databases, which commits what is pending, and waits for the answer.
// _webProcessIdentifier, _close and _closeDatabases: are not public API;
// with a WebKit that lacks them the window closes as before, with no wait.

#import <WebKit/WebKit.h>
#include <signal.h>
#include "scheme.h"

@interface WKWebsiteDataStore (TrebolStorage)
- (void)_closeDatabases:(void (^)(void))completionHandler;
@end

@interface WKWebView (TrebolStorage)
- (pid_t)_webProcessIdentifier;
- (void)_close;
@end

// Runs this thread's loop (WebKit answers on it) until done, 2 s at most:
// a stuck WebKit process delays the end, never stops it.
static void wait_for(BOOL (^done)(void)) {
  NSDate *limit = [NSDate dateWithTimeIntervalSinceNow:2];
  while (!done() && limit.timeIntervalSinceNow > 0)
    [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                             beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.005]];
}

void trebol_storage_flush(void *wkview) {
  WKWebView *view = (WKWebView *)wkview;
  WKWebsiteDataStore *store = [WKWebsiteDataStore defaultDataStore];
  if (![view respondsToSelector:@selector(_webProcessIdentifier)] ||
      ![view respondsToSelector:@selector(_close)] ||
      ![store respondsToSelector:@selector(_closeDatabases:)])
    return;
  pid_t page = [view _webProcessIdentifier];
  [view _close];
  if (page > 0) wait_for(^{
    return (BOOL)(kill(page, 0) != 0);
  });
  __block BOOL closed = NO;
  [store _closeDatabases:^{
    closed = YES;
  }];
  wait_for(^{
    return closed;
  });
}
