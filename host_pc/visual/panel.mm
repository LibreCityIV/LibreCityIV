// The Cocoa controls share SDL's main event loop. They only publish scene
// commands. The game thread remains the sole owner of CE scripting calls.
#import <AppKit/AppKit.h>
#include <cstdlib>

@interface VisualPanel : NSObject {
    NSPanel *window;
    NSSlider *values[7];
    NSTextField *labels[7];
    NSTextField *notice;
    NSString *root;
}
@end

@implementation VisualPanel
- (NSString *)path:(NSString *)name { return [root stringByAppendingPathComponent:name]; }
- (void)press:(NSButton *)button {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *name = @[@"pause", @"step", @"resume", @"stop", @"reset", @"save"][button.tag];
    if ([name isEqual:@"resume"]) {
        [fm removeItemAtPath:[self path:@"pause"] error:nil];
        [fm removeItemAtPath:[self path:@"step"] error:nil];
        notice.stringValue=@"Идёт запись";
    } else if ([name isEqual:@"reset"]) {
        for (int i=0;i<7;i++) values[i].integerValue=(i==6 ? 500 : 0);
        [self changed:nil];
    } else if ([name isEqual:@"save"]) {
        NSString *s=[self command];
        if ([s writeToFile:[self path:@"saved-camera.txt"] atomically:YES encoding:NSUTF8StringEncoding error:nil])
            notice.stringValue=@"Сохранено в saved-camera.txt";
    } else {
        if ([name isEqual:@"step"])
            [fm createFileAtPath:[self path:@"pause"] contents:nil attributes:nil];
        [fm createFileAtPath:[self path:name] contents:nil attributes:nil];
        notice.stringValue=button.title;
    }
}
- (NSString *)command {
    NSMutableString *line=[NSMutableString string];
    for(int i=0;i<7;i++) [line appendFormat:@"%ld%c",(long)values[i].integerValue,i<6?' ':'\n'];
    return line;
}
- (void)changed:(id)sender {
    for(int i=0;i<7;i++) labels[i].stringValue = i==6 ?
        [NSString stringWithFormat:@"%.1f°",values[i].integerValue*.1] :
        [NSString stringWithFormat:@"%+ld",(long)values[i].integerValue];
    if (sender || ![[self command] isEqual:@"0 0 0 0 0 0 500\n"]) {
        if (![[self command] writeToFile:[self path:@"camera.txt"] atomically:YES encoding:NSUTF8StringEncoding error:nil])
            notice.stringValue=@"Ошибка записи камеры";
    } else [[NSFileManager defaultManager] removeItemAtPath:[self path:@"camera.txt"] error:nil];
}
- (void)show {
    root=[NSFileManager defaultManager].currentDirectoryPath;
    window=[[NSPanel alloc] initWithContentRect:NSMakeRect(24,62,325,400)
        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskUtilityWindow backing:NSBackingStoreBuffered defer:NO];
    window.title=@"IV   /   Визуальный стенд";
    window.floatingPanel=YES;
    window.hidesOnDeactivate=NO;
    NSView *body=window.contentView;
    NSArray *names=@[@"Камера X", @"Камера Y", @"Камера Z", @"Цель X", @"Цель Y", @"Цель Z", @"Угол"];
    NSString *saved=[NSString stringWithContentsOfFile:[self path:@"camera.txt"] encoding:NSUTF8StringEncoding error:nil];
    NSScanner *initial=[NSScanner scannerWithString:saved ?: @""];
    for (int i=0;i<7;i++) {
        int now=0;
        [initial scanInt:&now];
        CGFloat y=359-i*31;
        NSTextField *name=[NSTextField labelWithString:names[i]];
        name.frame=NSMakeRect(16,y,75,20);
        [body addSubview:name];
        values[i]=[NSSlider sliderWithValue:(i==6 && !now ? 500 : now)
            minValue:(i==6 ? 250 : i==2 ? -600 : -1200) maxValue:(i==6 ? 700 : 1200)
            target:self action:@selector(changed:)];
        values[i].frame=NSMakeRect(92,y,155,22);
        [body addSubview:values[i]];
        labels[i]=[NSTextField labelWithString:@""];
        labels[i].alignment=NSTextAlignmentRight;
        labels[i].font=[NSFont monospacedDigitSystemFontOfSize:12 weight:NSFontWeightRegular];
        labels[i].frame=NSMakeRect(252,y,57,20);
        [body addSubview:labels[i]];
    }
    NSTextField *hint=[NSTextField labelWithString:@"Смещения в мм действуют после проезда 953"];
    hint.font=[NSFont systemFontOfSize:12];
    hint.textColor=NSColor.secondaryLabelColor;
    hint.frame=NSMakeRect(16,144,307,20);
    [body addSubview:hint];
    NSArray *keys=@[@"Пауза",@"Кадр",@"Пуск",@"Завершить",@"Сброс",@"Сохранить"];
    for (int i=0;i<6;i++) {
        NSButton *btn=[NSButton buttonWithTitle:keys[i] target:self action:@selector(press:)];
        btn.tag=i;
        btn.frame=NSMakeRect(8+103*(i%3),98-37*(i/3),104,33);
        [body addSubview:btn];
    }
    notice=[NSTextField labelWithString:@"Режим просмотра"];
    notice.frame=NSMakeRect(16,19,295,24);
    [body addSubview:notice];
    [self changed:nil];
    [window orderFront:nil];
}
@end

extern "C" void visual_open_controls(void) {
    static VisualPanel *panel;
    @autoreleasepool {
        panel=[VisualPanel new];
        [panel show];
    }
}
