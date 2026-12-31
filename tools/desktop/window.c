// SPDX-License-Identifier: MIT
// Native host for the 160 by 100 Nui canvas example.
#include <stdint.h>
static uint32_t pixels[100][160];
void preview_pixel(int x,int y,int color){
    if((unsigned)x<160 && (unsigned)y<100) pixels[y][x]=(uint32_t)color;
}
#ifdef _WIN32
#include <windows.h>
static int painted;
static LRESULT CALLBACK paint(HWND w,UINT msg,WPARAM wp,LPARAM lp){
    if(msg!=WM_PAINT)return DefWindowProcW(w,msg,wp,lp);
    PAINTSTRUCT ps;
    HDC dc=BeginPaint(w,&ps);
    BITMAPINFO b={0};
    b.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
    b.bmiHeader.biWidth=160;b.bmiHeader.biHeight=-100;
    b.bmiHeader.biPlanes=1;b.bmiHeader.biBitCount=32;
    painted=SetDIBitsToDevice(dc,0,0,160,100,0,0,0,100,pixels,&b,DIB_RGB_COLORS)==100;
    EndPaint(w,&ps);
    return 0;
}
int preview_window(void){
    WNDCLASSW cls={0};
    cls.hInstance=GetModuleHandleW(NULL);cls.lpfnWndProc=paint;
    cls.lpszClassName=L"NoxPreview";
    if(!RegisterClassW(&cls))return 1;
    HWND w=CreateWindowW(cls.lpszClassName,L"Nui",WS_OVERLAPPEDWINDOW,
        CW_USEDEFAULT,CW_USEDEFAULT,240,180,NULL,NULL,cls.hInstance,NULL);
    if(!w)return 2;
    ShowWindow(w,SW_SHOW);UpdateWindow(w);
    MSG m;
    for(int i=0;i<30;i++){
        while(PeekMessageW(&m,NULL,0,0,PM_REMOVE)){TranslateMessage(&m);DispatchMessageW(&m);}
        Sleep(20);
    }
    int ok=painted && IsWindowVisible(w);
    DestroyWindow(w);
    return !ok;
}
#elif defined(__APPLE__)
#import <Cocoa/Cocoa.h>
static BOOL painted;
@interface NoxView:NSView
@end
@implementation NoxView
- (void)drawRect:(NSRect)dirty {
    CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx=CGBitmapContextCreate(pixels,160,100,8,640,space,
        kCGBitmapByteOrder32Little|kCGImageAlphaNoneSkipFirst);
    CGColorSpaceRelease(space);
    if(!ctx)return;
    CGImageRef image=CGBitmapContextCreateImage(ctx);
    if(image){
        CGContextDrawImage(NSGraphicsContext.currentContext.CGContext,self.bounds,image);
        painted=YES;
        CGImageRelease(image);
    }
    CGContextRelease(ctx);
}
@end
int preview_window(void){
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp finishLaunching];
        NSWindow *win=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,320,200)
            styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
        win.releasedWhenClosed=NO;
        win.title=@"Nui";
        win.contentView=[[NoxView alloc] initWithFrame:win.contentView.bounds];
        [win center];[win orderFrontRegardless];[win display];
        NSDate *end=[NSDate dateWithTimeIntervalSinceNow:0.6];
        while(end.timeIntervalSinceNow>0){
            NSEvent *event=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:end
                inMode:NSDefaultRunLoopMode dequeue:YES];
            if(event)[NSApp sendEvent:event];
            [NSApp updateWindows];
        }
        BOOL ok=win.visible && painted;
        [win close];
        return !ok;
    }
}
#endif
