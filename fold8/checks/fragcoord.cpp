// Offscreen probe of gl_FragCoord.xy. Build via fragcoord.py.
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "shaders.h"
#ifdef VK_NO_PROTOTYPES
#include "fragcoord_hal.h"
#endif

// NDK 28 lacks the header declaration, but the ABI is present on the Fold.
#ifndef VK_KHR_shader_float_controls2
struct VkPhysicalDeviceShaderFloatControls2FeaturesKHR {
    VkStructureType sType;
    void* pNext;
    VkBool32 shaderFloatControls2;
};
#define VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT_CONTROLS_2_FEATURES_KHR VkStructureType(1000528000)
#endif

#define CHECK(expr) do { VkResult r_ = (expr); if (r_ != VK_SUCCESS) { \
    fprintf(stderr, "%s -> VkResult %d\n", #expr, r_); exit(2); } } while (0)

constexpr uint32_t W = 128, H = 96;
constexpr VkFormat fmt = VK_FORMAT_R32G32B32A32_SFLOAT;
constexpr uint32_t bytes = W * H * sizeof(float) * 4;

int main(int argc, char** argv) {
    bool runDepth = argc == 1;
    if (!runDepth && (argc != 2 || strcmp(argv[1], "--no-depth"))) return 2;
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion = VK_API_VERSION_1_3;
    VkInstanceCreateInfo ii{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ii.pApplicationInfo = &app;
#ifdef VK_NO_PROTOTYPES
    setvbuf(stdout, nullptr, _IOLBF, 0);
    auto* hal = openTurnipDriver();
    if (!hal) return 2;
    auto vkCreateInstance = hal->create;
#endif
    VkInstance inst;
    CHECK(vkCreateInstance(&ii, nullptr, &inst));
#ifdef VK_NO_PROTOTYPES
#include "instance.h"
#endif
    uint32_t n = 1;
    VkPhysicalDevice gpu;
    VkResult er = vkEnumeratePhysicalDevices(inst, &n, &gpu);
    if (!n || (er != VK_SUCCESS && er != VK_INCOMPLETE)) return 2;
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpu, &props);
    printf("%s vendor=%04x device=%04x driver=%08x Vulkan %u.%u.%u\n",
           props.deviceName, props.vendorID, props.deviceID, props.driverVersion,
           VK_VERSION_MAJOR(props.apiVersion), VK_VERSION_MINOR(props.apiVersion),
           VK_VERSION_PATCH(props.apiVersion));
    VkQueueFamilyProperties queues[32];
    n = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, queues);
    uint32_t q = 0;
    while (q < n && !(queues[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++q;
    if (q == n || props.apiVersion < VK_API_VERSION_1_3) return 2;
    VkPhysicalDeviceVulkan12Features f12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    f12.vulkanMemoryModel = f12.bufferDeviceAddress = VK_TRUE;
    VkPhysicalDeviceVulkan13Features f13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    f13.dynamicRendering = VK_TRUE;
    f13.pNext = &f12;
    float priority = 1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qi.queueFamilyIndex = q;
    qi.queueCount = 1;
    qi.pQueuePriorities = &priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    const char* extension = "VK_KHR_shader_float_controls2";
    VkPhysicalDeviceShaderFloatControls2FeaturesKHR fc{
        VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT_CONTROLS_2_FEATURES_KHR};
    VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
    features.pNext = &fc;
    vkGetPhysicalDeviceFeatures2(gpu, &features);
    VkPhysicalDeviceFloatControlsProperties modes{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FLOAT_CONTROLS_PROPERTIES};
    VkPhysicalDeviceProperties2 details{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    details.pNext = &modes;
    vkGetPhysicalDeviceProperties2(gpu, &details);
    printf("RTE=%u FTZ=%u %s=%u\n", modes.shaderRoundingModeRTEFloat32,
           modes.shaderDenormFlushToZeroFloat32, extension, fc.shaderFloatControls2);
    if (fc.shaderFloatControls2) {
        f12.pNext = &fc;
        di.enabledExtensionCount = 1;
        di.ppEnabledExtensionNames = &extension;
    }
    di.pNext = &f13;
    di.queueCreateInfoCount = 1;
    di.pQueueCreateInfos = &qi;
    VkDevice dev;
    CHECK(vkCreateDevice(gpu, &di, nullptr, &dev));
#ifdef VK_NO_PROTOTYPES
#include "device.h"
#endif
    auto begin = (PFN_vkCmdBeginRendering)vkGetDeviceProcAddr(dev, "vkCmdBeginRendering");
    auto end = (PFN_vkCmdEndRendering)vkGetDeviceProcAddr(dev, "vkCmdEndRendering");
    if (!begin || !end) return 2;
    VkQueue queue;
    vkGetDeviceQueue(dev, q, 0, &queue);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpu, &mem);
    auto alloc = [&](VkMemoryRequirements req, VkMemoryPropertyFlags flags) {
        VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        ai.allocationSize = req.size;
        for (uint32_t t = 0; t < mem.memoryTypeCount; ++t) {
            if (!(req.memoryTypeBits & (1u << t)) ||
                (mem.memoryTypes[t].propertyFlags & flags) != flags) continue;
            ai.memoryTypeIndex = t;
            VkDeviceMemory memory;
            CHECK(vkAllocateMemory(dev, &ai, nullptr, &memory));
            return memory;
        }
        fprintf(stderr, "No memory type with flags %x\n", flags);
        exit(2);
    };
    VkImageCreateInfo im{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    im.imageType = VK_IMAGE_TYPE_2D;
    im.format = fmt;
    im.extent = {W,H,1};
    im.mipLevels = im.arrayLayers = 1;
    im.samples = VK_SAMPLE_COUNT_1_BIT;
    im.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
    VkImage image;
    CHECK(vkCreateImage(dev, &im, nullptr, &image));
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(dev, image, &req);
    auto imem = alloc(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    CHECK(vkBindImageMemory(dev, image, imem, 0));
    VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    vi.image = image;
    vi.format = fmt;
    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
    VkImageView view;
    CHECK(vkCreateImageView(dev, &vi, nullptr, &view));
    VkImage depth = VK_NULL_HANDLE;
    VkImageView zview = VK_NULL_HANDLE;
    VkDeviceMemory zmem = VK_NULL_HANDLE;
    VkImageViewCreateInfo zi = vi;
    if (runDepth) {
        VkImageCreateInfo ds = im;
        ds.usage = VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
        ds.format = VK_FORMAT_D32_SFLOAT_S8_UINT;
        CHECK(vkCreateImage(dev, &ds, nullptr, &depth));
        vkGetImageMemoryRequirements(dev, depth, &req);
        zmem = alloc(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        CHECK(vkBindImageMemory(dev, depth, zmem, 0));
        zi.image = depth;
        zi.format = ds.format;
        zi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT | VK_IMAGE_ASPECT_STENCIL_BIT;
        CHECK(vkCreateImageView(dev, &zi, nullptr, &zview));
    }
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bi.size = bytes + W * H * sizeof(float);
    bi.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer buffer;
    CHECK(vkCreateBuffer(dev, &bi, nullptr, &buffer));
    vkGetBufferMemoryRequirements(dev, buffer, &req);
    auto bmem = alloc(req, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    CHECK(vkBindBufferMemory(dev, buffer, bmem, 0));
    void* data;
    CHECK(vkMapMemory(dev, bmem, 0, bi.size, 0, &data));
    VkCommandPoolCreateInfo pi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pi.queueFamilyIndex = q;
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(dev, &pi, nullptr, &pool));
    VkCommandBufferAllocateInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ci.commandPool = pool;
    ci.commandBufferCount = 1;
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(dev, &ci, &cmd));
    VkPipelineLayoutCreateInfo li{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(dev, &li, nullptr, &layout));
    auto module = [&](const uint32_t* code, size_t size) {
        VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        mi.pCode = code;
        mi.codeSize = size;
        VkShaderModule result;
        CHECK(vkCreateShaderModule(dev, &mi, nullptr, &result));
        return result;
    };
    VkShaderModule vert = module(vs, sizeof(vs));
    VkViewport viewport{0,0,W,H,0,1};
    VkRect2D rect{{0,0},{W,H}};
    VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount = vp.scissorCount = 1;
    vp.pViewports = &viewport;
    vp.pScissors = &rect;
    VkPipelineVertexInputStateCreateInfo vin{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    rs.lineWidth = 1;
    VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState blend{};
    blend.colorWriteMask = 15;
    VkPipelineColorBlendStateCreateInfo cb{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    cb.attachmentCount = 1;
    cb.pAttachments = &blend;
    VkPipelineRenderingCreateInfo pr{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
    pr.colorAttachmentCount = 1;
    pr.pColorAttachmentFormats = &fmt;
    VkGraphicsPipelineCreateInfo gp{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    gp.pNext = &pr;
    gp.layout = layout;
    gp.pVertexInputState = &vin;
    gp.pInputAssemblyState = &ia;
    gp.pRasterizationState = &rs;
    gp.pViewportState = &vp;
    gp.pMultisampleState = &ms;
    gp.pColorBlendState = &cb;
    bool ok = true;
    auto test = [&](const char* tag, const auto& code, bool uv=false, bool z=false) {
        VkPipelineDepthStencilStateCreateInfo ds{VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
        ds.depthTestEnable = ds.depthWriteEnable = z;
        ds.depthCompareOp = VK_COMPARE_OP_ALWAYS;
        gp.pDepthStencilState = &ds;
        pr.depthAttachmentFormat = z ? zi.format : VK_FORMAT_UNDEFINED;
        VkShaderModule frag = module(code, sizeof(code));
        VkPipelineShaderStageCreateInfo stages[] = {
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_VERTEX_BIT,vert,"main"},
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_FRAGMENT_BIT,frag,"main"}
        };
        gp.stageCount = 2;
        gp.pStages = stages;
        VkPipeline pipeline;
        CHECK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gp, nullptr, &pipeline));
        CHECK(vkResetCommandPool(dev,pool,0));
        VkCommandBufferBeginInfo info{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(cmd,&info));
        VkImageMemoryBarrier bar{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        bar.srcQueueFamilyIndex = bar.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        bar.image = image;
        bar.subresourceRange = vi.subresourceRange;
        bar.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        bar.newLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                             0,0,nullptr,0,nullptr,1,&bar);
        VkRenderingAttachmentInfo color{VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
        color.imageView = view;
        color.imageLayout = bar.newLayout;
        for (auto& f : color.clearValue.color.float32) f = -1;
        color.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        color.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        VkRenderingInfo render{VK_STRUCTURE_TYPE_RENDERING_INFO};
        render.renderArea = rect;
        render.layerCount = render.colorAttachmentCount = 1;
        render.pColorAttachments = &color;
        const auto zStages = VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
        VkImageMemoryBarrier zbar = bar;
        VkRenderingAttachmentInfo zattach{VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
        if (z) {
            zbar.image = depth;
            zbar.subresourceRange = zi.subresourceRange;
            zbar.dstAccessMask = VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT;
            zbar.newLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
            vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,zStages,0,0,nullptr,0,nullptr,1,&zbar);
            zattach.imageView = zview;
            zattach.imageLayout = zbar.newLayout;
            zattach.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
            zattach.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
            zattach.clearValue.depthStencil.depth = 1;
            render.pDepthAttachment = &zattach;
        }
        begin(cmd,&render);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipeline);
        vkCmdDraw(cmd,3,1,0,0);
        end(cmd);
        bar.oldLayout = bar.newLayout;
        bar.newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        bar.srcAccessMask = bar.dstAccessMask;
        bar.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
                             0,0,nullptr,0,nullptr,1,&bar);
        VkBufferImageCopy copy{};
        copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
        copy.imageExtent = im.extent;
        vkCmdCopyImageToBuffer(cmd,image,bar.newLayout,buffer,1,&copy);
        if (z) {
            zbar.oldLayout = zbar.newLayout;
            zbar.newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
            zbar.srcAccessMask = VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
            zbar.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
            vkCmdPipelineBarrier(cmd,zStages,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,1,&zbar);
            copy.bufferOffset = bytes;
            copy.imageSubresource.aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT;
            vkCmdCopyImageToBuffer(cmd,depth,zbar.newLayout,buffer,1,&copy);
        }
        VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        host.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        host.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,
                             0,1,&host,0,nullptr,0,nullptr);
        CHECK(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &cmd;
        CHECK(vkQueueSubmit(queue,1,&submit,VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        const auto* p = static_cast<const float*>(data);
        uint32_t bad = 0, zeros = 0, missing = 0, badUV = 0, badZ = 0;
        const auto* zp = p + W*H*4;
        auto differs = [](float a, float b) { return !(__builtin_fabsf(a-b) < 1e-7f); };
        for (uint32_t i = 0; i < W * H; ++i) {
            const float* t = p + i*4;
            bad += t[0] != (i%W)+0.5f || t[1] != (i/W)+0.5f;
            zeros += t[0] == 0 && t[1] == 0;
            missing += t[3] == -1;
            const float u = ((i%W)+0.51f) * 0.0004901961074210703f;
            const float v = ((i/W)+0.51f) * 0.0006493506371043622f;
            badUV += uv && (differs(t[2],u) || differs(t[3],v));
            badZ += z && differs(zp[i],u);
        }
        const float* last = p + (W*H-1)*4;
        printf("%s wrong=%u/%u zeroXY=%u missing=%u first=(%g,%g) last=(%g,%g)",
               tag,bad,W*H,zeros,missing,p[0],p[1],last[0],last[1]);
        if (uv) printf(" wrongUV=%u uvLast=(%g,%g)",badUV,last[2],last[3]);
        if (z) printf(" wrongZ=%u zLast=%g",badZ,zp[W*H-1]);
        puts("");
        fflush(stdout);
        ok &= !(bad || missing || badUV || badZ);
        vkDestroyPipeline(dev,pipeline,nullptr);
        vkDestroyShaderModule(dev,frag,nullptr);
    };
    test("logical-glsl scalar", fs00);
    test("logical-glsl vector", fs01);
    test("logical-vulkan scalar", fs10);
    test("logical-vulkan vector", fs11);
    test("physical-vulkan scalar", fs20);
    test("physical-vulkan vector", fs21);
    const bool rte = modes.shaderRoundingModeRTEFloat32;
    const bool ftz = modes.shaderDenormFlushToZeroFloat32;
    const bool fc2 = fc.shaderFloatControls2;
#define PAIR(output, mode, enabled, z) do { if (enabled) { \
    test(#output "-" #mode " scalar",output##_##mode##0,true,z); \
    test(#output "-" #mode " vector",output##_##mode##1,true,z); \
} } while (0)
#define SERIES(output, z) do { \
    PAIR(output,none,true,z); PAIR(output,rte,rte,z); PAIR(output,ftz,ftz,z); \
    PAIR(output,both,rte && ftz,z); PAIR(output,fc2,fc2,z); PAIR(output,all,rte && ftz && fc2,z); \
} while (0)
    SERIES(color,false);
    if (runDepth) SERIES(depth,true);
    vkDestroyShaderModule(dev,vert,nullptr);
    vkDestroyPipelineLayout(dev,layout,nullptr);
    vkDestroyCommandPool(dev,pool,nullptr);
    vkUnmapMemory(dev,bmem);
    vkDestroyBuffer(dev,buffer,nullptr);
    vkFreeMemory(dev,bmem,nullptr);
    vkDestroyImageView(dev,view,nullptr);
    vkDestroyImageView(dev,zview,nullptr);
    vkDestroyImage(dev,depth,nullptr);
    vkFreeMemory(dev,zmem,nullptr);
    vkDestroyImage(dev,image,nullptr);
    vkFreeMemory(dev,imem,nullptr);
    vkDestroyDevice(dev,nullptr);
    vkDestroyInstance(inst,nullptr);
#ifdef VK_NO_PROTOTYPES
    if (hal->common.close) hal->common.close(&hal->common);
    if (!ftz) fprintf(stderr, "FTZ unsupported by driver: skipped the FTZ cases.\n");
#endif
    return ok ? 0 : 1;
}
