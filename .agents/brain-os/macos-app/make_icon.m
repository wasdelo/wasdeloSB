#import <Cocoa/Cocoa.h>

static NSData * _Nullable RenderIconPNG(NSInteger pixelSize, NSImage *sourceImage, BOOL isOpaqueSource) {
    NSBitmapImageRep *rep = [[NSBitmapImageRep alloc]
        initWithBitmapDataPlanes:NULL
                      pixelsWide:pixelSize
                      pixelsHigh:pixelSize
                   bitsPerSample:8
                 samplesPerPixel:4
                        hasAlpha:YES
                        isPlanar:NO
                  colorSpaceName:NSDeviceRGBColorSpace
                     bytesPerRow:0
                    bitsPerPixel:0];
    if (!rep) {
        return nil;
    }
    rep.size = NSMakeSize((CGFloat)pixelSize, (CGFloat)pixelSize);

    NSGraphicsContext *ctx = [NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
    if (!ctx) {
        return nil;
    }

    [NSGraphicsContext saveGraphicsState];
    [NSGraphicsContext setCurrentContext:ctx];
    ctx.imageInterpolation = NSImageInterpolationHigh;
    ctx.shouldAntialias = YES;

    CGFloat s = (CGFloat)pixelSize;
    CGFloat scale = s / 1024.0;
    NSRect rect = NSMakeRect(100.0 * scale, 100.0 * scale, 824.0 * scale, 824.0 * scale);
    CGFloat cornerRadius = 185.0 * scale;
    NSBezierPath *squirclePath = [NSBezierPath bezierPathWithRoundedRect:rect
                                                                xRadius:cornerRadius
                                                                yRadius:cornerRadius];

    NSColor *darkBg = [NSColor colorWithSRGBRed:10.0 / 255.0
                                          green:14.0 / 255.0
                                           blue:23.0 / 255.0
                                          alpha:1.0];

    // Subtle macOS Sonoma drop shadow behind the squircle
    [NSGraphicsContext saveGraphicsState];
    NSShadow *shadow = [[NSShadow alloc] init];
    shadow.shadowColor = [NSColor colorWithSRGBRed:0.0 green:0.0 blue:0.0 alpha:0.42];
    shadow.shadowOffset = NSMakeSize(0.0, -14.0 * scale);
    shadow.shadowBlurRadius = 28.0 * scale;
    [shadow set];
    [darkBg setFill];
    [squirclePath fill];
    [NSGraphicsContext restoreGraphicsState];

    // Clip to rounded square and paint backing + artwork
    [NSGraphicsContext saveGraphicsState];
    [squirclePath addClip];
    [darkBg setFill];
    [squirclePath fill];

    NSSize imgSize = sourceImage.size;
    if (imgSize.width > 0.0 && imgSize.height > 0.0) {
        CGFloat targetSide = isOpaqueSource ? NSWidth(rect) : NSWidth(rect) * 0.84;
        CGFloat aspect = MAX(targetSide / imgSize.width, targetSide / imgSize.height);
        CGFloat drawW = imgSize.width * aspect;
        CGFloat drawH = imgSize.height * aspect;
        NSRect drawRect = NSMakeRect(NSMidX(rect) - drawW * 0.5,
                                     NSMidY(rect) - drawH * 0.5,
                                     drawW,
                                     drawH);
        [sourceImage drawInRect:drawRect
                       fromRect:NSMakeRect(0.0, 0.0, imgSize.width, imgSize.height)
                      operation:NSCompositingOperationSourceOver
                       fraction:1.0];
    }
    [NSGraphicsContext restoreGraphicsState];

    // Subtle inner rim highlight
    [[NSColor colorWithSRGBRed:1.0 green:1.0 blue:1.0 alpha:0.12] setStroke];
    squirclePath.lineWidth = MAX(1.0, 1.5 * scale);
    [squirclePath stroke];

    [NSGraphicsContext restoreGraphicsState];
    return [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 3) {
            fprintf(stderr, "Usage: make_icon <input_image> <output_iconset_dir>\n");
            return 2;
        }

        NSString *inputPath = [NSString stringWithUTF8String:argv[1]];
        NSString *outputDir = [NSString stringWithUTF8String:argv[2]];

        NSImage *sourceImage = [[NSImage alloc] initWithContentsOfFile:inputPath];
        if (!sourceImage) {
            fprintf(stderr, "Error: unable to load source image at %s\n", argv[1]);
            return 1;
        }

        NSError *dirErr = nil;
        if (![[NSFileManager defaultManager] createDirectoryAtPath:outputDir
                                       withIntermediateDirectories:YES
                                                        attributes:nil
                                                             error:&dirErr]) {
            fprintf(stderr, "Error creating iconset dir: %s\n", dirErr.localizedDescription.UTF8String);
            return 1;
        }

        NSString *lower = inputPath.lowercaseString;
        BOOL isOpaqueSource = [lower hasSuffix:@".jpg"] || [lower hasSuffix:@".jpeg"];

        struct IconSpec {
            const char *filename;
            NSInteger px;
        } specs[] = {
            {"icon_16x16.png", 16},
            {"icon_16x16@2x.png", 32},
            {"icon_32x32.png", 32},
            {"icon_32x32@2x.png", 64},
            {"icon_128x128.png", 128},
            {"icon_128x128@2x.png", 256},
            {"icon_256x256.png", 256},
            {"icon_256x256@2x.png", 512},
            {"icon_512x512.png", 512},
            {"icon_512x512@2x.png", 1024},
        };

        size_t count = sizeof(specs) / sizeof(specs[0]);
        for (size_t i = 0; i < count; i++) {
            NSData *png = RenderIconPNG(specs[i].px, sourceImage, isOpaqueSource);
            if (!png) {
                fprintf(stderr, "Error rendering %s\n", specs[i].filename);
                return 1;
            }
            NSString *outPath = [outputDir stringByAppendingPathComponent:
                [NSString stringWithUTF8String:specs[i].filename]];
            if (![png writeToFile:outPath atomically:YES]) {
                fprintf(stderr, "Error writing %s\n", outPath.UTF8String);
                return 1;
            }
        }

        printf("Generated %zu iconset PNGs in %s\n", count, outputDir.UTF8String);
        return 0;
    }
}
