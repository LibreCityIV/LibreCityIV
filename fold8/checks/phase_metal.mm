// Feed synthetic interpolants to an unmodified SPIRV-Cross fragment stage.
// Private offline probe on Apple Silicon. No window, game process or device I/O.
#import <Metal/Metal.h>
#include <cstdio>
#include <cstdlib>
#include <vector>

static void check(bool valid, const char* what, NSError *error = nil) {
    if (!valid) {
        fprintf(stderr, "%s: %s\n", what, error ? error.localizedDescription.UTF8String : "failed");
        std::exit(1);
    }
}

// One strip per sample, two triangular primitives. Both UVs select texel centres.
// Inputs isolate blending: neutral lighting, no fog, optionally tinted particles.
static const char* feed = R"(
struct Vertex {
    float4 position [[position]];
    float4 uv [[user(locn1)]];
    float4 grading [[user(locn2)]];
    float4 phase [[user(locn3)]];
    float4 fog [[user(locn4)]];
    float4 light [[user(locn5)]];
    float4 tint [[user(locn9)]];
};
vertex Vertex feed(uint id [[vertex_id]], constant float4 *cases [[buffer(0)]],
                   constant uint& n [[buffer(1)]]) {
    const float2 corner[] = {{0,0},{1,0},{0,1},{0,1},{1,0},{1,1}};
    uint i = id / 6;
    float4 c = cases[i];
    float2 pos = (float2(i, 0) + corner[id % 6]) / float2(n, 1);
    float v = (float(i)+0.5f)/float(n);
    return {float4(pos*2-1, 0, 1), float4(0.25f,v,0.75f,v), float4(0,0,1,1),
            float4(c.x,8-c.y,0,0), float4(0), float4(0.25f,1,0,0), float4(1,c.w,1,c.z)};
}
)";

int main(int argc, char **argv) {
    @autoreleasepool {
        unsigned n = 0;
        check(argc == 2 && fread(&n, 4, 1, stdin) == 1 && n && n <= 2048, "case count");
        std::vector<float> colors(n*8), cases(n*4);
        for (auto *v : {&colors, &cases})
            check(fread(v->data(), 4, v->size(), stdin) == v->size(), "input");
        check(fgetc(stdin) == EOF, "input size");
        id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
        check(gpu && gpu.hasUnifiedMemory, "expected Apple Silicon");
        id<MTLCommandQueue> queue = [gpu newCommandQueue];
        NSError *err = nil;
        NSString *ps = [NSString stringWithContentsOfFile:@(argv[1])
                         encoding:NSUTF8StringEncoding error:&err];
        check(ps != nil, "MSL input", err);
        MTLCompileOptions *opts = [MTLCompileOptions new];
        opts.mathMode = MTLMathModeSafe;
        id<MTLLibrary> lib = [gpu newLibraryWithSource:[ps stringByAppendingString:@(feed)]
                                               options:opts error:&err];
        check(lib != nil, "MSL compile", err);
        auto texture = [&](MTLPixelFormat fmt, unsigned w, unsigned h, const float *data) {
            auto d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];
            d.storageMode = MTLStorageModeShared;
            d.usage = data ? MTLTextureUsageShaderRead : MTLTextureUsageRenderTarget;
            auto t = [gpu newTextureWithDescriptor:d];
            check(t != nil, "texture");
            if (data) [t replaceRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0 withBytes:data bytesPerRow:w*16];
            return t;
        };
        float depthValue[4] = {8, 0, 0, 0};
        auto atlas = texture(MTLPixelFormatRGBA32Float, 2, n, colors.data());
        auto depth = texture(MTLPixelFormatRGBA32Float, 1, 1, depthValue);
        auto sampler = [gpu newSamplerStateWithDescriptor:[MTLSamplerDescriptor new]];
        auto points = [gpu newBufferWithBytes:cases.data() length:n*16 options:MTLResourceStorageModeShared];
        constexpr float scale[] = {0.04f,4,30,4,1};
        constexpr unsigned rows = sizeof(scale)/sizeof(*scale);
        for (bool composite : {false,true}) {
            auto desc = [MTLRenderPipelineDescriptor new];
            desc.vertexFunction = [lib newFunctionWithName:@"feed"];
            desc.fragmentFunction = [lib newFunctionWithName:@"main0"];
            auto color = desc.colorAttachments[0];
            color.pixelFormat = composite ? MTLPixelFormatRGBA8Unorm : MTLPixelFormatRGBA32Float;
            color.blendingEnabled = composite;
            color.sourceRGBBlendFactor = MTLBlendFactorSourceAlpha;
            color.destinationRGBBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
            // Keep the fragment alpha for comparison in both targets.
            auto state = [gpu newRenderPipelineStateWithDescriptor:desc error:&err];
            check(state != nil, "pipeline", err);
            auto out = texture(color.pixelFormat, n, rows, nullptr);
            auto pass = [MTLRenderPassDescriptor renderPassDescriptor];
            auto target = pass.colorAttachments[0];
            target.texture = out;
            target.loadAction = MTLLoadActionClear;
            target.clearColor = MTLClearColorMake(32./255.,64./255.,96./255.,1);
            target.storeAction = MTLStoreActionStore;
            auto cmd = [queue commandBuffer];
            auto enc = [cmd renderCommandEncoderWithDescriptor:pass];
            [enc setRenderPipelineState:state];
            [enc setVertexBuffer:points offset:0 atIndex:0];
            [enc setVertexBytes:&n length:4 atIndex:1];
            [enc setFragmentTexture:atlas atIndex:1];
            [enc setFragmentTexture:depth atIndex:3];
            for (int i : {0,2}) [enc setFragmentSamplerState:sampler atIndex:i];
            const unsigned alphaTest[3] = {7,0,0}, zeros[128] = {};
            [enc setFragmentBytes:alphaTest length:sizeof(alphaTest) atIndex:5];
            [enc setFragmentBytes:zeros length:16 atIndex:6];
            [enc setFragmentBytes:zeros length:sizeof(zeros) atIndex:7];
            float registers[224][4] = {};
            registers[129][2] = registers[129][3] = 0.5f;
            for (unsigned row = 0; row < rows; ++row) {
                registers[66][0] = scale[row];
                registers[72][0] = row == 3;
                [enc setViewport:MTLViewport{0,double(row),double(n),1,0,1}];
                [enc setFragmentBytes:registers length:sizeof(registers) atIndex:4];
                [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:n*6];
            }
            [enc endEncoding];
            [cmd commit];
            [cmd waitUntilCompleted];
            check(cmd.status == MTLCommandBufferStatusCompleted, "Metal draw", cmd.error);
            unsigned pitch = n * (composite ? 4 : 16);
            std::vector<unsigned char> data(rows*pitch);
            [out getBytes:data.data() bytesPerRow:pitch fromRegion:MTLRegionMake2D(0,0,n,rows) mipmapLevel:0];
            check(fwrite(data.data(), 1, data.size(), stdout) == data.size(), "readback");
        }
    }
}
